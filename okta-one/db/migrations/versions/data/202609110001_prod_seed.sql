-- ── skill_utterance: People Ops Escalation (9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c) ─────

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a1ab473e-b201-4815-8a3e-41bd11708c40'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'I noticed a job posting for my role with a higher salary range than what I''m paid, who should I talk to?','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a1ab473e-b201-4815-8a3e-41bd11708c40'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5e9549a4-c0ec-4c06-8f3e-d8d6a3c93c6e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'the pay range listed in a recent job posting for my position is higher than my current salary','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5e9549a4-c0ec-4c06-8f3e-d8d6a3c93c6e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ac117781-5894-4885-9692-4e11c46e6969'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'market salary range for my role appears higher based on a job posting I saw','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ac117781-5894-4885-9692-4e11c46e6969'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '530e659d-47f1-4053-b7b6-425b5e947732'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'questions about my compensation because a recent job posting shows a higher range for my role','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '530e659d-47f1-4053-b7b6-425b5e947732'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77de78cf-8993-4afc-b528-672374989dc1'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'recent job posting shows my role''s salary band is higher than what I currently earn','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77de78cf-8993-4afc-b528-672374989dc1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dea38adc-d5be-4df9-838d-5869d3303cd8'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'my compensation seems below the range advertised in a job posting for my position','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dea38adc-d5be-4df9-838d-5869d3303cd8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9983175-f4f6-4213-85c3-443fd8445574'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'who do I speak with about a pay range discrepancy compared to a job posting','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9983175-f4f6-4213-85c3-443fd8445574'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7d9f0b76-46ce-4aa0-b59b-51198de53a09'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'salary range disparity between my pay and an external job posting for my role','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7d9f0b76-46ce-4aa0-b59b-51198de53a09'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd115c5fc-8590-46e1-9e89-31fbadf4e2c3'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'concerned my compensation doesn''t match the market range posted for my job','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd115c5fc-8590-46e1-9e89-31fbadf4e2c3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be8c995e-a608-4023-9c51-af297ffd60ba'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'how do I escalate a concern that my pay is below the range shown in a job posting','utterance'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be8c995e-a608-4023-9c51-af297ffd60ba'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '098bd774-eeee-4f3f-926e-351ec96e280c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'market pay range discrepancy','topic'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '098bd774-eeee-4f3f-926e-351ec96e280c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e9fc7f1d-2386-4468-bc81-92d985c4288e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'salary range vs job posting concern','topic'::public."utterance_type_enum",'2026-09-11 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-09-11 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e9fc7f1d-2386-4468-bc81-92d985c4288e'::uuid);
