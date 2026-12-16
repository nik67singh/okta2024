import pytest

from skills.helpers import _coerce_injected_params


@pytest.mark.parametrize(
    "value,expected",
    [
        ({}, {}),
        ({"foo": "bar"}, {"foo": "bar"}),
        (None, {}),
        ("{}", {}),
        ('{"foo": "bar"}', {"foo": "bar"}),
        ("not json", {}),
        ("[]", {}),
        (123, {}),
    ],
)
def test_coerces_to_a_dict(value, expected):
    assert _coerce_injected_params(value) == expected


def test_a_real_dict_is_returned_unchanged_not_copied():
    original = {"foo": "bar"}
    assert _coerce_injected_params(original) is original
