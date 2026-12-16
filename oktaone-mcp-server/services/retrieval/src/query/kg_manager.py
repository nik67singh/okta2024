"""Knowledge Graph manager for query expansion.

Loads pre-built KGs from S3 and provides:
- Entity lookup by name
- 1-hop relationship traversal
- Conservative query expansion (safe relationship types only)
"""
import json
import logging
import os
from typing import Optional

import boto3

log = logging.getLogger(__name__)

# Relationship types safe for query expansion
# These avoid over-broadening the search (e.g., CAUSED_BY can be too specific)
EXPANSION_SAFE_TYPES = {
    "HAS_SYNONYM",
    "IS_A_TYPE_OF",
    "IS_PART_OF",
    "INTEGRATES_WITH",
    "HAS_FEATURE",
}

# Minimum confidence threshold for including relationships in expansion
MIN_CONFIDENCE = 0.8

# Max related entities to add to query
MAX_EXPANSION_TERMS = 5


class KGManager:
    """Load and query knowledge graphs for expansion."""

    def __init__(self):
        """Load KGs for all available endpoints at startup."""
        self.kgs = {}
        self._load_all_kgs()

    def _load_all_kgs(self) -> None:
        """Discover and load all KGs from S3."""
        bucket = os.environ.get("S3_BUCKET")
        if not bucket:
            log.warning("S3_BUCKET not set, KG expansion disabled")
            return

        s3 = boto3.client("s3", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"))

        try:
            # List all knowledge-graphs/*.json files
            paginator = s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=bucket, Prefix="knowledge-graphs/"):
                for obj in page.get("Contents", []):
                    key = obj["Key"]
                    if key.endswith("_knowledge_graph.json"):
                        endpoint = key.split("/")[-1].replace("_knowledge_graph.json", "")
                        try:
                            kg_obj = s3.get_object(Bucket=bucket, Key=key)
                            kg_data = json.loads(kg_obj["Body"].read())
                            self._process_kg(endpoint, kg_data)
                        except Exception as e:
                            log.error(f"Failed to load {endpoint} KG: {e}")
        except Exception as e:
            log.error(f"Failed to scan S3 for KGs: {e}")

    def _process_kg(self, endpoint: str, kg_data: dict) -> None:
        """Process and index a KG for fast lookup.

        Handles KG JSON schema with entities dict and name-based relations.
        """
        kg = {
            "endpoint": endpoint,
            "entities": {},  # entity_name -> entity data
            "edges_by_source": {},  # entity_name (subject) -> list of outgoing edges
            "name_to_lower": {},  # lowercase name -> original name (for case-insensitive lookup)
        }

        # Index entities by name and by lowercase name
        entities_dict = kg_data.get("entities", {})
        for entity_name, entity_data in entities_dict.items():
            kg["entities"][entity_name] = entity_data
            name_lower = entity_name.lower().strip()
            if name_lower:
                kg["name_to_lower"][name_lower] = entity_name

        # Index edges by source entity (subject is already a name string)
        for edge in kg_data.get("relations", []):
            source = edge.get("subject", "")
            if not source:
                continue
            if source not in kg["edges_by_source"]:
                kg["edges_by_source"][source] = []
            kg["edges_by_source"][source].append(edge)

        self.kgs[endpoint] = kg
        log.info(f"Loaded KG: {endpoint} ({len(entities_dict)} entities)")

    def expand_query(self, query: str, endpoint: Optional[str] = None) -> str:
        """
        Expand query with related entities from KG.

        Args:
            query: Original query string
            endpoint: KG endpoint to use (e.g., "auth0-blog", "public-okta")
                     If None, expands using all loaded KGs

        Returns:
            Expanded query string suitable for BM25 (original OR (entity1 entity2)^2)
        """
        if not self.kgs:
            return query

        # Determine which KGs to use
        kgs_to_search = {endpoint: self.kgs[endpoint]} if endpoint and endpoint in self.kgs else self.kgs

        # Find query entities and expand
        expanded_terms = set()
        for kg in kgs_to_search.values():
            expanded_terms.update(self._find_and_expand(query, kg))

        # Cap at MAX_EXPANSION_TERMS
        expanded_terms = sorted(list(expanded_terms))[:MAX_EXPANSION_TERMS]

        if not expanded_terms:
            return query

        # Build boosted query: original_query OR (term1 term2)^2
        return f'({query}) OR ({" ".join(expanded_terms)})^2'

    def _find_and_expand(self, query: str, kg: dict) -> set[str]:
        """Find entities in query and return their related entities.

        Entity names and relations are name-based (not ID-based) in the schema.
        """
        query_lower = query.lower()
        related = set()

        # Find all entities mentioned in query (case-insensitive substring match)
        query_entities = set()
        for name_lower, entity_name in kg["name_to_lower"].items():
            if name_lower in query_lower:
                query_entities.add(entity_name)

        # For each query entity, find 1-hop neighbors
        for entity_name in query_entities:
            edges = kg["edges_by_source"].get(entity_name, [])
            for edge in edges:
                rel_type = edge.get("predicate", "")
                confidence = edge.get("confidence", 0)

                # Only expand on safe types and high confidence
                if rel_type in EXPANSION_SAFE_TYPES and confidence >= MIN_CONFIDENCE:
                    # object is already an entity name string in this schema
                    target_name = edge.get("object", "")
                    if target_name and target_name in kg["entities"]:
                        related.add(target_name)

        return related

    def get_entity_by_name(self, name: str, endpoint: str) -> Optional[dict]:
        """Look up an entity by name in a specific KG."""
        if endpoint not in self.kgs:
            return None

        kg = self.kgs[endpoint]
        entity_name = kg["name_to_lower"].get(name.lower().strip())
        if entity_name:
            return kg["entities"].get(entity_name)
        return None
