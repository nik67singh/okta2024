"""
Shared Test: String-based Evaluators
======================================
Non-LLM evaluators that use string comparison methods:
- Levenshtein Distance
- Exact Match
- Contains check
- Regex match
- JSON structure validation

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
No AWS credentials required.
"""

import pytest
import re
import json
from openevals import exact_match
from openevals.string import levenshtein_distance


@pytest.mark.openevals
@pytest.mark.string_eval
class TestStringEvaluators:
    """Test cases for string-based evaluators — shared across all bots."""

    def test_levenshtein_distance(self, bot_config):
        """Test Levenshtein Distance Evaluator."""
        inputs = "Spell the company name"

        reference = "Okta"
        result_exact = levenshtein_distance(inputs=inputs, outputs="Okta", reference_outputs=reference)
        result_close = levenshtein_distance(inputs=inputs, outputs="Okto", reference_outputs=reference)
        result_far = levenshtein_distance(inputs=inputs, outputs="Microsoft", reference_outputs=reference)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] STRING EVALUATOR — LEVENSHTEIN DISTANCE")
        print(f"{'='*50}")
        print(f"Reference: '{reference}'")
        print(f"Exact match 'Okta': Score = {result_exact['score']}")
        print(f"Close match 'Okto': Score = {result_close['score']}")
        print(f"Far match 'Microsoft': Score = {result_far['score']}")

        assert result_exact["score"] == 1.0
        assert result_close["score"] > result_far["score"]

    def test_exact_match_evaluator(self, bot_config):
        """Test Exact Match Evaluator."""
        inputs = "What is the status code?"
        reference = "200"

        result_pass = exact_match(inputs=inputs, outputs="200", reference_outputs=reference)
        result_fail = exact_match(inputs=inputs, outputs="201", reference_outputs=reference)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] STRING EVALUATOR — EXACT MATCH")
        print(f"{'='*50}")
        print(f"Reference: '{reference}'")
        print(f"'200' -> Score: {result_pass['score']}")
        print(f"'201' -> Score: {result_fail['score']}")

        assert result_pass["score"] == 1
        assert result_fail["score"] == 0

    def test_contains_check(self, bot_config):
        """Test Contains check using Python."""
        reference_substring = "identity"
        outputs_pass = "Okta provides identity and access management solutions for enterprises."
        outputs_fail = "Okta provides cloud-based solutions for enterprises."

        def contains_check(outputs, reference):
            return {"score": 1 if reference.lower() in outputs.lower() else 0}

        result_pass = contains_check(outputs_pass, reference_substring)
        result_fail = contains_check(outputs_fail, reference_substring)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] STRING EVALUATOR — CONTAINS")
        print(f"{'='*50}")
        print(f"Must contain: '{reference_substring}'")
        print(f"Pass: Score={result_pass['score']}, Fail: Score={result_fail['score']}")

        assert result_pass["score"] == 1
        assert result_fail["score"] == 0

    def test_regex_match_evaluator(self, bot_config):
        """Test Regex Match Evaluator."""
        email_pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"

        def regex_match(outputs, pattern):
            return {"score": 1 if re.search(pattern, outputs) else 0}

        result_valid = regex_match("user@okta.com", email_pattern)
        result_invalid = regex_match("not-an-email", email_pattern)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] STRING EVALUATOR — REGEX MATCH")
        print(f"{'='*50}")
        print(f"Pattern: {email_pattern}")
        print(f"'user@okta.com' -> Score: {result_valid['score']}")
        print(f"'not-an-email' -> Score: {result_invalid['score']}")

        assert result_valid["score"] == 1
        assert result_invalid["score"] == 0

    def test_json_structure_validation(self, bot_config):
        """Test JSON structure validation."""
        outputs_valid = '{"name": "John", "email": "john@okta.com", "role": "admin"}'
        outputs_invalid = "name: John, email: john@okta.com"

        def is_valid_json(output):
            try:
                data = json.loads(output)
                required_keys = {"name", "email", "role"}
                return {"score": 1 if required_keys.issubset(data.keys()) else 0}
            except json.JSONDecodeError:
                return {"score": 0}

        result_valid = is_valid_json(outputs_valid)
        result_invalid = is_valid_json(outputs_invalid)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] STRING EVALUATOR — JSON VALIDATION")
        print(f"{'='*50}")
        print(f"Valid JSON Score: {result_valid['score']}")
        print(f"Invalid output Score: {result_invalid['score']}")

        assert result_valid["score"] == 1
        assert result_invalid["score"] == 0
