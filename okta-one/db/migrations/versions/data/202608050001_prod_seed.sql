-- ── skill_utterance ──────────────────────────────
INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2290691c-06ef-4382-8ef9-65b65edb49f9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Door 2 policy?','utterance'::public."utterance_type_enum",'2026-08-05 08:19:23.755845-07','alembic_migration_script','alembic_migration_script','2026-08-05 12:11:24.111723-07';

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '34cd19fa-e24d-45c5-9c00-5140c6b135cf'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Door 2 Policy','topic'::public."utterance_type_enum",'2026-08-05 08:19:23.755845-07','alembic_migration_script','alembic_migration_script','2026-08-05 12:11:24.111723-07';