import pytest

from okta.tdi.external.common.utils import safe_len, check_true, CheckException, check_false, not_none, filter_none, \
    safe_int, safe_clip, safe_index


def test_safe_len():
    assert safe_len(None) == 0
    assert safe_len([]) == 0
    assert safe_len([1, 2, 3]) == 3
    assert safe_len("12345") == 5


def test_check_true():
    check_true(True)
    with pytest.raises(CheckException):
        check_true(False)


def test_check_false():
    check_false(False)
    with pytest.raises(CheckException):
        check_false(True)


def test_check_none():
    assert not_none("abc") == "abc"
    with pytest.raises(CheckException):
        not_none(None)


def test_safe_int():
    assert safe_int(None) == 0
    assert safe_int("10") == 10
    assert safe_int(5) == 5
    assert safe_int("abc", default=1) == 1
    assert safe_int("abc") == 0


def test_safe_clip():
    assert safe_clip(5, lower=0, upper=10, default=100) == 5
    assert safe_clip(-1, lower=0, upper=10, default=100) == 0
    assert safe_clip(11, lower=0, upper=10, default=100) == 10
    assert safe_clip(5, lower=None, upper=10, default=100) == 5
    assert safe_clip(11, lower=None, upper=10, default=100) == 10
    assert safe_clip(5, lower=0, upper=None, default=100) == 5
    assert safe_clip(-1, lower=0, upper=None, default=100) == 0
    assert safe_clip(None, lower=0, upper=1, default=100) == 100


def test_filter_none():
    assert filter_none([1, None, 2, None, 3]) == [1, 2, 3]
    assert filter_none({"a": 1, "b": None, "c": 2}) == {"a": 1, "c": 2}


def test_safe_index():
    assert safe_index("hello world", "o") == 4
    assert safe_index("hello world", "o", last=True) == 7
    assert safe_index("hello world", "x") == -1
    assert safe_index("", "a") == -1
