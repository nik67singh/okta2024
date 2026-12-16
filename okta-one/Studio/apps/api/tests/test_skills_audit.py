"""Unit tests for the `_audit()` wiring added to `skills.routes` mutating handlers.

Mirrors the pattern in `tests/rag/test_routes_audit.py`: each handler is exercised
directly (bypassing the FastAPI/HTTP layer) with a mocked `AsyncSession` and heavy
side effects (Bedrock, LangSmith, embeddings, rag binding sync) patched out, then
`skills.routes.audit` — the generalized `util.audit.audit` helper, as imported into
this module — is patched so the emitted action/target/field payload can be asserted
without a real Postgres connection or external services.

Every handler calls the real (unmocked) `skills.routes._audit` wrapper, which adds
the `skills_audit=True` field before delegating to the patched `audit()` — so
`kwargs["skills_audit"]` below verifies that tag, mirroring RAG's `rag_audit=True`.
"""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

import skills.routes as routes
from middleware.rbac import Principal
from schemas import (
    AddSkillToolRequest,
    BulkDeleteUtterancesRequest,
    CloneSkillRequest,
    CreateCategoryRequest,
    CreateSkillRequest,
    EditUtteranceRequest,
    UpdateSkillRequest,
)

SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
SOURCE_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
UTTERANCE_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
TOOL_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
CATEGORY_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
CREATED_AT = datetime(2026, 9, 17, 9, 30, tzinfo=timezone.utc)

ACTOR = "actor@okta.com"


def _principal(email=ACTOR):
    return Principal(user_id=uuid.uuid4(), email=email, is_super_admin=False, groups=[])


class _EmptyResult:
    def scalar_one_or_none(self):
        return None

    def scalars(self):
        return self

    def all(self):
        return []

    def fetchall(self):
        return []


def _mock_db():
    db = AsyncMock()
    db.execute.return_value = _EmptyResult()
    # add() is synchronous on a real AsyncSession; AsyncMock would otherwise make it
    # return an unawaited coroutine.
    db.add = MagicMock()
    return db


# ── skill_category.create ────────────────────────────────────────────────────


async def test_create_skill_category_emits_audit_event():
    db = _mock_db()

    def _refresh(row):
        row.category_id = CATEGORY_ID

    db.refresh.side_effect = _refresh

    with patch.object(routes, "audit") as audit_mock:
        await routes.create_skill_category(
            CreateCategoryRequest(category_name="Billing", category_description="Billing topics"),
            db=db,
            principal=_principal(),
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill_category.create"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill_category"
    assert kwargs["target_id"] == str(CATEGORY_ID)
    assert kwargs["after"]["category_name"] == "Billing"
    assert kwargs["skills_audit"] is True


# ── skill.create ──────────────────────────────────────────────────────────────


async def test_create_skill_emits_audit_event():
    db = _mock_db()

    def _refresh(row):
        row.skill_id = SKILL_ID
        row.created_at = CREATED_AT
        row.updated_at = CREATED_AT

    db.refresh.side_effect = _refresh

    payload = CreateSkillRequest(
        skill_name="Password Reset",
        skill_description="Helps users reset passwords",
        category_id=str(CATEGORY_ID),
    )

    with patch.object(routes, "_reserve_skill_name", new=AsyncMock()), \
         patch.object(routes, "_save_utterances", new=AsyncMock()), \
         patch.object(routes, "_generate_utterances_via_bedrock", new=AsyncMock(return_value=[])), \
         patch.object(routes, "_replace_topics", new=AsyncMock()), \
         patch.object(routes, "sync_skill_binding", new=AsyncMock()), \
         patch.object(routes, "_fetch_utterances", new=AsyncMock(return_value=[])), \
         patch.object(routes, "_generate_and_store_embedding", new=AsyncMock()), \
         patch.object(routes, "grant_owner", new=AsyncMock(return_value=True)), \
         patch.object(routes, "_get_primary_category", new=AsyncMock(return_value=None)), \
         patch.object(routes, "_fetch_skill_owners", new=AsyncMock(return_value=[])), \
         patch.object(routes, "_get_collection_name", new=AsyncMock(return_value=None)), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        await routes.create_skill(payload, db=db, authorization="Bearer x", principal=_principal())

    # The automatic creator ownership grant is audited alongside the create itself.
    assert audit_mock.call_count == 2
    grant_args, grant_kwargs = audit_mock.call_args_list[0]
    assert grant_args[0] == "entity_owner.grant"
    assert grant_kwargs["grantee_email"] == ACTOR
    assert grant_kwargs["rbac_audit"] is True
    args, kwargs = audit_mock.call_args_list[1]
    assert args[0] == "skill.create"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill"
    assert kwargs["target_id"] == str(SKILL_ID)
    assert kwargs["after"]["skill_name"] == "Password Reset"
    assert kwargs["skills_audit"] is True


# ── skill.clone ───────────────────────────────────────────────────────────────


async def test_clone_skill_emits_audit_event():
    db = _mock_db()
    source = SimpleNamespace(
        skill_id=SOURCE_ID,
        skill_name="Password Reset",
        skill_description="d",
        system_prompt_name=None,
        collection_id=None,
        collection_source=None,
        is_fga=False,
        min_confidence=0.7,
        escalation_rule=None,
        guardrail_config=None,
        category_id=CATEGORY_ID,
    )
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=source))

    def _refresh(row):
        row.skill_id = SKILL_ID

    db.refresh.side_effect = _refresh

    with patch.object(routes, "_generate_clone_name", new=AsyncMock(return_value="Password Reset-clone")), \
         patch.object(routes, "_generate_clone_prompt_name", return_value=None), \
         patch.object(routes, "grant_owner", new=AsyncMock()), \
         patch.object(routes, "active_owners_by_entity", new=AsyncMock(return_value={})), \
         patch.object(routes, "_reconcile_skill_owners", new=AsyncMock()), \
         patch.object(routes, "_copy_skill_tool_configs", new=AsyncMock(return_value=2)), \
         patch.object(routes, "_copy_skill_utterances", new=AsyncMock()), \
         patch.object(routes, "_copy_skill_embedding", new=AsyncMock()), \
         patch.object(routes, "sync_skill_binding", new=AsyncMock()), \
         patch.object(routes, "get_skill_by_id", new=AsyncMock(return_value="saved")), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        result = await routes.clone_skill(
            str(SOURCE_ID),
            CloneSkillRequest(),
            db=db,
            authorization="Bearer x",
            principal=_principal(),
        )

    assert result == "saved"
    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill.clone"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill"
    assert kwargs["target_id"] == str(SKILL_ID)
    assert kwargs["source_skill_id"] == str(SOURCE_ID)
    assert kwargs["tools_copied"] == 2
    assert kwargs["skills_audit"] is True


async def test_clone_skill_carries_over_the_sources_owners():
    """BTGAI-3311: the clone starts with the source's owners PLUS the cloning actor,
    not just the actor alone — the source's owner set is display data active_owners_by_entity
    already exposes, unioned with whoever is cloning, and _reconcile_skill_owners (which only
    grants here, since the brand-new clone has no owners yet to revoke) is what applies it."""
    db = _mock_db()
    source = SimpleNamespace(
        skill_id=SOURCE_ID,
        skill_name="Password Reset",
        skill_description="d",
        system_prompt_name=None,
        collection_id=None,
        collection_source=None,
        is_fga=False,
        min_confidence=0.7,
        escalation_rule=None,
        guardrail_config=None,
        category_id=CATEGORY_ID,
    )
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=source))

    def _refresh(row):
        row.skill_id = SKILL_ID

    db.refresh.side_effect = _refresh

    source_owner = SimpleNamespace(email="dana@okta.com")
    reconcile_mock = AsyncMock()
    grant_owner_mock = AsyncMock()
    cloner = _principal()

    with patch.object(routes, "_generate_clone_name", new=AsyncMock(return_value="Password Reset-clone")), \
         patch.object(routes, "_generate_clone_prompt_name", return_value=None), \
         patch.object(routes, "grant_owner", new=grant_owner_mock), \
         patch.object(
             routes,
             "active_owners_by_entity",
             new=AsyncMock(return_value={str(SOURCE_ID): [source_owner]}),
         ), \
         patch.object(routes, "_reconcile_skill_owners", new=reconcile_mock), \
         patch.object(routes, "_copy_skill_tool_configs", new=AsyncMock(return_value=2)), \
         patch.object(routes, "_copy_skill_utterances", new=AsyncMock()), \
         patch.object(routes, "_copy_skill_embedding", new=AsyncMock()), \
         patch.object(routes, "sync_skill_binding", new=AsyncMock()), \
         patch.object(routes, "get_skill_by_id", new=AsyncMock(return_value="saved")), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit"):
        await routes.clone_skill(
            str(SOURCE_ID),
            CloneSkillRequest(),
            db=db,
            authorization="Bearer x",
            principal=cloner,
        )

    # The clone's freshly generated skill_id isn't known ahead of time (it's a fresh
    # uuid4() at construction, not something db.refresh's mock backfills until later) —
    # so cross-check against what grant_owner was handed for the SAME new_skill.skill_id.
    grant_owner_mock.assert_called_once()
    granted_skill_id = grant_owner_mock.call_args.args[3]

    reconcile_mock.assert_called_once()
    args, kwargs = reconcile_mock.call_args
    assert args[1] == granted_skill_id
    assert set(args[2]) == {"dana@okta.com", cloner.email}
    assert kwargs["granted_by"] == cloner.user_id


# ── skill.update ──────────────────────────────────────────────────────────────


async def test_update_skill_emits_audit_event_with_changes():
    db = _mock_db()
    skill = SimpleNamespace(
        skill_id=SKILL_ID,
        skill_name="Password Reset",
        skill_description="old description",
        status="draft",
        min_confidence=0.7,
        collection_id=None,
        collection_source=None,
        guardrail_config=None,
        escalation_rule=None,
        system_prompt_name=None,
        updated_at=None,
        last_updated_by=None,
    )

    with patch.object(routes, "_locking_rows_for_utterance_mutations", new=AsyncMock(return_value=(skill, []))), \
         patch.object(routes, "get_skill_by_id", new=AsyncMock(return_value="saved")), \
         patch.object(routes, "_replace_topics", new=AsyncMock()), \
         patch.object(routes, "_fetch_utterances", new=AsyncMock(return_value=[])), \
         patch.object(routes, "_generate_and_store_embedding", new=AsyncMock()), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        result = await routes.update_skill(
            str(SKILL_ID),
            UpdateSkillRequest(skill_description="new description"),
            db=db,
            authorization="Bearer x",
            principal=_principal(),
        )

    assert result == "saved"
    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill.update"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill"
    assert kwargs["target_id"] == str(SKILL_ID)
    assert kwargs["changes"]["skill_description"] == {"old": "old description", "new": "new description"}
    assert kwargs["skills_audit"] is True


# ── skill_utterance.edit ──────────────────────────────────────────────────────


async def test_edit_skill_utterance_emits_audit_event():
    db = _mock_db()
    skill = SimpleNamespace(
        skill_id=SKILL_ID, skill_name="Password Reset", skill_description="d",
        updated_at=None, last_updated_by=None,
    )
    utterance = SimpleNamespace(
        utterance_id=UTTERANCE_ID, skill_id=SKILL_ID,
        utterance_text="how do I reset my password", utterance_type="utterance",
        created_by="author@okta.com", created_at=CREATED_AT, last_updated_by="prior@okta.com",
        updated_at=CREATED_AT,
    )

    update_result = MagicMock(rowcount=1)
    db.execute = AsyncMock(return_value=update_result)

    with patch.object(routes, "_locking_rows_for_utterance_mutations", new=AsyncMock(return_value=(skill, [utterance]))), \
         patch.object(routes, "_get_embedding_model", return_value=SimpleNamespace(
             embed=lambda texts: iter([SimpleNamespace(tolist=lambda: [0.1, 0.2])])
         )), \
         patch.object(routes, "_fetch_utterances", new=AsyncMock(return_value=[])), \
         patch.object(routes, "_generate_and_store_embedding", new=AsyncMock()), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        await routes.edit_skill_utterance(
            str(SKILL_ID),
            str(UTTERANCE_ID),
            EditUtteranceRequest(utterance_text="how do I change my password"),
            db=db,
            authorization="Bearer x",
            principal=_principal(),
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill_utterance.edit"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill_utterance"
    assert kwargs["target_id"] == str(UTTERANCE_ID)
    assert kwargs["skill_id"] == str(SKILL_ID)
    assert kwargs["before"] == "how do I reset my password"
    assert kwargs["after"] == "how do I change my password"
    assert kwargs["skills_audit"] is True


async def test_edit_skill_utterance_noop_save_does_not_audit():
    db = _mock_db()
    skill = SimpleNamespace(
        skill_id=SKILL_ID, skill_name="Password Reset", skill_description="d",
        updated_at=None, last_updated_by=None,
    )
    utterance = SimpleNamespace(
        utterance_id=UTTERANCE_ID, skill_id=SKILL_ID,
        utterance_text="how do I reset my password", utterance_type="utterance",
        created_by="author@okta.com", created_at=CREATED_AT, last_updated_by="prior@okta.com",
        updated_at=CREATED_AT,
    )

    with patch.object(routes, "_locking_rows_for_utterance_mutations", new=AsyncMock(return_value=(skill, [utterance]))), \
         patch.object(routes, "audit") as audit_mock:
        await routes.edit_skill_utterance(
            str(SKILL_ID),
            str(UTTERANCE_ID),
            EditUtteranceRequest(utterance_text="how do I reset my password"),
            db=db,
            authorization=None,
            principal=_principal(),
        )

    audit_mock.assert_not_called()


# ── skill_utterance.bulk_delete ───────────────────────────────────────────────


async def test_bulk_delete_skill_utterances_emits_audit_event():
    db = _mock_db()
    skill = SimpleNamespace(
        skill_id=SKILL_ID, skill_name="Password Reset", skill_description="d",
        updated_at=None, last_updated_by=None,
    )
    deleted_ids = [UTTERANCE_ID]
    delete_result = MagicMock()
    delete_result.scalars.return_value.all.return_value = deleted_ids
    db.execute = AsyncMock(return_value=delete_result)

    with patch.object(routes, "_locking_rows_for_utterance_mutations", new=AsyncMock(return_value=(skill, []))), \
         patch.object(routes, "_fetch_utterances", new=AsyncMock(return_value=[])), \
         patch.object(routes, "_generate_and_store_embedding", new=AsyncMock()), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        await routes.bulk_delete_skill_utterances(
            str(SKILL_ID),
            BulkDeleteUtterancesRequest(utterance_ids=[str(UTTERANCE_ID)]),
            db=db,
            authorization="Bearer x",
            principal=_principal(),
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill_utterance.bulk_delete"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill"
    assert kwargs["target_id"] == str(SKILL_ID)
    assert kwargs["deleted_utterance_ids"] == [str(UTTERANCE_ID)]
    assert kwargs["count"] == 1
    assert kwargs["skills_audit"] is True


async def test_bulk_delete_with_nothing_deleted_does_not_audit():
    db = _mock_db()
    skill = SimpleNamespace(
        skill_id=SKILL_ID, skill_name="Password Reset", skill_description="d",
        updated_at=None, last_updated_by=None,
    )
    delete_result = MagicMock()
    delete_result.scalars.return_value.all.return_value = []
    db.execute = AsyncMock(return_value=delete_result)

    with patch.object(routes, "_locking_rows_for_utterance_mutations", new=AsyncMock(return_value=(skill, []))), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        await routes.bulk_delete_skill_utterances(
            str(SKILL_ID),
            BulkDeleteUtterancesRequest(utterance_ids=[str(UTTERANCE_ID)]),
            db=db,
            authorization="Bearer x",
            principal=_principal(),
        )

    audit_mock.assert_not_called()


# ── skill_utterance.delete ────────────────────────────────────────────────────


async def test_delete_skill_utterance_emits_audit_event():
    db = _mock_db()
    skill = SimpleNamespace(
        skill_id=SKILL_ID, skill_name="Password Reset", skill_description="d",
        updated_at=None, last_updated_by=None,
    )
    utterance = SimpleNamespace(
        utterance_id=UTTERANCE_ID, utterance_text="how do I reset my password",
        created_by="author@okta.com", created_at=CREATED_AT, last_updated_by="prior@okta.com",
        updated_at=CREATED_AT,
    )
    delete_result = MagicMock(rowcount=1)
    db.execute = AsyncMock(return_value=delete_result)

    with patch.object(routes, "_locking_rows_for_utterance_mutations", new=AsyncMock(return_value=(skill, [utterance]))), \
         patch.object(routes, "_fetch_utterances", new=AsyncMock(return_value=[])), \
         patch.object(routes, "_generate_and_store_embedding", new=AsyncMock()), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        await routes.delete_skill_utterance(
            str(SKILL_ID),
            str(UTTERANCE_ID),
            db=db,
            authorization="Bearer x",
            principal=_principal(),
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill_utterance.delete"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill_utterance"
    assert kwargs["target_id"] == str(UTTERANCE_ID)
    assert kwargs["skill_id"] == str(SKILL_ID)
    assert kwargs["utterance_text"] == "how do I reset my password"
    assert kwargs["skills_audit"] is True


# ── skill.delete ──────────────────────────────────────────────────────────────


async def test_delete_skill_emits_audit_event():
    db = _mock_db()
    skill = SimpleNamespace(
        skill_id=SKILL_ID, skill_name="Password Reset", deleted_at=None, updated_at=None,
    )
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=skill))

    with patch.object(routes, "sync_skill_binding", new=AsyncMock()), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        await routes.delete_skill(str(SKILL_ID), db=db, authorization="Bearer x")

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill.delete"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill"
    assert kwargs["target_id"] == str(SKILL_ID)
    assert kwargs["skill_name"] == "Password Reset"
    assert kwargs["skills_audit"] is True


# ── skill_tool.add / skill_tool.remove ────────────────────────────────────────


async def test_add_skill_tool_emits_audit_event():
    db = _mock_db()
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=None))

    with (
        patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR),
        patch.object(
            routes,
            "_lock_editable_skill",
            new=AsyncMock(return_value=SimpleNamespace(status="draft")),
        ),
        patch.object(routes, "audit") as audit_mock,
    ):
        await routes.add_skill_tool(
            str(SKILL_ID),
            AddSkillToolRequest(tool_id=str(TOOL_ID)),
            db=db,
            authorization="Bearer x",
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill_tool.add"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill"
    assert kwargs["target_id"] == str(SKILL_ID)
    assert kwargs["tool_id"] == str(TOOL_ID)
    assert kwargs["skills_audit"] is True


async def test_remove_skill_tool_emits_audit_event():
    db = _mock_db()
    row = SimpleNamespace(deleted_at=None)
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=row))

    with (
        patch.object(
            routes,
            "_lock_editable_skill",
            new=AsyncMock(return_value=SimpleNamespace(status="draft")),
        ),
        patch.object(routes, "audit") as audit_mock,
    ):
        await routes.remove_skill_tool(
            str(SKILL_ID),
            str(TOOL_ID),
            db=db,
            principal=_principal(),
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "skill_tool.remove"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "skill"
    assert kwargs["target_id"] == str(SKILL_ID)
    assert kwargs["tool_id"] == str(TOOL_ID)
    assert kwargs["skills_audit"] is True


# ── owner changes made through the skill flows ───────────────────────────────


async def test_update_skill_audits_owner_changes_after_the_commit():
    """The audit events must follow db.commit(): reconcile runs inside the transaction, so
    auditing inside it could record a change that then rolls back."""
    db = _mock_db()
    order = []
    db.commit.side_effect = lambda: order.append("commit")
    skill = SimpleNamespace(
        skill_id=SKILL_ID, skill_name="Password Reset", skill_description="d", status="draft",
        min_confidence=0.7, collection_id=None, collection_source=None, guardrail_config=None,
        escalation_rule=None, system_prompt_name=None, updated_at=None, last_updated_by=None,
    )

    with patch.object(routes, "_locking_rows_for_utterance_mutations", new=AsyncMock(return_value=(skill, []))), \
         patch.object(routes, "get_skill_by_id", new=AsyncMock(return_value="saved")), \
         patch.object(routes, "_authorize_owner_change", new=AsyncMock(return_value=_principal())), \
         patch.object(
             routes,
             "_reconcile_skill_owners",
             new=AsyncMock(return_value=routes.OwnerChanges(granted=["new@okta.com"], revoked=["old@okta.com"])),
         ), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit", side_effect=lambda *a, **k: order.append(a[0])) as audit_mock:
        await routes.update_skill(
            str(SKILL_ID),
            UpdateSkillRequest(owners=["new@okta.com"]),
            db=db,
            authorization="Bearer x",
            principal=_principal(),
        )

    actions = [c.args[0] for c in audit_mock.call_args_list]
    # Owner events follow the commit that persisted them and precede the field-level event,
    # which waits on the binding sync.
    assert actions == ["entity_owner.grant", "entity_owner.revoke", "skill.update"]
    assert order.index("commit") < order.index("entity_owner.grant")
    grant = audit_mock.call_args_list[0]
    assert grant.kwargs["grantee_email"] == "new@okta.com"
    assert grant.kwargs["rbac_audit"] is True


async def test_update_skill_audits_committed_owner_changes_even_if_the_binding_sync_fails():
    """The owner grants/revokes are committed before sync_skill_binding runs. When that external
    sync fails, the compensating commit restores only the collection fields and re-raises, so
    the owner changes stay committed. They must already have been audited by then."""
    db = _mock_db()
    skill = SimpleNamespace(
        skill_id=SKILL_ID, skill_name="Password Reset", skill_description="d", status="draft",
        min_confidence=0.7, collection_id=None, collection_source=None, guardrail_config=None,
        escalation_rule=None, system_prompt_name=None, updated_at=None, last_updated_by=None,
    )

    with patch.object(routes, "_locking_rows_for_utterance_mutations", new=AsyncMock(return_value=(skill, []))), \
         patch.object(routes, "get_skill_by_id", new=AsyncMock(return_value="saved")), \
         patch.object(routes, "_authorize_owner_change", new=AsyncMock(return_value=_principal())), \
         patch.object(
             routes,
             "_reconcile_skill_owners",
             new=AsyncMock(return_value=routes.OwnerChanges(granted=["new@okta.com"], revoked=[])),
         ), \
         patch.object(routes, "sync_skill_binding", new=AsyncMock(side_effect=RuntimeError("rag down"))), \
         patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR), \
         patch.object(routes, "audit") as audit_mock:
        with pytest.raises(HTTPException) as exc:
            await routes.update_skill(
                str(SKILL_ID),
                UpdateSkillRequest(owners=["new@okta.com"], collection_id=str(uuid.uuid4())),
                db=db,
                authorization="Bearer x",
                principal=_principal(),
            )

    assert exc.value.status_code == 500
    actions = [c.args[0] for c in audit_mock.call_args_list]
    assert actions == ["entity_owner.grant"], "committed owner change was not audited"
    # The field-level event is correctly absent: that edit's binding change was rolled back.
    assert "skill.update" not in actions


async def test_add_skill_tool_already_connected_records_no_audit_row():
    db = _mock_db()
    row = SimpleNamespace(deleted_at=None, injected_params={}, last_updated_by=ACTOR)
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=row))

    with (
        patch.object(routes, "extract_user_email_from_jwt", return_value=ACTOR),
        patch.object(
            routes,
            "_lock_editable_skill",
            new=AsyncMock(return_value=SimpleNamespace(status="draft")),
        ),
        patch.object(routes, "audit"),
        patch.object(routes, "record_skill_change") as record_mock,
    ):
        await routes.add_skill_tool(
            str(SKILL_ID),
            AddSkillToolRequest(tool_id=str(TOOL_ID)),
            db=db,
            authorization="Bearer x",
        )

    record_mock.assert_not_called()


async def test_remove_skill_tool_already_removed_records_no_audit_row():
    db = _mock_db()
    row = SimpleNamespace(deleted_at=CREATED_AT)
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=row))

    with (
        patch.object(
            routes,
            "_lock_editable_skill",
            new=AsyncMock(return_value=SimpleNamespace(status="draft")),
        ),
        patch.object(routes, "audit"),
        patch.object(routes, "record_skill_change") as record_mock,
    ):
        await routes.remove_skill_tool(
            str(SKILL_ID),
            str(TOOL_ID),
            db=db,
            principal=_principal(),
        )

    record_mock.assert_not_called()
    assert row.deleted_at == CREATED_AT
