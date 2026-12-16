import datetime
import json
import math
import os
import logging
import random
from enum import Enum
from typing import Callable, Any


def logger(name: str, env_level="LOG_LEVEL", default_level="INFO",
           env_handlers="LOG_HANDLERS", default_handlers="stdout") -> logging.Logger:
    """
    Autoconfiguring logger that reads log level from environment variable.
    This is the only place where need to add convention specific handlers and formatters.
    Note: make sure you call this function only once per logger name to avoid duplicate handlers.
    """
    log = logging.getLogger(name)
    log.setLevel(os.getenv(env_level, default_level))
    # some services (e.g. Langgraph Agent) run in managed environments where log handler already set up
    handlers = os.getenv(env_handlers, default_handlers)
    if "inherit" in handlers:
        return log  # inherit handlers from managed environment (e.g. Langgraph or Lambda)
    for it in handlers.split(","):
        if it == "stdout":
            h = logging.StreamHandler()
            h.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
            log.addHandler(h)
        # add other handlers (e.g. file, external services) here as needed
    return log


def safe_in(key, container) -> bool:
    return key is not None and container is not None and key in container


def safe_len(val) -> int:
    return 0 if val is None else len(val)


def safe_decode(binary) -> str | None:
    return None if binary is None else binary.decode("utf-8")


def safe_clip(val: int | float | None,
              lower: int | float | None = None,
              upper: int | float | None = None,
              default: int | float = 0) -> int | float:
    check_true(lower is None or upper is None or lower <= upper, "Lower bound must be less than or equal to upper bound")
    if val is None:
        return default
    if lower is not None and val < lower:
        return lower
    if upper is not None and val > upper:
        return upper
    return val


def safe_int(val: str | int | None, default: int = 0) -> int:
    if val is None:
        return default
    if isinstance(val, int):
        return val
    try:
        return int(val)
    except ValueError:
        return default


def safe_float(val: str | int | float | None, default: float = 0) -> float:
    if val is None:
        return default
    if isinstance(val, float):
        return val
    try:
        return float(val)
    except ValueError:
        return default


def safe_json_loads(val: str | None, default=None):
    if val is None:
        return default
    try:
        return json.loads(val)  # this also covers standalone json arrays and primitives, not only objects
    except ValueError:
        try:
            # checking if a json object is embedded into a string, e.g. Markdown tags
            json_start = safe_index(val, "{")
            json_end = safe_index(val, "}", last=True)
            json_content = val[json_start:json_end + 1]
            return json.loads(json_content) if safe_len(json_content) > 0 else default
        except ValueError:
            return default


def safe_json_dumps(val: str | None, default=None, cls=None):
    if val is None:
        return default
    try:
        return json.dumps(val, cls=cls)
    except (TypeError, ValueError):
        return default


def safe_index(s: str, sub: str, last=False) -> int:
    try:
        if safe_len(s) == 0:
            return -1
        return s.rindex(sub) if last else s.index(sub)
    except ValueError:
        return -1


def check_true(cond: bool, msg: str = ""):
    if not cond:
        raise CheckException(msg)


def check_false(cond: bool, msg: str = ""):
    check_true(not cond, msg)


def check_not_none(val, msg: str = ""):
    check_true(val is not None, msg)


def check_not_empty(val, msg: str = ""):
    check_true(safe_len(val) > 0, msg)


def not_none(val, msg: str = ""):
    check_not_none(val, msg)
    return val


def not_empty(val, msg: str = ""):
    check_not_empty(val, msg)
    return val


def default_if_none(val, default):
    if val is not None:
        return val
    return default() if isinstance(default, Callable) else default


def default_if_absent(d: dict | None, key, default):
    return default if d is None or key is None else d.get(key, default)


def none_if_absent(d: dict | None, key):
    return default_if_absent(d, key, None)


def filter_none(it: list | dict) -> list | dict:
    if len(it) == 0:
        return it
    return [v for v in it if v is not None] if isinstance(it, list) \
        else {k: v for k, v in it.items() if k is not None and v is not None}


def softmax_normalize(data: list[float]) -> list[float]:
    if safe_len(data) == 0:
        return data
    max_val = max(data)
    exp_data = [math.exp(x - max_val) for x in data]  # subtract max for numerical stability
    sum_exp = sum(exp_data)
    return [x / sum_exp for x in exp_data]


def random_select(data: dict[Any, float], normalize=True) -> Any:
    """
    Normalizes and randomly selects a key from the input dictionary based on the values as weights.
    If all values are zero, selects uniformly at random.
    """
    keys = list(data.keys())
    weights = [data[k] for k in keys]
    if normalize:
        weights = softmax_normalize(weights)
    total = sum(weights)
    check_true(abs(1 - total) < 1e-9, "Weights must sum to 1 with +-1e-9")
    check_true(all([w >= 0 for w in weights]), "Weights must be non-negative")
    r = random.uniform(0, total)
    for i, k in enumerate(keys[:-1]):
        if r < weights[i]:
            return k
        r -= weights[i]
    return keys[-1]


class CheckException(Exception):
    def __init__(self, msg: str = ""):
        super().__init__(msg)


class ExtendedJsonEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Enum):
            return obj.name
        if isinstance(obj, datetime.datetime):
            return obj.timestamp()
        if isinstance(obj, set):
            return list(obj)
        return super().default(obj)
