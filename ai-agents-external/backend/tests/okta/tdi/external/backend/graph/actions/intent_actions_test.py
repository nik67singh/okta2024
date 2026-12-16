from okta.tdi.external.backend.graph.actions.intent_actions import is_intent_json_valid
from okta.tdi.external.common.utils import safe_json_loads


def test_intent_json_validation():
    assert not is_intent_json_valid(safe_json_loads(None))
    assert not is_intent_json_valid(safe_json_loads(''))
    assert not is_intent_json_valid(safe_json_loads('{}'))
    assert not is_intent_json_valid(safe_json_loads('{"abc": "unknown"}'))
    assert not is_intent_json_valid(safe_json_loads('{"intent_type": "__question__"}'))
    assert not is_intent_json_valid(safe_json_loads('{"intent_type": "__unknown__", "is_follow_up": "__yes__"}'))
    assert not is_intent_json_valid(safe_json_loads('{"intent_type": "__action__", "category": "2", "is_follow_up": "xyz"}'))

    assert is_intent_json_valid(safe_json_loads('{"intent_type": "__unknown__", "category": "__unknown__", "is_follow_up": "__yes__"}'))
    assert is_intent_json_valid(safe_json_loads('{"intent_type": "__action__", "category": "VPN", "is_follow_up": "__no__"}'))
    assert is_intent_json_valid(safe_json_loads('{"intent_type": "__question__", "category": "__unknown__", "is_follow_up": "__yes__"}'))
    assert is_intent_json_valid(safe_json_loads('{"intent_type": "__question__", "category": "1", "is_follow_up": "__no__"}'))