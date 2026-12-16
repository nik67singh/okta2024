"""StudioEntityType — the properties the RBAC code relies on, and one it must not acquire.

This file used to also pin the mirror against the `CREATE TYPE studio_entity_type` DDL, by
scanning the migration that declared it. That migration is no longer in this repo, so there is
nothing here to check the labels against: the enum is an UNVERIFIED copy of a database type, and
whether it has drifted can only be answered against the migration chain wherever it now lives.
Nothing below detects an added or renamed label — see the note on StudioEntityType itself.

What is still checked is everything that is local: how a member renders when interpolated, and
that the per-type registries in middleware/rbac.py stay reachable by the raw strings HTTP hands
them.
"""
import pytest

from enums import StudioEntityType
from middleware import rbac


@pytest.mark.parametrize(
    "render",
    [
        pytest.param(lambda m: f"{m}", id="f-string"),
        pytest.param(lambda m: "%s" % m, id="percent-s"),
        pytest.param(lambda m: format(m), id="format"),
        pytest.param(lambda m: "{}".format(m), id="str-format"),
        pytest.param(lambda m: str(m), id="str"),
    ],
)
def test_a_member_renders_as_the_bare_label(render):
    """Every way rbac.py interpolates an entity type must produce "skill".

    Python 3.11 made __format__ on mixin enums include the class name, so the default would put
    "StudioEntityType.Skill" into the audit field middleware/rbac.py builds as
    f"{entity_type}:{entity_id}" and into the user-facing "No such {entity_type}" 404 detail. The
    __str__ override on StudioEntityType exists for this; the failure mode is a wrong string, not
    an exception, so this is the only thing that would notice its removal.
    """
    assert render(StudioEntityType.Skill) == "skill"


def test_repr_still_names_the_class():
    """The __str__ override is for interpolation, not debugging: %r in the _live_entity_ids
    warning should still say which enum a value came from."""
    assert repr(StudioEntityType.Skill) == "<StudioEntityType.Skill: 'skill'>"


def test_eval_is_not_a_member():
    """An eval has no owner row of its own (R3). A label here would invent a place to write one,
    which is the same mistake owner_managed_entity_types() refuses to make."""
    assert "eval" not in [m.value for m in StudioEntityType]


@pytest.mark.parametrize(
    "registry", [rbac._ENTITY_EXISTS, rbac._LIVE_ENTITY_IDS]
)
def test_registries_resolve_from_the_raw_string_a_path_param_carries(registry):
    """The `str` mixin doing its job, and the reason it cannot be dropped.

    These registries are keyed by enum members but every HTTP lookup arrives as a plain string
    off request.path_params. A bare Enum would hash differently and turn each of those into a
    miss — which for _ENTITY_EXISTS raises NotImplementedError (a 500 on a route that should
    404) and for _LIVE_ENTITY_IDS silently reports soft-deleted entities as owned.
    """
    assert registry[StudioEntityType.Skill] is registry["skill"]


def test_registry_keys_are_all_real_enum_members():
    """A typo'd key is unreachable rather than loud: entity_exists would raise for the type it
    was meant to register, and only for that type.

    Compares the keys as-is instead of via str(): on a `str, Enum` mixin, Enum.__str__ wins, so
    str(StudioEntityType.Skill) is "StudioEntityType.Skill" and every assertion built on it
    would be quietly wrong. Set containment goes through __hash__/__eq__, which the mixin does
    inherit from str.
    """
    labels = {m.value for m in StudioEntityType}
    for registry in (rbac._ENTITY_EXISTS, rbac._LIVE_ENTITY_IDS):
        assert set(registry) <= labels
