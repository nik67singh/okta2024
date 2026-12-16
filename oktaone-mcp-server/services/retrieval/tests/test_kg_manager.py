"""Tests for src/query/kg_manager.KGManager — S3-backed knowledge graph
loader used for BM25 query expansion (distinct from src/query/kg_expander.py,
which is the newer in-memory-KG-object variant).

Business scenarios covered:
  1. Without S3_BUCKET configured, KG expansion is disabled entirely (no S3
     call attempted, expand_query is a safe no-op).
  2. Loading discovers *_knowledge_graph.json objects under knowledge-graphs/
     and indexes each KG's entities and outgoing edges.
  3. Non-matching S3 keys are skipped; a single KG failing to load/parse is
     logged and skipped without aborting the other KGs' loads.
  4. A top-level S3 failure (e.g. listing fails) disables expansion (empty
     kgs) rather than raising.
  5. expand_query returns the original query unexpanded when no KGs are
     loaded, or when no query entities match.
  6. Query expansion only includes EXPANSION_SAFE_TYPES relations at or
     above MIN_CONFIDENCE, capped at MAX_EXPANSION_TERMS, wrapped in the
     documented BM25 boost syntax.
  7. get_entity_by_name performs a case-insensitive lookup scoped to one
     endpoint's KG.
"""
import json
from unittest.mock import MagicMock, patch

from src.query.kg_manager import KGManager


def _s3_page(contents):
    mock_s3 = MagicMock()
    mock_paginator = MagicMock()
    mock_paginator.paginate.return_value = [{"Contents": contents}]
    mock_s3.get_paginator.return_value = mock_paginator
    return mock_s3


def _kg_obj(entities=None, relations=None):
    body = MagicMock()
    body.read.return_value = json.dumps({
        "entities": entities or {},
        "relations": relations or [],
    }).encode()
    return {"Body": body}


def _manager_without_autoload():
    """Build a KGManager without triggering the real _load_all_kgs S3 scan,
    so tests can populate self.kgs directly via _process_kg."""
    with patch.object(KGManager, "_load_all_kgs", lambda self: None):
        return KGManager()


# ---------------------------------------------------------------------------
# 1. No S3_BUCKET configured
# ---------------------------------------------------------------------------

def test_no_bucket_configured_disables_expansion(monkeypatch):
    monkeypatch.delenv("S3_BUCKET", raising=False)
    with patch("src.query.kg_manager.boto3.client") as mock_boto:
        mgr = KGManager()

    assert mgr.kgs == {}
    mock_boto.assert_not_called()
    assert mgr.expand_query("password reset") == "password reset"


# ---------------------------------------------------------------------------
# 2 & 3. Loading / discovery
# ---------------------------------------------------------------------------

def test_load_all_kgs_indexes_matching_objects(monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "kg-bucket")
    mock_s3 = _s3_page([
        {"Key": "knowledge-graphs/okta_knowledge_graph.json"},
        {"Key": "knowledge-graphs/README.md"},  # should be skipped
    ])
    mock_s3.get_object.return_value = _kg_obj(
        entities={"AWS": {}, "Okta": {}},
        relations=[{"subject": "AWS", "predicate": "INTEGRATES_WITH", "object": "Okta", "confidence": 0.9}],
    )

    with patch("src.query.kg_manager.boto3.client", return_value=mock_s3):
        mgr = KGManager()

    assert "okta" in mgr.kgs
    assert mock_s3.get_object.call_count == 1
    assert mgr.kgs["okta"]["entities"] == {"AWS": {}, "Okta": {}}


def test_single_kg_load_failure_is_skipped_not_fatal(monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "kg-bucket")
    mock_s3 = _s3_page([
        {"Key": "knowledge-graphs/broken_knowledge_graph.json"},
        {"Key": "knowledge-graphs/okta_knowledge_graph.json"},
    ])
    mock_s3.get_object.side_effect = [
        Exception("corrupt object"),
        _kg_obj(entities={"Okta": {}}),
    ]

    with patch("src.query.kg_manager.boto3.client", return_value=mock_s3):
        mgr = KGManager()

    assert "broken" not in mgr.kgs
    assert "okta" in mgr.kgs


# ---------------------------------------------------------------------------
# 4. Top-level scan failure
# ---------------------------------------------------------------------------

def test_top_level_scan_failure_leaves_kgs_empty(monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "kg-bucket")
    mock_s3 = MagicMock()
    mock_s3.get_paginator.side_effect = Exception("bucket unreachable")

    with patch("src.query.kg_manager.boto3.client", return_value=mock_s3):
        mgr = KGManager()

    assert mgr.kgs == {}


# ---------------------------------------------------------------------------
# 5 & 6. expand_query
# ---------------------------------------------------------------------------

class TestExpandQuery:
    def test_no_kgs_loaded_returns_original_query(self):
        mgr = _manager_without_autoload()
        assert mgr.expand_query("password reset") == "password reset"

    def test_no_entity_match_returns_original_query(self):
        mgr = _manager_without_autoload()
        mgr._process_kg("okta", {"entities": {"AWS": {}}, "relations": []})
        assert mgr.expand_query("totally unrelated") == "totally unrelated"

    def test_matched_entity_with_safe_relation_expands_query(self):
        mgr = _manager_without_autoload()
        mgr._process_kg("okta", {
            "entities": {"AWS": {}, "Okta SSO": {}},
            "relations": [
                {"subject": "AWS", "predicate": "INTEGRATES_WITH", "object": "Okta SSO", "confidence": 0.9},
            ],
        })
        result = mgr.expand_query("AWS login issue")
        assert result == '(AWS login issue) OR (Okta SSO)^2'

    def test_low_confidence_relation_excluded(self):
        mgr = _manager_without_autoload()
        mgr._process_kg("okta", {
            "entities": {"AWS": {}, "Okta SSO": {}},
            "relations": [
                {"subject": "AWS", "predicate": "INTEGRATES_WITH", "object": "Okta SSO", "confidence": 0.5},
            ],
        })
        assert mgr.expand_query("AWS login issue") == "AWS login issue"

    def test_unsafe_relation_type_excluded(self):
        mgr = _manager_without_autoload()
        mgr._process_kg("okta", {
            "entities": {"AWS": {}, "Okta SSO": {}},
            "relations": [
                {"subject": "AWS", "predicate": "CAUSED_BY", "object": "Okta SSO", "confidence": 0.95},
            ],
        })
        assert mgr.expand_query("AWS login issue") == "AWS login issue"

    def test_expansion_terms_capped_and_endpoint_scoped(self):
        mgr = _manager_without_autoload()
        mgr._process_kg("okta", {
            "entities": {"AWS": {}, "T1": {}, "T2": {}, "T3": {}, "T4": {}, "T5": {}, "T6": {}},
            "relations": [
                {"subject": "AWS", "predicate": "HAS_FEATURE", "object": t, "confidence": 0.9}
                for t in ["T1", "T2", "T3", "T4", "T5", "T6"]
            ],
        })
        result = mgr.expand_query("AWS feature", endpoint="okta")
        # capped at MAX_EXPANSION_TERMS (5)
        inner = result.split("OR (")[1].rstrip(")^2")
        assert len(inner.split()) == 5

    def test_unknown_endpoint_falls_back_to_all_kgs(self):
        mgr = _manager_without_autoload()
        mgr._process_kg("okta", {
            "entities": {"AWS": {}, "Okta SSO": {}},
            "relations": [
                {"subject": "AWS", "predicate": "INTEGRATES_WITH", "object": "Okta SSO", "confidence": 0.9},
            ],
        })
        result = mgr.expand_query("AWS login issue", endpoint="does-not-exist")
        assert "Okta SSO" in result


# ---------------------------------------------------------------------------
# 7. get_entity_by_name
# ---------------------------------------------------------------------------

class TestGetEntityByName:
    def test_case_insensitive_lookup_within_endpoint(self):
        mgr = _manager_without_autoload()
        mgr._process_kg("okta", {"entities": {"AWS": {"type": "vendor"}}, "relations": []})
        assert mgr.get_entity_by_name("aws", "okta") == {"type": "vendor"}

    def test_unknown_endpoint_returns_none(self):
        mgr = _manager_without_autoload()
        assert mgr.get_entity_by_name("aws", "missing-endpoint") is None

    def test_unknown_entity_returns_none(self):
        mgr = _manager_without_autoload()
        mgr._process_kg("okta", {"entities": {"AWS": {}}, "relations": []})
        assert mgr.get_entity_by_name("azure", "okta") is None
