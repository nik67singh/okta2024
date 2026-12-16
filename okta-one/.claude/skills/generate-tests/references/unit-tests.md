# Unit / function-level tests

These call real developer code directly, with no network or credentials, so they run automatically.

## File shape

```python
"""Generated from intake '<intake_id>' (<ticket key>) by the generate-tests skill.

Run with the command recorded in <report_dir>/blueprint.md (from <run_dir>).
Edits are overwritten by the next run.
"""
import re
from pathlib import Path

import pytest

import <import_module> as target_module          # the real module
from <import_module> import <symbol>

# Expected values copied from the intake (NOT from the implementation's own data).
EXPECTED = {...}


def test_imports_selected_source_file():
    """Guard: the imported module is the selected checkout, not an installed copy."""
    expected = (Path.cwd() / "<source_file relative to run_dir>").resolve()
    assert Path(target_module.__file__).resolve() == expected
```

## Rules

1. **Real code only.** Import the target symbol from `unit.targets[].import_module`. Never copy its body, re-implement it, or mock the function under test. Patch only external boundaries: network clients, DB connections, clocks, environment variables, filesystem locations.
2. **Independent expectations.** Expected values come from the intake (`expected_values` and each requirement's `expected`), written as literals in the test file. Never compute an expected value from the module's own constants or lookup tables. Otherwise a wrong value in the code makes a matching, falsely passing test.
3. **Source guard first.** Run the command from `paths.run_dir`, so `Path.cwd()` is that directory. The guard catches an installed package with the same name shadowing the checkout.
4. **One test function per requirement; parametrize the variations.** Use `@pytest.mark.parametrize(..., ids=[...])`, with IDs that start with the requirement ID, e.g. `REQ-02-flush_cache-with-rag:search`. Name functions `test_reqNN_<what>` so they map to their requirement even without parameters.
5. **Positive cases assert the actual result:** `assert fn(...) is None`, `== expected`, specific fields. A bare "no exception" is not enough.
6. **Negative cases prove the reason:** `pytest.raises(<Error>, match=...)`, with each dynamic piece passed through `re.escape`, e.g. `".*".join(re.escape(p) for p in [tool, scope])`. This way the test fails if the code raises for a different reason.
7. **Environment state through `monkeypatch`:** `monkeypatch.setenv` / `delenv` in a fixture (autouse for the common "feature on" state) or in the test itself. Never leave changes behind; never set `os.environ` directly.
8. **Boundaries and edge cases from the intake only:** lookalike values, empty values, case variants and type variants are tested when a requirement asks for them. Interesting behaviour that no requirement covers goes into "Source observations" in the blueprint.
9. **Already covered vs generate:** if an existing test independently asserts a requirement, mark it `already covered` and don't duplicate it. If it only touches part of the requirement, or reads its expectation from the implementation, mark it `partially covered` and generate the full version.
10. **Stable output:** same intake → same file. Keep requirement order and intake order for parameters; no timestamps, random values or set iteration.

## Typical reasons for BLOCKED

- The target module can't be imported with the available interpreter (missing dependency). Report the missing package; don't install it.
- Importing the module has side effects you can't neutralise with `monkeypatch` before import (network calls at import time, `.env` loading that reads secrets). Report it and ask whether to proceed with a narrower target.
