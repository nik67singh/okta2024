"""Tests for IT-case dataset naming and classification."""
from __future__ import annotations

from evals.mcp.servicenow.it_case.src.langsmith.config import (
    DATASET_ALIASES,
    DEFAULT_DATASET,
    KNOWN_DATASETS,
    is_it_case_dataset,
    resolve_dataset,
)


class TestResolveDataset:
    def test_aliases_resolve_to_langsmith_names(self):
        # The bare aliases point at v3 — the same rows as v2, with INC rows graded by
        # the INC form id and no `incident_category` column.
        assert resolve_dataset("train") == "it-case-train-v3"
        assert resolve_dataset("test") == "it-case-test-v3"

    def test_older_versions_stay_reachable_for_comparing_old_experiments(self):
        assert resolve_dataset("train-v2") == "it-case-train-v2"
        assert resolve_dataset("test-v2") == "it-case-test-v2"
        assert resolve_dataset("train-v1") == "it-case-train"
        assert resolve_dataset("test-v1") == "it-case-test"

    def test_explicit_names_pass_through(self):
        assert resolve_dataset("it-case-test-v1") == "it-case-test-v1"

    def test_unknown_names_pass_through_unchanged(self):
        # Validation is is_it_case_dataset's job, not the resolver's.
        assert resolve_dataset("some-other-dataset") == "some-other-dataset"

    def test_every_alias_resolves_to_a_known_dataset(self):
        for name in DATASET_ALIASES.values():
            assert name in KNOWN_DATASETS

    def test_default_is_a_resolved_name_not_an_alias(self):
        assert DEFAULT_DATASET == resolve_dataset(DEFAULT_DATASET)
        assert DEFAULT_DATASET in KNOWN_DATASETS


class TestIsItCaseDataset:
    def test_known_datasets_match(self):
        for name in KNOWN_DATASETS:
            assert is_it_case_dataset(name)

    def test_unversioned_variants_match_by_substring(self):
        # Ad-hoc version bumps shouldn't require a code change.
        assert is_it_case_dataset("it-case-test-v9")
        assert is_it_case_dataset("IT-Case-Test")

    def test_other_suites_do_not_match(self):
        for name in ("sanity-small-prod", "routing-sanity", "hitl-evals",
                     "hr-case-test", "multiturnMixedV1", "safety-toxicity"):
            assert not is_it_case_dataset(name)

    def test_aliases_are_not_themselves_it_case_names(self):
        # "train"/"test" must be resolved before classification.
        assert not is_it_case_dataset("train")
        assert not is_it_case_dataset("test")
