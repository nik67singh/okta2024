# Dataset Changelog

Track all reference answer refreshes with context, reviewer, and before/after scores.
Only refresh when: (1) a deliberate agent change occurred, (2) dry-run was reviewed,
(3) a human confirmed new answers are correct/better, (4) you can articulate WHY outputs changed.

---

## sanity-small-prod

### 2026-04-10 — Initial refresh (baseline)
- **Trigger**: Stale references from production DB extraction. References were point-in-time
  snapshots of old agent outputs that no longer matched current (better) agent behavior.
  This was a data pipeline issue, not an agent regression.
- **Delta**: 30/30 examples updated, avg similarity to old refs: 0.74
- **Reviewer**: hrishikesh.kumar
- **Eval before**: correctness=0.15, hallucination=0.43, relevance=0.45, semantic_similarity=0.71
- **Eval after**: correctness=0.95, hallucination=0.90, relevance=0.83, semantic_similarity=0.96
- **Notes**: First-ever reference refresh. All examples reviewed via `--dry-run`.
  Low-similarity outliers (0.36, 0.48) are cases where the agent now correctly
  deflects questions outside its domain rather than hallucinating answers.

---

## routing-sanity

_No refreshes yet. This dataset uses trajectory annotations (expected_skill, expected_nodes)
which are structural — they don't go stale the same way reference answers do._

---

## known-bad

_No refreshes expected. This dataset contains hand-crafted failure examples with intentionally
wrong/adversarial inputs. References here are human-written "ideal" outputs, not agent snapshots._
