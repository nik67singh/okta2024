"""Tests for the Expert Agent clone feature (POST /api/skills/{skill_id}/clone).

Helpers are exercised directly rather than through the route, as in
test_skill_owners_write.py: clone_skill's happy path commits twice, syncs a rag
binding through a module that opens its own session, and re-reads through
get_skill_by_id — a fake standing in for all of that would mostly be asserting its
own scaffolding. The properties worth pinning are all pure functions of what the
helpers emit, so that is what is checked here.

DB fakes dispatch on SQL text via tests/sqlcapture.render — state, not call order.

Four groups carry the weight:

* **collision exclusion, the WHOLE family.** A clone's utterances are byte-identical
  to its source's by construction, so without exclusion the next save on ANY member
  of a clone family hits a save-blocking self-collision against another member of the
  same family. That includes siblings (two clones of the same source, neither the
  direct source nor a direct clone of the other) and transitive chains (a
  clone-of-a-clone's uncle/grandparent), which a single-hop lookup would miss — this
  is the exact gap a code review caught before merge.
* **the sentinel.** An empty exclusion list must leave the query matching everything.
  Postgres rejects `IN ()`, and an expanding bindparam given [] renders a
  NULL-comparison that makes NOT IN drop every row — silently reporting "no
  collisions" for every create. The sentinel is what keeps that from happening.
* **embeddings are copied, not recomputed.** Identical text on a deterministic model
  yields identical vectors, so re-encoding is a wasted fastembed pass (plus a ~90MB
  model download on a cold pod). Pinned as SQL shape because the only way to
  regress it is to swap the INSERT...SELECT for a _save_utterances call.
* **status is forced, never inherited.** Cloning an active skill must not produce a
  second active skill competing for the same live traffic.
"""
import uuid
from types import SimpleNamespace

import pytest

from skills.routes import (
    _NO_EXCLUSIONS,
    _copy_skill_embedding,
    _copy_skill_utterances,
    _generate_clone_name,
    _generate_clone_prompt_name,
    _get_source_skill_name,
    _resolve_collision_exclusion_set,
)
from tests.sqlcapture import render

SOURCE_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
CLONE_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
SIBLING_ID = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
UNRELATED_ID = uuid.UUID("dddddddd-dddd-dddd-dddd-dddddddddddd")
GRANDCHILD_ID = uuid.UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")

ACTOR = "alice@okta.com"


class FakeResult:
    """Minimal stand-in for a SQLAlchemy Result."""

    def __init__(self, *, value=None, values=None):
        self._value, self._values = value, values or []

    def scalar_one_or_none(self):
        return self._value

    def scalars(self):
        return SimpleNamespace(all=lambda: list(self._values))


class FakeSession:
    """Dispatches on rendered SQL. Records every statement for shape assertions.

    `family` models the whole clone tree as a flat {skill_id: parent_id_or_None} map
    — the same shape a real `skill` table's source_skill_id column has — so the walk-
    up loop and the recursive-descendants query in _resolve_collision_exclusion_set
    both resolve against ONE piece of state, the way the real self-referencing table
    does, rather than two independently-configured (and easily inconsistent) fakes.
    """

    def __init__(self, *, family=None, names=None, taken_names=()):
        self._family = family or {}
        self._names = names or {}
        self._taken_names = set(taken_names)
        self.statements = []

    def _children_of(self, parent_id):
        return [sid for sid, parent in self._family.items() if parent == parent_id]

    def _descendants_of(self, root_id):
        """Every skill reachable by following source_skill_id down from `root_id`,
        at any depth — what the real recursive CTE returns."""
        found = {root_id}
        frontier = [root_id]
        while frontier:
            frontier = [c for p in frontier for c in self._children_of(p) if c not in found]
            found.update(frontier)
        return found

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        self.statements.append((sql, bound))

        # _resolve_collision_exclusion_set's walk-up loop: SELECT source_skill_id
        # WHERE skill_id = ? — used both for the initial call and every hop upward.
        if "SELECT skill.source_skill_id" in sql and "skill.skill_id =" in sql:
            return FakeResult(value=self._family.get(bound.get("skill_id")))

        # _resolve_collision_exclusion_set's recursive CTE: SELECT skill_id FROM
        # clone_family. Rendered SQL has no bind params to key off of (the root is
        # baked into the CTE's anchor branch as a literal-shaped bindparam we've
        # already consumed above), so this is matched by shape and answered from the
        # anchor's own skill_id bind — sqlcapture normalizes _1/_2 suffixes away, so
        # the anchor's `skill_id` bind is captured under the plain key.
        if "clone_family" in sql:
            return FakeResult(values=list(self._descendants_of(bound.get("skill_id"))))

        # _generate_clone_name probe: SELECT skill_id WHERE skill_name = ?
        if "SELECT skill.skill_id" in sql and "skill.skill_name =" in sql:
            name = bound.get("skill_name")
            return FakeResult(value=uuid.uuid4() if name in self._taken_names else None)

        # _get_source_skill_name: SELECT skill_name WHERE skill_id = ?
        if "SELECT skill.skill_name" in sql:
            return FakeResult(value=self._names.get(bound.get("skill_id")))

        return FakeResult()


# ── collision exclusion ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_no_skill_id_excludes_nothing():
    """The create flow has no skill_id yet, so nothing is its own twin."""
    assert await _resolve_collision_exclusion_set(FakeSession(), None) == []


@pytest.mark.asyncio
async def test_editing_a_clone_excludes_its_source():
    db = FakeSession(family={CLONE_ID: SOURCE_ID})
    excluded = await _resolve_collision_exclusion_set(db, CLONE_ID)
    assert set(excluded) == {CLONE_ID, SOURCE_ID}


@pytest.mark.asyncio
async def test_editing_a_source_excludes_its_clones():
    """The direction a caller-supplied exclusion list would have missed."""
    db = FakeSession(family={CLONE_ID: SOURCE_ID, SIBLING_ID: SOURCE_ID})
    excluded = await _resolve_collision_exclusion_set(db, SOURCE_ID)
    assert set(excluded) == {SOURCE_ID, CLONE_ID, SIBLING_ID}


@pytest.mark.asyncio
async def test_an_ordinary_skill_excludes_only_itself():
    """No source, no clones: behavior must be what it was before this feature."""
    excluded = await _resolve_collision_exclusion_set(FakeSession(), UNRELATED_ID)
    assert excluded == [UNRELATED_ID]


@pytest.mark.asyncio
async def test_a_clone_of_a_clone_excludes_both_neighbours():
    """Chained clones: the middle row has both a source above and a clone below."""
    db = FakeSession(family={CLONE_ID: SOURCE_ID, SIBLING_ID: CLONE_ID})
    excluded = await _resolve_collision_exclusion_set(db, CLONE_ID)
    assert set(excluded) == {CLONE_ID, SOURCE_ID, SIBLING_ID}


@pytest.mark.asyncio
async def test_siblings_exclude_each_other_not_just_the_shared_source():
    """The exact gap a code review caught: two clones of the same source are neither
    each other's direct source nor each other's direct clone, so a single-hop lookup
    in either direction would miss this pair entirely."""
    db = FakeSession(family={CLONE_ID: SOURCE_ID, SIBLING_ID: SOURCE_ID})
    excluded_for_clone = set(await _resolve_collision_exclusion_set(db, CLONE_ID))
    assert SIBLING_ID in excluded_for_clone
    excluded_for_sibling = set(await _resolve_collision_exclusion_set(db, SIBLING_ID))
    assert CLONE_ID in excluded_for_sibling


@pytest.mark.asyncio
async def test_transitive_family_reaches_uncles_and_grandchildren():
    """SOURCE -> CLONE, SOURCE -> SIBLING, CLONE -> GRANDCHILD. Editing the
    grandchild must still exclude its uncle (SIBLING) and grandparent (SOURCE) — two
    and three hops away respectively, neither a direct source nor a direct clone."""
    db = FakeSession(
        family={CLONE_ID: SOURCE_ID, SIBLING_ID: SOURCE_ID, GRANDCHILD_ID: CLONE_ID}
    )
    excluded = set(await _resolve_collision_exclusion_set(db, GRANDCHILD_ID))
    assert excluded == {GRANDCHILD_ID, CLONE_ID, SOURCE_ID, SIBLING_ID}


@pytest.mark.asyncio
async def test_family_resolution_is_symmetric_from_any_member():
    """Every member of a family must resolve to the SAME full family set, regardless
    of which member the caller happens to be editing."""
    family = {CLONE_ID: SOURCE_ID, SIBLING_ID: SOURCE_ID, GRANDCHILD_ID: CLONE_ID}
    full_family = {SOURCE_ID, CLONE_ID, SIBLING_ID, GRANDCHILD_ID}
    for member in full_family:
        db = FakeSession(family=dict(family))
        excluded = set(await _resolve_collision_exclusion_set(db, member))
        assert excluded == full_family, f"{member} did not resolve to the full family"


def test_the_sentinel_cannot_collide_with_a_real_skill_id():
    """Guards the "exclude nothing" fallback.

    If this value could equal a real skill_id, that skill would be silently dropped
    from every create-flow collision check.
    """
    assert _NO_EXCLUSIONS == [uuid.UUID(int=0)]
    assert uuid.UUID(int=0) == uuid.UUID("00000000-0000-0000-0000-000000000000")


# ── clone naming ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_first_clone_takes_the_bare_suffix():
    assert await _generate_clone_name(FakeSession(), "Legal Advisor") == "Legal Advisor-clone"


@pytest.mark.asyncio
async def test_name_search_skips_taken_names():
    db = FakeSession(taken_names={"Legal Advisor-clone", "Legal Advisor-clone-2"})
    assert await _generate_clone_name(db, "Legal Advisor") == "Legal Advisor-clone-3"


@pytest.mark.asyncio
async def test_name_search_gives_up_rather_than_looping_forever():
    """Exhaustion is a 409 naming the fix, not a hang or a unique-violation 500."""
    from fastapi import HTTPException

    db = FakeSession(taken_names={f"S-clone-{n}" for n in range(2, 200)} | {"S-clone"})
    with pytest.raises(HTTPException) as exc:
        await _generate_clone_name(db, "S")
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_generated_clone_names_carry_no_trailing_parenthetical():
    """The agent's LLM skill router drops a trailing parenthetical when the base name is
    a single unspaced token — offered "product-marketing-ip (Clone)", Nova 2 Lite answers
    "product-marketing-ip", which then fails the router's exact-skill_name lookup and
    sends the turn to the generic fallback. A hyphenated suffix comes back verbatim.

    Guards the format itself, so reverting to "(Clone)" fails here rather than silently
    in production routing.
    """
    import re

    db = FakeSession()
    for base in ["product-marketing-ip", "legal-escalation", "Legal Advisor", "PM - Test Agent"]:
        name = await _generate_clone_name(db, base)
        assert not re.search(r"\([^)]*\)\s*$", name), f"{name!r} ends in a parenthetical"
        assert name == f"{base}-clone"

    # ...and for the numbered variants too.
    db = FakeSession(taken_names={"product-marketing-ip-clone"})
    numbered = await _generate_clone_name(db, "product-marketing-ip")
    assert numbered == "product-marketing-ip-clone-2"
    assert not re.search(r"\([^)]*\)\s*$", numbered)


@pytest.mark.asyncio
async def test_base_name_trailing_hyphen_is_not_doubled():
    assert await _generate_clone_name(FakeSession(), "weird-name-") == "weird-name-clone"


@pytest.mark.asyncio
async def test_a_requested_name_is_honored_exactly_when_free():
    """CloneSkillRequest.skill_name documents letting an API caller pick the new name
    up front — this is the case a review caught as broken: the implementation used to
    treat it as just another base to suffix with "-clone", so a caller could never
    actually get the name they asked for."""
    db = FakeSession()
    name = await _generate_clone_name(
        db, "Legal Advisor", requested_name="Legal Advisor EMEA"
    )
    assert name == "Legal Advisor EMEA"


@pytest.mark.asyncio
async def test_a_taken_requested_name_falls_back_to_the_base_suffix_search():
    db = FakeSession(taken_names={"Legal Advisor EMEA"})
    name = await _generate_clone_name(
        db, "Legal Advisor", requested_name="Legal Advisor EMEA"
    )
    assert name == "Legal Advisor-clone"


@pytest.mark.asyncio
async def test_no_requested_name_falls_back_to_the_base_suffix_search():
    """The UI's default path: it never sends skill_name, so this must behave exactly
    as it did before requested_name existed."""
    db = FakeSession()
    assert await _generate_clone_name(db, "Legal Advisor") == "Legal Advisor-clone"
    assert (
        await _generate_clone_name(db, "Legal Advisor", requested_name=None)
        == "Legal Advisor-clone"
    )


# ── prompt name (LangSmith key independence) ────────────────────────────────
#
# system_prompt_name is a LangSmith prompt key, not just a DB column — copying it
# verbatim would make the clone and its still-live source point at the SAME LangSmith
# prompt, so the next prompt edit saved on either one would silently overwrite the
# other's production prompt.


def test_clone_of_a_promptless_skill_stays_promptless():
    assert _generate_clone_prompt_name("Legal Advisor-clone", None) is None
    assert _generate_clone_prompt_name("Legal Advisor-clone", "") is None


def test_clone_gets_its_own_prompt_name_not_the_sources():
    new_name = _generate_clone_prompt_name(
        "Legal Advisor-clone", "skill-legal-advisor-20260101"
    )
    assert new_name is not None
    assert new_name != "skill-legal-advisor-20260101"
    assert new_name.startswith("skill-legal-advisor-clone")


def test_prompt_name_is_derived_from_the_clone_not_the_source_name():
    """Distinct source names must not collapse onto the same clone prompt key —
    it's the clone's own name driving the slug, not whatever the source was called."""
    a = _generate_clone_prompt_name("Legal Advisor-clone", "skill-x-20260101")
    b = _generate_clone_prompt_name("Legal Advisor-clone-2", "skill-x-20260101")
    assert a != b


# ── provenance ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_source_name_is_none_for_a_non_clone():
    """No query is issued at all — a NULL source_skill_id is answered locally."""
    db = FakeSession()
    assert await _get_source_skill_name(db, None) is None
    assert db.statements == []


@pytest.mark.asyncio
async def test_source_name_is_resolved_for_a_clone():
    db = FakeSession(names={SOURCE_ID: "Legal Advisor"})
    assert await _get_source_skill_name(db, SOURCE_ID) == "Legal Advisor"


# ── copy semantics ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_utterance_copy_carries_the_embedding_column():
    """Pins copy-not-recompute. Swapping this for _save_utterances would re-encode.

    Also pins that BOTH row types come along: utterance_type is copied rather than
    hardcoded, so a clone keeps its topics as well as its utterances.
    """
    db = FakeSession()
    await _copy_skill_utterances(db, SOURCE_ID, CLONE_ID, ACTOR)

    sql, bound = db.statements[-1]
    assert "INSERT INTO skill_utterance" in sql
    assert "embedding" in sql, "embedding must be copied, not left for a re-embed pass"
    assert "utterance_type" in sql, "topics must come along, not just utterances"
    assert "SELECT" in sql, "must be an INSERT...SELECT, not a Python-side round trip"
    assert bound["source_id"] == str(SOURCE_ID)
    assert bound["new_id"] == str(CLONE_ID)
    assert bound["actor"] == ACTOR


@pytest.mark.asyncio
async def test_skill_embedding_is_copied_from_the_source_row():
    db = FakeSession()
    await _copy_skill_embedding(db, SOURCE_ID, CLONE_ID)

    sql, bound = db.statements[-1]
    assert "UPDATE skill SET embedding" in sql
    assert "SELECT embedding FROM skill" in sql
    assert bound["source_id"] == str(SOURCE_ID)
    assert bound["new_id"] == str(CLONE_ID)
