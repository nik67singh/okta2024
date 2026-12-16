-- ── skill_utterance: Kota (270a41cc-9d83-4836-b3aa-643ce9a03d36) ─────

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e77a0679-3674-4d30-b99e-64d3af497777'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My Infoblox says I''m unprotected','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e77a0679-3674-4d30-b99e-64d3af497777'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '65f11171-a144-4a86-9306-39ff24e7d0a3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is my device protected by endpoint security?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '65f11171-a144-4a86-9306-39ff24e7d0a3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '15c386ce-bc1f-41d4-b6e2-c9b2511475f9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'endpoint protection status','topic'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '15c386ce-bc1f-41d4-b6e2-c9b2511475f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c867974f-7a65-40c3-b84c-7bdae037b82b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who owns the Breached Password Protection feature?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c867974f-7a65-40c3-b84c-7bdae037b82b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9097179c-9cb8-43cc-bd66-c815b924dbd7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who is the business owner of a specific security feature?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9097179c-9cb8-43cc-bd66-c815b924dbd7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8e662716-91e3-4ccd-acdb-9c8e4e251fc7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'security feature ownership','topic'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8e662716-91e3-4ccd-acdb-9c8e4e251fc7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a07d0254-b150-42b8-80bb-54195cb2b638'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What kind of needs can you help me with?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a07d0254-b150-42b8-80bb-54195cb2b638'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93e17358-86f6-44b2-bfbb-5e5964dc08d4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What can you help me with?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93e17358-86f6-44b2-bfbb-5e5964dc08d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9359a0c7-1e41-4d9c-9827-d77416d8a5a1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'bot capabilities and scope','topic'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9359a0c7-1e41-4d9c-9827-d77416d8a5a1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cb750c3b-3427-46ae-bb06-f65c86cea439'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is the emergency phone number for IT support?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cb750c3b-3427-46ae-bb06-f65c86cea439'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '54969a6c-d3f2-4cda-908c-f4adb0749e7a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who do I call for an urgent IT emergency?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '54969a6c-d3f2-4cda-908c-f4adb0749e7a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9baada6e-e456-49a5-94d3-1d48140389ad'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'emergency IT contact','topic'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9baada6e-e456-49a5-94d3-1d48140389ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '85d2436f-b6ea-42d0-9a3f-73674bb3f3cb'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I just received my corporate iPhone. It says it has been lost and is locked by Okta, and that I should return it.','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '85d2436f-b6ea-42d0-9a3f-73674bb3f3cb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3c742bef-a96a-4c6f-9245-ed51116146b6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My device is showing as lost and locked — how do I get it reactivated?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3c742bef-a96a-4c6f-9245-ed51116146b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9f492ef5-2807-4f4a-81a6-c4f9d90995e6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'device lost/locked recovery','topic'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9f492ef5-2807-4f4a-81a6-c4f9d90995e6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db2a3bbc-62db-4c96-a703-15beccf7db72'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am unable to open the Ask Gemini sidebar in Chrome. It fails to load.','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db2a3bbc-62db-4c96-a703-15beccf7db72'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0217dcda-cf3a-4220-a736-61b0bca944b0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Ask Gemini sidebar not loading in Chrome','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0217dcda-cf3a-4220-a736-61b0bca944b0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ad2d26c9-7671-4292-9146-84925f48cdd8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Gemini Chrome sidebar troubleshooting','topic'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ad2d26c9-7671-4292-9146-84925f48cdd8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '49f18d7d-ea8c-4fb4-bd6f-3bd33787030a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'After about 10 minutes, I lose access to Google Workspace, especially Slides and Docs, and have to restart Chrome or reboot to fix it temporarily.','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '49f18d7d-ea8c-4fb4-bd6f-3bd33787030a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9e1fede-aa12-468b-869a-3f9397e6f8a6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Why does my Google Workspace access keep dropping in Chrome?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9e1fede-aa12-468b-869a-3f9397e6f8a6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2b1aadc7-f4fc-4d67-a6f8-19020a7d71b7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Google Workspace session timeout issues','topic'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2b1aadc7-f4fc-4d67-a6f8-19020a7d71b7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b6e46655-0856-487d-85aa-d13fb9ffe488'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I keep getting sign-in attempt notifications for Okta AI Gallery Prod and Google Workspace due to failed GlobalProtect VPN zone enforcement. The alerts do not show location, device, or IP.','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b6e46655-0856-487d-85aa-d13fb9ffe488'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0f574178-253a-4132-bd20-e35209f851e5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Why am I getting unexpected sign-in alerts with no location or device info?','utterance'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0f574178-253a-4132-bd20-e35209f851e5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '692482e6-3a38-49c8-bd4e-ab16698f9ac1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'VPN zone enforcement sign-in alerts','topic'::public."utterance_type_enum",'2026-08-07 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-07 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '692482e6-3a38-49c8-bd4e-ab16698f9ac1'::uuid);
