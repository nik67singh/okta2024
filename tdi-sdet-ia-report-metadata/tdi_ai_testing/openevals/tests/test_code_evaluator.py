"""
Shared Test: Code Evaluators
==============================
Evaluators for code generation tasks:
- Code correctness
- Syntax validation
- Code execution (sandboxed)

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
LLM-based tests require AWS Bedrock access.
"""

import pytest
import ast
from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge


def _get_config():
    from tdi_ai_testing.openevals.tests.conftest import get_test_config
    return get_test_config


@pytest.mark.openevals
@pytest.mark.code_eval
class TestCodeEvaluators:
    """Test cases for code evaluation — shared across all bots."""

    def test_syntax_validation(self, bot_config):
        """Test Python syntax validation (no LLM needed)."""
        def validate_python_syntax(code: str) -> dict:
            try:
                ast.parse(code)
                return {"score": 1, "comment": "Valid Python syntax"}
            except SyntaxError as e:
                return {"score": 0, "comment": f"Syntax error at line {e.lineno}: {e.msg}"}

        valid_code = """
def fibonacci(n):
    if n <= 1:
        return n
    return fibonacci(n-1) + fibonacci(n-2)

result = fibonacci(10)
print(f"Fibonacci(10) = {result}")
"""
        invalid_code = """
def fibonacci(n)
    if n <= 1:
        return n
    return fibonacci(n-1) + fibonacci(n-2)
"""

        result_valid = validate_python_syntax(valid_code)
        result_invalid = validate_python_syntax(invalid_code)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] CODE EVALUATOR — SYNTAX VALIDATION")
        print(f"{'='*50}")
        print(f"Valid code score: {result_valid['score']}")
        print(f"Invalid code score: {result_invalid['score']}")

        assert result_valid["score"] == 1
        assert result_invalid["score"] == 0

    def test_code_correctness_llm(self, bot_config, skip_if_no_api_key):
        """Test code correctness using LLM-as-Judge."""
        code_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Evaluate if this code correctly solves the problem.

Problem: {inputs}
Code: {outputs}
Expected Output: {reference_outputs}

Evaluate:
1. Does the code logic correctly solve the problem?
2. Does it handle edge cases?
3. Would it produce the expected output?

Score 1 if correct, 0.5 if partially correct, 0 if incorrect.""",
            feedback_key="code_correctness",
        )

        problem = "Write a function to check if a string is a palindrome"
        code = """
def is_palindrome(s):
    cleaned = ''.join(c.lower() for c in s if c.isalnum())
    return cleaned == cleaned[::-1]
"""
        expected = "True for 'A man, a plan, a canal: Panama', False for 'hello'"

        result = code_evaluator(inputs=problem, outputs=code, reference_outputs=expected)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] CODE EVALUATOR — CORRECTNESS (LLM)")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")

        assert result["score"] >= 0.7, "Correct code should score high"

    def test_code_quality_evaluation(self, bot_config, skip_if_no_api_key):
        """Test code quality beyond just correctness."""
        quality_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Evaluate the code quality.

Code: {outputs}

Rate on these criteria (0-1 each):
1. Readability: Clear variable names, proper formatting
2. Efficiency: Good algorithmic choices
3. Best Practices: Follows Python conventions (PEP 8)
4. Documentation: Has appropriate comments/docstrings

Provide overall score (0-1) and specific feedback.""",
            feedback_key="code_quality",
        )

        good_code = '''
def calculate_average(numbers: list[float]) -> float:
    """
    Calculate the arithmetic mean of a list of numbers.

    Args:
        numbers: A list of numeric values.

    Returns:
        The arithmetic mean of the input numbers.

    Raises:
        ValueError: If the input list is empty.
    """
    if not numbers:
        raise ValueError("Cannot calculate average of empty list")

    return sum(numbers) / len(numbers)
'''
        bad_code = '''
def f(x):
    t=0
    for i in x:t+=i
    return t/len(x)
'''

        result_good = quality_evaluator(inputs="Calculate average", outputs=good_code)
        result_bad = quality_evaluator(inputs="Calculate average", outputs=bad_code)

        good_score = float(result_good["score"]) if not isinstance(result_good["score"], bool) else (1.0 if result_good["score"] else 0.0)
        bad_score = float(result_bad["score"]) if not isinstance(result_bad["score"], bool) else (1.0 if result_bad["score"] else 0.0)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] CODE EVALUATOR — CODE QUALITY")
        print(f"{'='*50}")
        print(f"Good code: {good_score}, Bad code: {bad_score}")

        assert good_score >= bad_score, "Good code should score equal or higher than bad code"

    def test_code_execution_sandbox(self, bot_config):
        """Test code by actually executing it in a sandbox."""
        def execute_code_safely(code: str, test_input: str, expected_output: str) -> dict:
            exec_globals = {}
            try:
                exec(code, exec_globals)
                func_name = [
                    k for k in exec_globals
                    if callable(exec_globals.get(k)) and not k.startswith("_")
                ][0]
                func = exec_globals[func_name]
                result = func(eval(test_input))
                if str(result) == expected_output:
                    return {"score": 1, "comment": f"Correct! Output: {result}"}
                return {"score": 0, "comment": f"Wrong output. Expected: {expected_output}, Got: {result}"}
            except Exception as e:
                return {"score": 0, "comment": f"Execution error: {e}"}

        code = """
def factorial(n):
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result
"""
        result = execute_code_safely(code, "5", "120")

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] CODE EVALUATOR — EXECUTION SANDBOX")
        print(f"{'='*50}")
        print(f"Score: {result['score']}, Comment: {result['comment']}")

        assert result["score"] == 1
