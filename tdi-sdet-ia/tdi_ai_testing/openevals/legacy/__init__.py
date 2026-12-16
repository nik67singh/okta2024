"""Legacy OpenEvals evaluators, retained for backwards compatibility.

The active evaluation surface is :mod:`tdi_ai_testing.openevals.geval` and
:mod:`tdi_ai_testing.openevals.consolidated_report`. The evaluators below predate
that refactor and are still imported directly by the evaluator test suite
(``from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge``), so this
package must re-export them — otherwise those test modules fail at collection with
``ImportError``.
"""

from .evaluators import create_bedrock_llm_judge

__all__ = ["create_bedrock_llm_judge"]
