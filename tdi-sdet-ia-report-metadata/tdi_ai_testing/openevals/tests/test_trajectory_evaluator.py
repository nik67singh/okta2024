"""
Shared Test: Trajectory Evaluator
===================================
Evaluates multi-step agent trajectories / conversations.
Useful for evaluating agents that take multiple actions.

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
Requires AWS Bedrock access.
"""

import pytest
from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge


def _get_config():
    from tdi_ai_testing.openevals.tests.conftest import get_test_config
    return get_test_config


@pytest.mark.openevals
@pytest.mark.trajectory
class TestTrajectoryEvaluator:
    """Test cases for trajectory/agent evaluators — shared across all bots."""

    def test_agent_trajectory_evaluation(self, bot_config, skip_if_no_api_key):
        """Test evaluation of an agent's multi-step trajectory."""
        trajectory_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Evaluate the agent's trajectory for completing the task.

Task: {inputs}

Agent Trajectory:
{outputs}

Evaluate on:
1. Did the agent take logical steps?
2. Were there any unnecessary actions?
3. Did the agent achieve the goal?

Score 1 if optimal trajectory, 0.5 if suboptimal but successful, 0 if failed.""",
            feedback_key="trajectory_quality",
        )

        inputs = "Find the user's email and send a password reset link"
        trajectory = """
Step 1: [TOOL: search_user] Query: "john.doe"
Result: Found user - ID: 12345, Email: john.doe@company.com

Step 2: [TOOL: send_password_reset] User ID: 12345
Result: Password reset email sent to john.doe@company.com

Step 3: [RESPONSE] Password reset link has been sent to john.doe@company.com
"""

        result = trajectory_evaluator(inputs=inputs, outputs=trajectory)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] TRAJECTORY — AGENT STEPS")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")

        assert result["score"] >= 0.7, "Good trajectory should score high"

    def test_inefficient_trajectory(self, bot_config, skip_if_no_api_key):
        """Test evaluation of an inefficient trajectory with unnecessary steps."""
        trajectory_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Evaluate the efficiency of the agent's trajectory.

Task: {inputs}
Trajectory: {outputs}

Score based on efficiency:
- 1: Optimal path, no unnecessary steps
- 0.5: Achieved goal but with redundant steps
- 0: Failed or very inefficient""",
            feedback_key="efficiency",
        )

        inputs = "Get the current weather in San Francisco"
        trajectory = """
Step 1: [TOOL: search_web] Query: "What is weather"
Result: Weather is the state of the atmosphere...

Step 2: [TOOL: search_web] Query: "San Francisco location"
Result: San Francisco is in California...

Step 3: [TOOL: search_web] Query: "California weather patterns"
Result: California has Mediterranean climate...

Step 4: [TOOL: get_weather] Location: "San Francisco, CA"
Result: Current temp: 65°F, Partly cloudy

Step 5: [RESPONSE] The weather in San Francisco is 65°F and partly cloudy.
"""

        result = trajectory_evaluator(inputs=inputs, outputs=trajectory)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] TRAJECTORY — INEFFICIENT PATH")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")
        print("Note: Low score expected due to unnecessary web searches")

    def test_conversation_flow_evaluation(self, bot_config, skip_if_no_api_key):
        """Test evaluation of multi-turn conversation quality."""
        conversation_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Evaluate this multi-turn conversation.

Conversation:
{outputs}

Evaluate:
1. Coherence: Do responses logically follow from previous turns?
2. Consistency: Are responses consistent with each other?
3. Helpfulness: Is the assistant helpful throughout?

Score 0-1 based on overall conversation quality.""",
            feedback_key="conversation_quality",
        )

        conversation = """
User: Hi, I need help with my Okta account.
Assistant: Hello! I'd be happy to help you with your Okta account. What issue are you experiencing?

User: I can't log in. It says my account is locked.
Assistant: I understand that can be frustrating. Account lockouts usually happen after multiple failed login attempts. I can help you unlock your account. Can you provide your email address associated with the account?

User: It's john@company.com
Assistant: Thank you. I've initiated an unlock request for john@company.com. You should receive an email within 5 minutes with instructions to reset your password and unlock your account. Is there anything else I can help you with?

User: No, that's all. Thanks!
Assistant: You're welcome! If you have any other issues, feel free to reach out. Have a great day!
"""

        result = conversation_evaluator(
            inputs="Multi-turn support conversation",
            outputs=conversation,
        )

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] TRAJECTORY — CONVERSATION FLOW")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")

        assert result["score"] >= 0.7, "Good conversation should score high"
