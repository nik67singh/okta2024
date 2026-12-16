"""
KG Expander — loads and queries an in-memory knowledge graph for query expansion.

KG JSON schema: {
  "metadata": {...},
  "entities": {"Entity Name": {"type": "...", "doc_ids": [...]}},
  "relations": [{"subject": "...", "predicate": "...", "object": "...", "confidence": 0.0-1.0}],
  "index": {"by_subject": {...}, "by_object": {...}}
}

Usage:
  kg = KGExpander.from_file("public-okta_knowledge_graph.json")
  expanded_query = kg.expand("AWS workflow failed")

When expanded_query is used in the retrieval pipeline:
  - Append it to the BM25 match clause: {"match": {"chunk_text": expanded_query}}
  - Use it for embedding (semantic expansion)
"""
import json
import logging
import re
from typing import Any

import boto3
from botocore.exceptions import ClientError

log = logging.getLogger(__name__)


class KGExpander:
    """In-memory knowledge graph query expander."""

    def __init__(self, kg: dict[str, Any]):
        """
        Initialize with parsed KG JSON.

        Args:
            kg: Parsed knowledge graph dict with structure:
                {"metadata": {...}, "entities": {...}, "relations": [...], "index": {...}}
        """
        self.kg = kg
        self.entities = kg.get("entities", {})
        self.relations = kg.get("relations", [])
        self.index = kg.get("index", {})
        self.metadata = kg.get("metadata", {})

    @classmethod
    def from_file(cls, path: str) -> "KGExpander":
        """Load KG JSON from local file."""
        try:
            with open(path, "r") as f:
                kg = json.load(f)
            log.info(f"Loaded KG from {path}: {kg.get('metadata', {}).get('triplet_count', '?')} triplets")
            return cls(kg)
        except FileNotFoundError:
            log.warning(f"KG file not found: {path}")
            raise
        except json.JSONDecodeError as e:
            log.error(f"Invalid JSON in KG file {path}: {e}")
            raise

    @classmethod
    def from_s3(cls, bucket: str, endpoint: str, region: str = "us-west-2") -> "KGExpander":
        """Load KG JSON from S3."""
        s3 = boto3.client("s3", region_name=region)
        key = f"knowledge-graphs/{endpoint}_knowledge_graph.json"
        try:
            obj = s3.get_object(Bucket=bucket, Key=key)
            kg = json.loads(obj["Body"].read())
            log.info(f"Loaded KG from s3://{bucket}/{key}: {kg.get('metadata', {}).get('triplet_count', '?')} triplets")
            return cls(kg)
        except ClientError as e:
            log.error(f"Failed to load KG from S3: {e}")
            raise

    def expand(
        self,
        query: str,
        min_confidence: float = 0.8,
        max_terms: int = 6,
        max_hops: int = 1,
    ) -> str:
        """
        Expand a user query with related entities from the KG.

        1. Tokenize query into lowercased words
        2. Match tokens against entity names (case-insensitive)
        3. For each matched entity, walk the KG to find related entities
        4. Collect unique related entity names, filtered by confidence
        5. Return original query + expanded terms (up to max_terms)

        Args:
            query: User query string
            min_confidence: Only include relations with confidence >= this
            max_terms: Max new terms to add to query
            max_hops: How many hops to traverse (1 = direct relations only)

        Returns:
            Expanded query string, or original if no expansions found
        """
        if not self.relations:
            log.debug("KG has no relations; returning original query")
            return query

        # Tokenize query (simple: lowercase, alphanumeric + common separators)
        query_tokens = re.findall(r"\b\w+\b", query.lower())

        # Find entities mentioned in query
        matched_entities = self._match_entities(query_tokens)
        if not matched_entities:
            log.debug(f"No KG entities matched in query: {query}")
            return query

        log.debug(f"Matched entities in query: {matched_entities}")

        # Traverse KG to find related entities
        related = self._traverse(matched_entities, min_confidence, max_hops)
        if not related:
            log.debug("No related entities found in KG")
            return query

        # Collect top max_terms unique entity names
        expansion_terms = list(related.keys())[:max_terms]
        expanded_query = f"{query} {' '.join(expansion_terms)}"

        log.info(f"Query expansion: added {len(expansion_terms)} terms: {expansion_terms}")
        return expanded_query

    def _match_entities(self, query_tokens: list[str]) -> set[str]:
        """Match query tokens against KG entity names (case-insensitive)."""
        matched = set()
        for entity in self.entities.keys():
            entity_lower = entity.lower()
            # Try exact word match first
            if any(token == entity_lower for token in query_tokens):
                matched.add(entity)
            # Try partial match (any token is substring of entity or vice versa)
            elif any(token in entity_lower or entity_lower in token for token in query_tokens):
                matched.add(entity)
        return matched

    def _traverse(
        self,
        seed_entities: set[str],
        min_confidence: float,
        max_hops: int,
    ) -> dict[str, int]:
        """
        Traverse KG from seed entities, collect reachable entity names.

        Returns dict of {entity_name: hop_distance}, excluding seed entities.
        """
        reachable = {}
        visited = set()
        frontier = [(ent, 0) for ent in seed_entities]

        while frontier:
            entity, hop = frontier.pop(0)

            if entity in visited or hop >= max_hops:
                continue

            visited.add(entity)

            # Find all triplets where this entity is subject or object
            for rel_idx in self.index.get("by_subject", {}).get(entity, []):
                rel = self.relations[rel_idx]
                if rel["confidence"] >= min_confidence:
                    obj = rel["object"]
                    if obj not in seed_entities:
                        if obj not in reachable:
                            reachable[obj] = hop + 1
                        frontier.append((obj, hop + 1))

            for rel_idx in self.index.get("by_object", {}).get(entity, []):
                rel = self.relations[rel_idx]
                if rel["confidence"] >= min_confidence:
                    subj = rel["subject"]
                    if subj not in seed_entities:
                        if subj not in reachable:
                            reachable[subj] = hop + 1
                        frontier.append((subj, hop + 1))

        return reachable
