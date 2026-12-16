"""dml_add the US 2027 open enrollment redirect to People Team Knowledge

Upserts the named rule by stable skill UUID in every environment, preserving
other rules, their order, and any other escalation configuration. An existing
identical configuration is a no-op. The skill row is locked while updating;
a missing skill or malformed configuration fails rather than silently skipping.

Downgrade removes this named rule, including pre-existing copies, and leaves
other configuration intact. It does not restore an environment-specific prior
version of the rule or a prior NULL configuration.

Revision ID: 202610160000
Revises: 202610140000
Create Date: 2026-10-16
"""
import json

from alembic import op


revision = "202610160000"
down_revision = "202610140000"
branch_labels = None
depends_on = None


_SKILL_ID = "8cbbb9f9-cabe-46b6-847f-f72e8be65cc3"
_RULE = {
    "name": "us_open_enrollment_2027_avante",
    "type": "escalation_function",
    "function_name": "topic_redirect",
    "function_params": {
        "topics": [
            "benefits enrollment or elections for 2027 or unspecified year",
            "health plan options, coverage tiers or costs for 2027 or unspecified year",
            "HSA or FSA for 2027 or unspecified year",
            "insurance cards for 2027 or unspecified year",
        ],
        "message": (
            "We are currently in the year end, and Open Enrollment process for 2027. "
            "This is the time of year when employees making changes to their benefits "
            "will need information on both 2026 and 2027 plans. I am not currently "
            "indexed with the 2027 benefits information.\n\n"
            "For details on 2027 benefits - Visit the Open Enrollment AI assistant "
            "specifically set up to provide 2027 plan details and guidance: "
            "[Open Enrollment | Okta](https://rewards.okta.com/us/open-enrollment)\n\n"
            "For details on 2026 benefits - Respond letting me know you are looking "
            "for the 2026 plan year information and I am happy to assist.\n\n"
            "If you still can\u2019t find what you need, let me know and I can help "
            "open a case with The People Team."
        ),
        "countries": ["US"],
        "exclude_topics": [
            "another country's benefits",
            "who qualifies as a dependent or partner",
            "401(k) or retirement plans",
            "expense reports or perks",
            "leaves of absence",
            "benefits for an explicitly named year before 2027",
        ],
    },
}


def _update_rule(include_rule: bool) -> None:
    conn = op.get_bind()
    row = conn.exec_driver_sql(
        "SELECT escalation_rule FROM public.skill "
        "WHERE skill_id = %s::uuid FOR UPDATE",
        (_SKILL_ID,),
    ).one_or_none()
    if row is None:
        raise RuntimeError(f"People Team Knowledge skill {_SKILL_ID} is missing")

    current_config = {} if row[0] is None else row[0]
    if not isinstance(current_config, dict):
        raise ValueError("People Team Knowledge escalation_rule must be an object")

    current_rules = current_config.get("rules", [])
    if current_rules is None:
        current_rules = []
    if not isinstance(current_rules, list) or any(
        not isinstance(rule, dict) for rule in current_rules
    ):
        raise ValueError("People Team Knowledge escalation rules must be an array of objects")

    rules = [rule for rule in current_rules if rule.get("name") != _RULE["name"]]
    if include_rule:
        position = next(
            (
                index
                for index, rule in enumerate(current_rules)
                if rule.get("name") == _RULE["name"]
            ),
            len(rules),
        )
        rules.insert(position, _RULE)
    elif len(rules) == len(current_rules):
        return

    updated_config = {**current_config, "rules": rules}
    if updated_config == current_config:
        return

    conn.exec_driver_sql(
        "UPDATE public.skill "
        "SET escalation_rule = %s::jsonb, updated_at = NOW() "
        "WHERE skill_id = %s::uuid",
        (json.dumps(updated_config), _SKILL_ID),
    )


def upgrade() -> None:
    _update_rule(include_rule=True)


def downgrade() -> None:
    _update_rule(include_rule=False)