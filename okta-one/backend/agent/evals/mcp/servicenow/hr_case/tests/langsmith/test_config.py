"""Tests for HR-case dataset naming and classification."""
from __future__ import annotations

from evals.mcp.servicenow.hr_case.src.langsmith.config import (
    DATASET_ALIASES,
    DEFAULT_DATASET,
    KNOWN_DATASETS,
    is_hr_case_dataset,
    resolve_dataset,
)


class TestResolveDataset:
    def test_aliases_resolve_to_langsmith_names(self):
        assert resolve_dataset("train") == "hr-case-train"
        assert resolve_dataset("test") == "hr-case-test"

    def test_explicit_names_pass_through(self):
        assert resolve_dataset("hr-case-test-v1") == "hr-case-test-v1"

    def test_unknown_names_pass_through_unchanged(self):
        # Validation is is_hr_case_dataset's job, not the resolver's.
        assert resolve_dataset("some-other-dataset") == "some-other-dataset"

    def test_every_alias_resolves_to_a_known_dataset(self):
        for name in DATASET_ALIASES.values():
            assert name in KNOWN_DATASETS

    def test_default_is_a_resolved_name_not_an_alias(self):
        assert DEFAULT_DATASET == resolve_dataset(DEFAULT_DATASET)
        assert DEFAULT_DATASET in KNOWN_DATASETS


class TestIsHrCaseDataset:
    def test_known_datasets_match(self):
        for name in KNOWN_DATASETS:
            assert is_hr_case_dataset(name)

    def test_unversioned_variants_match_by_substring(self):
        # Ad-hoc version bumps shouldn't require a code change.
        assert is_hr_case_dataset("hr-case-test-v9")
        assert is_hr_case_dataset("HR-Case-Test")

    def test_other_suites_do_not_match(self):
        for name in ("sanity-small-prod", "routing-sanity", "hitl-evals",
                     "kota-ticket-creation", "multiturnMixedV1", "safety-toxicity"):
            assert not is_hr_case_dataset(name)

    def test_aliases_are_not_themselves_hr_case_names(self):
        # "train"/"test" must be resolved before classification.
        assert not is_hr_case_dataset("train")
        assert not is_hr_case_dataset("test")
