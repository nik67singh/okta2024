"""Tests for src/query/kg_expander.KGExpander — knowledge-graph based query
expansion used to enrich retrieval queries with related entity terms.

Business scenarios covered:
  1. A query mentioning a known entity gets expanded with confidently-related
     terms from the KG (e.g. "AWS workflow failed" -> also search "Okta" if
     the KG links AWS -> Okta with high confidence).
  2. Low-confidence relations are excluded from expansion (avoid noisy terms).
  3. Expansion is capped at max_terms so queries don't balloon in size.
  4. max_hops controls how far the traversal reaches (1 hop = direct relations
     only); multi-hop relations are excluded when max_hops=1.
  5. Queries with no matching entities, or KGs with no relations, are returned
     unchanged (safe no-op rather than an error).
  6. from_file / from_s3 loaders surface their documented failure modes
     (missing file, invalid JSON, S3 client error) so callers can fall back.
"""
import json
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from src.query.kg_expander import KGExpander


def _kg(entities=None, relations=None):
    """Build a minimal KG dict with a subject/object index, mirroring the
    on-disk schema documented in kg_expander.py's module docstring."""
    entities = entities or {}
    relations = relations or []
    by_subject: dict[str, list[int]] = {}
    by_object: dict[str, list[int]] = {}
    for idx, rel in enumerate(relations):
        by_subject.setdefault(rel["subject"], []).append(idx)
        by_object.setdefault(rel["object"], []).append(idx)
    return {
        "metadata": {"triplet_count": len(relations)},
        "entities": entities,
        "relations": relations,
        "index": {"by_subject": by_subject, "by_object": by_object},
    }


# ---------------------------------------------------------------------------
# 1. No-op safety: no relations / no entity match -> original query returned
# ---------------------------------------------------------------------------

class TestExpandNoOp:
    def test_no_relations_returns_original_query(self):
        kg = KGExpander(_kg(entities={"AWS": {}}, relations=[]))
        assert kg.expand("AWS workflow failed") == "AWS workflow failed"

    def test_no_entity_match_returns_original_query(self):
        kg = KGExpander(_kg(
            entities={"AWS": {}},
            relations=[{"subject": "AWS", "predicate": "relates_to", "object": "Okta", "confidence": 0.9}],
        ))
        assert kg.expand("completely unrelated question") == "completely unrelated question"


# ---------------------------------------------------------------------------
# 2. Entity match -> expansion with related terms
# ---------------------------------------------------------------------------

class TestExpandWithMatches:
    def test_matched_entity_expands_query_with_related_term(self):
        kg = KGExpander(_kg(
            entities={"AWS": {}, "Okta": {}},
            relations=[{"subject": "AWS", "predicate": "integrates_with", "object": "Okta", "confidence": 0.9}],
        ))
        result = kg.expand("AWS workflow failed")
        assert result.startswith("AWS workflow failed ")
        assert "Okta" in result

    def test_substring_entity_match(self):
        # "aws" token should partial-match an entity name containing it.
        kg = KGExpander(_kg(
            entities={"AWS Lambda": {}, "Okta": {}},
            relations=[{"subject": "AWS Lambda", "predicate": "integrates_with", "object": "Okta", "confidence": 0.9}],
        ))
        result = kg.expand("aws issue today")
        assert "Okta" in result

    def test_object_side_relation_also_expands(self):
        # Seed entity is the *object* of the relation; traversal must also
        # walk the by_object index, not just by_subject.
        kg = KGExpander(_kg(
            entities={"AWS": {}, "Okta": {}},
            relations=[{"subject": "Okta", "predicate": "integrates_with", "object": "AWS", "confidence": 0.9}],
        ))
        result = kg.expand("AWS problem")
        assert "Okta" in result


# ---------------------------------------------------------------------------
# 3. Confidence filtering
# ---------------------------------------------------------------------------

class TestConfidenceFiltering:
    def test_low_confidence_relation_excluded(self):
        kg = KGExpander(_kg(
            entities={"AWS": {}, "Okta": {}},
            relations=[{"subject": "AWS", "predicate": "maybe_related", "object": "Okta", "confidence": 0.4}],
        ))
        # Default min_confidence=0.8 should reject this low-confidence link.
        result = kg.expand("AWS workflow failed")
        assert result == "AWS workflow failed"

    def test_relation_meeting_custom_threshold_included(self):
        kg = KGExpander(_kg(
            entities={"AWS": {}, "Okta": {}},
            relations=[{"subject": "AWS", "predicate": "maybe_related", "object": "Okta", "confidence": 0.5}],
        ))
        result = kg.expand("AWS workflow failed", min_confidence=0.3)
        assert "Okta" in result


# ---------------------------------------------------------------------------
# 4. max_terms / max_hops limiting
# ---------------------------------------------------------------------------

class TestLimits:
    def test_max_terms_truncates_expansion(self):
        kg = KGExpander(_kg(
            entities={"AWS": {}, "Okta": {}, "SSO": {}, "SAML": {}},
            relations=[
                {"subject": "AWS", "predicate": "r", "object": "Okta", "confidence": 0.9},
                {"subject": "AWS", "predicate": "r", "object": "SSO", "confidence": 0.9},
                {"subject": "AWS", "predicate": "r", "object": "SAML", "confidence": 0.9},
            ],
        ))
        result = kg.expand("AWS workflow failed", max_terms=1)
        added = result[len("AWS workflow failed "):]
        assert len(added.split()) == 1

    def test_max_hops_one_excludes_second_hop_entity(self):
        # AWS -> Okta (hop 1) -> SSO (hop 2). With max_hops=1, SSO must not appear.
        kg = KGExpander(_kg(
            entities={"AWS": {}, "Okta": {}, "SSO": {}},
            relations=[
                {"subject": "AWS", "predicate": "r", "object": "Okta", "confidence": 0.9},
                {"subject": "Okta", "predicate": "r", "object": "SSO", "confidence": 0.9},
            ],
        ))
        result = kg.expand("AWS workflow failed", max_hops=1)
        assert "Okta" in result
        assert "SSO" not in result


# ---------------------------------------------------------------------------
# 5. from_file loader
# ---------------------------------------------------------------------------

class TestFromFile:
    def test_from_file_success(self, tmp_path):
        kg_data = _kg(entities={"AWS": {}}, relations=[])
        path = tmp_path / "kg.json"
        path.write_text(json.dumps(kg_data))

        kg = KGExpander.from_file(str(path))
        assert kg.entities == {"AWS": {}}

    def test_from_file_missing_raises_file_not_found(self, tmp_path):
        missing = tmp_path / "does_not_exist.json"
        with pytest.raises(FileNotFoundError):
            KGExpander.from_file(str(missing))

    def test_from_file_invalid_json_raises_json_decode_error(self, tmp_path):
        path = tmp_path / "bad.json"
        path.write_text("{not valid json")
        with pytest.raises(json.JSONDecodeError):
            KGExpander.from_file(str(path))


# ---------------------------------------------------------------------------
# 6. from_s3 loader
# ---------------------------------------------------------------------------

class TestFromS3:
    def test_from_s3_success(self):
        kg_data = _kg(entities={"AWS": {}}, relations=[])
        mock_body = MagicMock()
        mock_body.read.return_value = json.dumps(kg_data).encode("utf-8")
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {"Body": mock_body}

        with patch("src.query.kg_expander.boto3.client", return_value=mock_s3):
            kg = KGExpander.from_s3(bucket="my-bucket", endpoint="okta")

        mock_s3.get_object.assert_called_once_with(
            Bucket="my-bucket", Key="knowledge-graphs/okta_knowledge_graph.json"
        )
        assert kg.entities == {"AWS": {}}

    def test_from_s3_client_error_raises(self):
        mock_s3 = MagicMock()
        mock_s3.get_object.side_effect = ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": "not found"}}, "GetObject"
        )

        with patch("src.query.kg_expander.boto3.client", return_value=mock_s3):
            with pytest.raises(ClientError):
                KGExpander.from_s3(bucket="my-bucket", endpoint="okta")
