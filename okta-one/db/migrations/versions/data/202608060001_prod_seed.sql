-- ── skill_utterance: People Ops Knowledge (8cbbb9f9-cabe-46b6-847f-f72e8be65cc3) ─────

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1cb25b23-fb42-44c6-b3cb-6bc38b56638f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Chicago office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1cb25b23-fb42-44c6-b3cb-6bc38b56638f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5ab340d7-e138-4130-b85e-4d4cd8e0626f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long must Okta''s surveillance systems store video?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5ab340d7-e138-4130-b85e-4d4cd8e0626f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e33b089-30a5-48c9-bb25-0c5d86683c1f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What documentation is required to add dependents to my insurance?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e33b089-30a5-48c9-bb25-0c5d86683c1f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '53a70ff6-05b6-4553-b959-b3c837e52a50'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is remuneration paid to Poland employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '53a70ff6-05b6-4553-b959-b3c837e52a50'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'def229cb-13ae-4404-bfe9-6e3301cc1c73'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Washington State''s Paid Family and Medical Leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'def229cb-13ae-4404-bfe9-6e3301cc1c73'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '50ea75ef-359c-4f7b-8387-1ebd94ba176b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the 401(k) auto-enrollment terms for U.S. interns?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '50ea75ef-359c-4f7b-8387-1ebd94ba176b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1a4397c5-6127-45c1-b91e-3ee5dc9460eb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Elevate Leadership Experience?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1a4397c5-6127-45c1-b91e-3ee5dc9460eb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ec9abf1f-c7d3-457c-b4dc-c677b86de4e2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are transitory messages such as instant messages retained as Records?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ec9abf1f-c7d3-457c-b4dc-c677b86de4e2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e19a466e-f206-4476-b478-038e3b0545b9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can employees record executive team meetings?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e19a466e-f206-4476-b478-038e3b0545b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '45e085cf-f39a-463b-a5ed-b98ebdbe592f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does the consent requirement apply to All Hands or Town Hall meetings?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '45e085cf-f39a-463b-a5ed-b98ebdbe592f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff0cf063-28b4-4cd1-b7ba-aae79874400c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How far in advance must absences greater than 2 weeks be requested for Flexible PTO?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff0cf063-28b4-4cd1-b7ba-aae79874400c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6f2b03f1-c889-40d0-98a3-422dbe31fb3e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I prohibited from engaging in unsolicited or unwelcome sexual overtures at work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6f2b03f1-c889-40d0-98a3-422dbe31fb3e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '32414e21-a1d1-4f25-9fac-3a63e31ce60f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channel should I join for the New York office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '32414e21-a1d1-4f25-9fac-3a63e31ce60f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab45c00f-2f65-4b19-93c8-a009e421014c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I launch a new ERG at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab45c00f-2f65-4b19-93c8-a009e421014c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9aed643a-15e5-40c8-91d9-99c746c858dc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if I forget to submit my expenses by the cutoff date?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9aed643a-15e5-40c8-91d9-99c746c858dc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '30764515-485e-47f1-8178-a40fb5b6ccc1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I view my past and current reimbursements in the portal?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '30764515-485e-47f1-8178-a40fb5b6ccc1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '604cece4-c5c5-4958-ab98-4a99cced8532'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does Okta''s trade compliance program prohibit?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '604cece4-c5c5-4958-ab98-4a99cced8532'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '29dca7de-7801-4a08-aff4-d55d97e09350'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I activate my Okta account as a new hire?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '29dca7de-7801-4a08-aff4-d55d97e09350'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5dc8a496-3e4c-4323-bac6-ec4de44c170b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do unused vacation days work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5dc8a496-3e4c-4323-bac6-ec4de44c170b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6876be15-95b6-4ae3-a419-aebee4a36c0e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s at-will employment policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6876be15-95b6-4ae3-a419-aebee4a36c0e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '572f8591-8c54-46d0-a61a-82e75324113e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What healthcare coverage does Okta provide for me in France?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '572f8591-8c54-46d0-a61a-82e75324113e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc63324e-8a98-4371-b5ba-bbbeb109b0d4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does private medical coverage work work for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc63324e-8a98-4371-b5ba-bbbeb109b0d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '46d84b50-ff64-46d9-9332-cc2c4e9b3a6b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can Okta employees use Box for file storage and sharing?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '46d84b50-ff64-46d9-9332-cc2c4e9b3a6b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e4e6e6e0-d563-46a7-bffe-3cafbd685626'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'My leader selected our designated team in-office days, but I’d like to come in another day of the week instead. What flexibility is there regarding scheduling?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e4e6e6e0-d563-46a7-bffe-3cafbd685626'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '25f63f17-212f-42f4-b98b-2bab4721b16c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I handle time off as a CGS managed services contractor in Romania?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '25f63f17-212f-42f4-b98b-2bab4721b16c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7b8a47e1-78e0-4443-9284-ecb10c1a6c2c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can Okta inspect employees'' personal belongings brought onto company property?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7b8a47e1-78e0-4443-9284-ecb10c1a6c2c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da79ce8c-6228-4c03-a75a-0b9fbaf46b85'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are employees who receive a car allowance also eligible for mileage reimbursement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da79ce8c-6228-4c03-a75a-0b9fbaf46b85'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f9e737d-d831-43fb-a042-5241d3e2aa19'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How are warrior weekend shifts structured?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f9e737d-d831-43fb-a042-5241d3e2aa19'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11870ac8-5928-4fd7-baff-5454656d23cb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Connect to Lead program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11870ac8-5928-4fd7-baff-5454656d23cb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '55d210ed-5f1b-4297-b9fd-af22e236e67a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When is in-person onboarding?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '55d210ed-5f1b-4297-b9fd-af22e236e67a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '58a44bfb-15f7-4e9e-803b-facaa8568110'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Washington D.C. office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '58a44bfb-15f7-4e9e-803b-facaa8568110'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '42a569d2-541b-4a0f-ac86-068726286ed8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s San Francisco headquarters?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '42a569d2-541b-4a0f-ac86-068726286ed8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '72f59f30-e7ea-413b-b7c7-fee82e7396ee'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channels should I join for the San Francisco office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '72f59f30-e7ea-413b-b7c7-fee82e7396ee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3a3e3b61-8f14-4e0f-8eb0-bb6946096fc4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I register a guest at an Okta office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3a3e3b61-8f14-4e0f-8eb0-bb6946096fc4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e29eb6c3-6893-4e3e-9b98-e917bc37a063'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I book a hotel outside Navan to save money?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e29eb6c3-6893-4e3e-9b98-e917bc37a063'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bf6ebb6c-1698-4b33-aae0-a77222cd5804'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I correct a time-off request I already submitted in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bf6ebb6c-1698-4b33-aae0-a77222cd5804'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1bc557e7-5dfe-4561-9eed-7607f8046e4b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I start working overtime without receiving prior written or email approval from my manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1bc557e7-5dfe-4561-9eed-7607f8046e4b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b54bafd9-6d3a-4cfd-a7e3-337d8caeab60'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is sexual harassment defined when committed by someone with moral ascendancy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b54bafd9-6d3a-4cfd-a7e3-337d8caeab60'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '316c1887-0c01-4784-a440-cd98aa76706e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who are eligible dependents for US benefits at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '316c1887-0c01-4784-a440-cd98aa76706e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6600fa59-70da-4c66-a945-44b167e020bb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the maximum annual leave carry-forward limit in India?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6600fa59-70da-4c66-a945-44b167e020bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77b4fdcf-e144-410c-b5e8-66246cfb8f14'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are pre-existing conditions covered under the Spain health plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77b4fdcf-e144-410c-b5e8-66246cfb8f14'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1c98465c-1866-49b6-849b-99c4a7fe4431'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who are the key contacts for the Chicago office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1c98465c-1866-49b6-849b-99c4a7fe4431'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a86a0536-e6b8-4156-9232-b0a1dc8f9125'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the types of FSAs, and what are they used for?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a86a0536-e6b8-4156-9232-b0a1dc8f9125'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '78676822-1b89-487e-b742-68121524fdf2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I do not meet the eligibility requirements for the Galleri Test, can I still order the test and pay out of pocket?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '78676822-1b89-487e-b742-68121524fdf2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e306ebce-356e-4548-810c-7b0aa0a70cd4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does the Canada RRSP matching program work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e306ebce-356e-4548-810c-7b0aa0a70cd4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93a76e50-4b72-4584-86c8-9bed0c3ab191'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I manage my RRSP investments?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93a76e50-4b72-4584-86c8-9bed0c3ab191'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '661ceca7-4155-4ff5-b25f-cb159d1a4fa0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What types of roles does Okta currently engage through KMC in the Philippines?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '661ceca7-4155-4ff5-b25f-cb159d1a4fa0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ac01476-2114-47a1-b7af-e76cc03de193'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta hire for Door 2 Culture?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ac01476-2114-47a1-b7af-e76cc03de193'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a0c34fe1-e3a7-4b30-86ae-5bd096bcedd9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What private health insurance does Okta provide for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a0c34fe1-e3a7-4b30-86ae-5bd096bcedd9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8dcfff9-080c-4a05-a8c7-d641f45fe323'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who owns intellectual property created by employees at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8dcfff9-080c-4a05-a8c7-d641f45fe323'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'aacb4536-3222-4f38-beb8-d5ef4c57058d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does my direct report still need to complete the Mid-Year Check-In if they''re on leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'aacb4536-3222-4f38-beb8-d5ef4c57058d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '79135320-a449-4fb8-bfbf-ef6617dd9fd6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I access my compensation details as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '79135320-a449-4fb8-bfbf-ef6617dd9fd6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c1663cc6-730e-4c6e-8b50-2d79fc77f138'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channel should I join for the Melbourne office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c1663cc6-730e-4c6e-8b50-2d79fc77f138'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d1d3317-2794-4c37-b65a-427d0f3dd6c7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are Employee Resource Groups (ERGs) at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d1d3317-2794-4c37-b65a-427d0f3dd6c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2fdb5843-c45b-436e-bb1a-814f9651ba35'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I explore internal job opportunities at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2fdb5843-c45b-436e-bb1a-814f9651ba35'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6bfcad23-de38-48c1-87ec-d7b7282326c8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is retaliation permitted against anyone who reports violations of the Partner Code?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6bfcad23-de38-48c1-87ec-d7b7282326c8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7b3f69d5-0112-4ce4-bd22-3400fb00e3a7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is the car allowance paid?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7b3f69d5-0112-4ce4-bd22-3400fb00e3a7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b8261c2e-ac58-4aac-8181-c17f2f4611f0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What work-from-home equipment reimbursement are interns eligible for?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b8261c2e-ac58-4aac-8181-c17f2f4611f0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81d57575-2b84-48e7-9f2b-c2c5bd7be561'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can contingent workers and interns get office badge access?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81d57575-2b84-48e7-9f2b-c2c5bd7be561'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '08bd6910-e838-49af-a689-882b6b9a8afb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I am an India-based employee working night shifts, do I still need to come into the office? If so, what safety and transportation measures are in place?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '08bd6910-e838-49af-a689-882b6b9a8afb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2362d9fd-7d9c-4964-86b5-c3cc76d8027c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta cover pension premiums if I cannot work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2362d9fd-7d9c-4964-86b5-c3cc76d8027c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3ae5396-042e-4996-b6b7-dd87df3eb81c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does the Belgium pension scheme work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3ae5396-042e-4996-b6b7-dd87df3eb81c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '68c0a2a7-439f-491c-8606-2bad9485d08b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there a separate documentation verification process for me as an Okta Federal employee?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '68c0a2a7-439f-491c-8606-2bad9485d08b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6a8a3baa-b72b-4c05-be03-2214a3790778'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the OktaWell program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6a8a3baa-b72b-4c05-be03-2214a3790778'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3b635476-cc14-4634-96f5-762d4e6b2f5e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should employee reference requests be submitted?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3b635476-cc14-4634-96f5-762d4e6b2f5e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '755bedde-b114-4751-989f-b03ccc3a8711'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s Ergo at Okta Program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '755bedde-b114-4751-989f-b03ccc3a8711'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bc97e36f-7c03-47ce-b831-bab8d9d78e8b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need to upload a photo for my Okta badge?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bc97e36f-7c03-47ce-b831-bab8d9d78e8b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7266c8d9-547f-492e-9edf-630ebe3a236f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is the Carrot reimbursement an annual amount?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7266c8d9-547f-492e-9edf-630ebe3a236f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '55454faf-d4e1-4d6e-8b03-c484813388c4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What options do I have upon retirement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '55454faf-d4e1-4d6e-8b03-c484813388c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ec9bdb3-bbe8-4d3c-ba63-1ff0eb64bbc2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What constitutes job abandonment at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ec9bdb3-bbe8-4d3c-ba63-1ff0eb64bbc2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b04a18f5-188a-4f6e-b82f-07213a3cbed2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who needs to be in the office and how often?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b04a18f5-188a-4f6e-b82f-07213a3cbed2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e235050a-2faf-4805-bf37-6527df977323'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What role does a manager play in Door 2 Culture?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e235050a-2faf-4805-bf37-6527df977323'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '72fc8349-edbd-4b7d-92ac-878096e480fd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I host an onsite meeting or event at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '72fc8349-edbd-4b7d-92ac-878096e480fd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '638efd87-31fa-4b10-92a0-3735056b933f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the zero-tolerance prohibited uses of AI at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '638efd87-31fa-4b10-92a0-3735056b933f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e9a90fc-85b3-424a-b835-4e708b3d8e67'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can complaints to the Audit Committee be submitted anonymously?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e9a90fc-85b3-424a-b835-4e708b3d8e67'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3daadf86-492a-4424-a967-64b1ed07bb66'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I find an in-network vision provider?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3daadf86-492a-4424-a967-64b1ed07bb66'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'aaea5bd3-8c17-4093-a3e2-4de78ac53e7a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can a partner''s children be covered under a US flexible spending account?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'aaea5bd3-8c17-4093-a3e2-4de78ac53e7a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3b602ede-ed95-4b74-99db-231c20624918'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the purpose of the Global Shift Differential Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3b602ede-ed95-4b74-99db-231c20624918'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d567539-9592-4693-899b-832c1adf3b94'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are U.S. exempt employees eligible for shift differential premiums on PTO and holidays?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d567539-9592-4693-899b-832c1adf3b94'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f411484e-071c-4921-a96f-6a77fb13a2b7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many days of annual leave do India employees get?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f411484e-071c-4921-a96f-6a77fb13a2b7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '832ff7ef-b93d-4ec8-a44e-2cfba285f83b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much leave does FMLA/CFRA provide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '832ff7ef-b93d-4ec8-a44e-2cfba285f83b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0922f492-c1b5-4983-ae18-41487fa252aa'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can global parental leave be taken intermittently?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0922f492-c1b5-4983-ae18-41487fa252aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7df1a172-5bfb-4afd-a8a9-88017f512b6c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Munich office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7df1a172-5bfb-4afd-a8a9-88017f512b6c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1473a3ff-a02b-4c92-866f-475f9bd3c4e8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I use Oktappreciate effectively as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1473a3ff-a02b-4c92-866f-475f9bd3c4e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cea3d562-f8df-4441-8262-00c544b801fc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many flexible working requests can a UK employee make per year?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cea3d562-f8df-4441-8262-00c544b801fc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b7f253a3-7089-4704-883b-f3b505caccb7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which office locations currently require employees to work in-office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b7f253a3-7089-4704-883b-f3b505caccb7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ad9b2e6-6625-437f-acb0-0b6fda7eac1a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How soon will I be reimbursed after submitting a claim in OktaWell?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ad9b2e6-6625-437f-acb0-0b6fda7eac1a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6373b0b3-ab91-4a30-8ef4-37f8c0e85112'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to my car allowance if my job no longer requires travel?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6373b0b3-ab91-4a30-8ef4-37f8c0e85112'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9210fca-f7f9-4a41-b5a8-f85ed6a56b92'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What life insurance coverage do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9210fca-f7f9-4a41-b5a8-f85ed6a56b92'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '780131dd-0711-44c7-a49d-aa2d2ccf66b9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do confidentiality obligations continue after an employee leaves Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '780131dd-0711-44c7-a49d-aa2d2ccf66b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da08ba16-793b-43e4-937d-ebd4baaff0ac'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are "kickbacks" permitted at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da08ba16-793b-43e4-937d-ebd4baaff0ac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '09633d5a-06fe-45ee-856d-679ce0216424'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are short sales of Company securities permitted at any time?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '09633d5a-06fe-45ee-856d-679ce0216424'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '960a5780-6aaa-4404-b500-58fc8ff9da71'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What dental coverage do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '960a5780-6aaa-4404-b500-58fc8ff9da71'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9f3e78ec-d21f-4206-97c9-a984afbfebb6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Whose responsibility is it to request a disability accommodation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9f3e78ec-d21f-4206-97c9-a984afbfebb6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '438b86f1-7f4e-4e17-a359-819fe6c889e7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When are NSW employees eligible for long-service leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '438b86f1-7f4e-4e17-a359-819fe6c889e7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a2289f6b-7bd5-4e85-9996-817f78e576e5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who does the Okta Harassment Discrimination Bullying and Retaliation Policy apply to?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a2289f6b-7bd5-4e85-9996-817f78e576e5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8bada225-cb4b-4048-87e4-374970443819'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are partners'' data protection obligations when processing personal data for Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8bada225-cb4b-4048-87e4-374970443819'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7c1c9503-156a-4c97-abca-1d1137c906a2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What major medical insurance does Okta provide in Mexico?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7c1c9503-156a-4c97-abca-1d1137c906a2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5db9bc99-fece-4a60-adde-161c27b586ea'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What documentation must an employee submit to be eligible for the car allowance?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5db9bc99-fece-4a60-adde-161c27b586ea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '870eae19-476f-4af8-9cbd-38c56bac69ed'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can an approved AI Tool be used for any purpose once approved?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '870eae19-476f-4af8-9cbd-38c56bac69ed'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a64afcd4-ce10-434b-ac3e-e64e7e4b0176'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I purchase additional healthcare coverage?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a64afcd4-ce10-434b-ac3e-e64e7e4b0176'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74a3a388-b791-4520-aa6b-caaf98ef06b3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What system must Poland employees use to confirm arrival and presence at work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74a3a388-b791-4520-aa6b-caaf98ef06b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a67b56c3-de9f-453d-9ef2-eb2ecef3755d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What counts as a qualifying in-office day?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a67b56c3-de9f-453d-9ef2-eb2ecef3755d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '16436416-2985-4726-bfd7-78d5d54eb8d1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Contingent Worker Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '16436416-2985-4726-bfd7-78d5d54eb8d1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e1d3c6b9-6397-4f27-b815-e90265d3d276'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What financial wellness resource is available to me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e1d3c6b9-6397-4f27-b815-e90265d3d276'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd943a237-6342-40c3-9607-6b3df4e9d6e0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can my spouse/partner access RethinkCare?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd943a237-6342-40c3-9607-6b3df4e9d6e0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1691edd2-476c-4301-885a-135f5925ae0e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does our FSA plan have a grace period or carry-over?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1691edd2-476c-4301-885a-135f5925ae0e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bc739a66-1f0b-4926-bd14-c25bf9ddf3bb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are meals provided for in-person onboarding?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bc739a66-1f0b-4926-bd14-c25bf9ddf3bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '29f57e42-aea5-4245-97af-422cd6d977bf'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Paris office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '29f57e42-aea5-4245-97af-422cd6d977bf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c4996200-8396-47be-b989-3ba3fa14b618'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is considered a "Government Official" for purposes of the Anti-Corruption Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c4996200-8396-47be-b989-3ba3fa14b618'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0d7be62-60dd-4989-8cb9-9536f3c0af0a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I know if I need to complete EOI (evidence of insurability?)','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0d7be62-60dd-4989-8cb9-9536f3c0af0a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dd2961bc-5d6a-4c96-a9a5-02d05a3b4cc6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is a "reproductive loss event" under the US Bereavement Leave Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dd2961bc-5d6a-4c96-a9a5-02d05a3b4cc6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c2d2e90d-6c23-4082-aa65-53ecef2b5a7b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get to the SF office by car?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c2d2e90d-6c23-4082-aa65-53ecef2b5a7b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0dd85a8d-02f9-4453-aafb-83fc18a9e630'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What anti-competitive activities must Okta partners avoid?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0dd85a8d-02f9-4453-aafb-83fc18a9e630'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9ffca1d6-e7c3-4297-8d76-a5729d972405'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta''s AI Skills Framework factor into hiring?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9ffca1d6-e7c3-4297-8d76-a5729d972405'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fbffe9e1-065a-473f-862a-963c5d22424a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta support healthcare costs for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fbffe9e1-065a-473f-862a-963c5d22424a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dde07e0a-f136-42ed-8acb-c4defd3bc99f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can a probationary employee be terminated before 6 months if they fail to meet regularization standards?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dde07e0a-f136-42ed-8acb-c4defd3bc99f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ca24c24b-a393-4f74-9114-ba570a3dd2e2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who are the key contacts for the London office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ca24c24b-a393-4f74-9114-ba570a3dd2e2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '76950a6c-92bf-44ac-a9d5-1589a9a3f723'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What break are screen monitor users entitled to in Poland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '76950a6c-92bf-44ac-a9d5-1589a9a3f723'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1679e5f9-e93c-49f2-ba11-79d9d2ef96ea'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When is the SF barista service available?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1679e5f9-e93c-49f2-ba11-79d9d2ef96ea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7bab2e0a-c79d-4d65-a6e3-6624349c1b6a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does the Global Warrior Policy cover?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7bab2e0a-c79d-4d65-a6e3-6624349c1b6a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f8fc2788-58cd-44ab-8d76-9424ba89e05a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which job families are currently eligible for the Global Warrior Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f8fc2788-58cd-44ab-8d76-9424ba89e05a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '64c4724e-91a3-4152-92f2-7ca144ddcce2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'By when must India employees schedule their cab for the upcoming week?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '64c4724e-91a3-4152-92f2-7ca144ddcce2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '273d75db-dba6-4a24-82b9-6fbbbe740541'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the London office guide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '273d75db-dba6-4a24-82b9-6fbbbe740541'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0a19ba6-e6fe-4080-b2d9-f5c0e6cff26c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I submit an expense that exceeds my quarterly limit for OktaWell reimbursement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0a19ba6-e6fe-4080-b2d9-f5c0e6cff26c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd298c155-773e-485f-9b63-d8f037c3ec6c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who should employees contact with questions about export controls and economic sanctions?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd298c155-773e-485f-9b63-d8f037c3ec6c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a19841e8-a547-4a32-a92d-660dab1501b4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens when an employee works during Wellbeing Week?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a19841e8-a547-4a32-a92d-660dab1501b4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fe03d3a9-d14e-46d5-a4a9-ef5a94c26996'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the flu vaccine benefit for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fe03d3a9-d14e-46d5-a4a9-ef5a94c26996'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8f13974e-0bd7-4c8a-ab7d-b4c7c43a0a5d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I request additional feedback from colleagues in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8f13974e-0bd7-4c8a-ab7d-b4c7c43a0a5d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f16f8b8f-b2af-4758-afd7-712e3f2f9d0a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'If I max out my 401k contribution early, am I still eligible to receive Okta’s match?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f16f8b8f-b2af-4758-afd7-712e3f2f9d0a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '05337266-e0f7-4e4e-bb1b-7cd29b387333'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much do I pay for dependent coverage under Lux Med?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '05337266-e0f7-4e4e-bb1b-7cd29b387333'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '276f5a06-63c7-422d-a685-a7caa42e608f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What do I need to do if I want to relocate permanently?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '276f5a06-63c7-422d-a685-a7caa42e608f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cbb53cd1-be65-4335-9f55-7af72b59b9af'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I onboard or offboard a vendor worker?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cbb53cd1-be65-4335-9f55-7af72b59b9af'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '124bae1d-957a-4077-99b1-10928e4b16e0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the pension contribution arrangement for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '124bae1d-957a-4077-99b1-10928e4b16e0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9c1ceb00-01ff-467e-b1dc-d3228229cfc2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I move my mobile contact from Home to Work in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9c1ceb00-01ff-467e-b1dc-d3228229cfc2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fcfc0b9b-f8f4-449d-89ea-e568f5b487dd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I assign delegates to give recognition on my behalf as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fcfc0b9b-f8f4-449d-89ea-e568f5b487dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b24fd83-d271-4ebe-aba6-6c6cf1c9b40c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can Okta employees write support or reference letters for non-Okta-sponsored immigration applications?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b24fd83-d271-4ebe-aba6-6c6cf1c9b40c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'aa7750e6-68e7-48d5-9553-5aed8c1ffe99'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What outside activities are prohibited for Okta personnel?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'aa7750e6-68e7-48d5-9553-5aed8c1ffe99'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0872f667-28c9-4613-bb98-b143d7c86997'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is shift differential pay included in calculations for bonuses or merit increases for exempt employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0872f667-28c9-4613-bb98-b143d7c86997'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '59802f66-5e1c-4328-bbfa-a692cf7c5a5b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I am a new hire. Who should I contact in the event of an emergency?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '59802f66-5e1c-4328-bbfa-a692cf7c5a5b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5f0b38c8-05ee-4805-bdbc-952be83b0d5e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When does my onboarding as a new employee officially end?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5f0b38c8-05ee-4805-bdbc-952be83b0d5e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '68c128da-8c5a-472f-bd44-76c02c7c6248'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What retirement benefits does Okta offer for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '68c128da-8c5a-472f-bd44-76c02c7c6248'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b6f428e4-5013-445d-8e39-3fc841935a23'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is a Conflict of Interest (COI) in referrals and how do I disclose one?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b6f428e4-5013-445d-8e39-3fc841935a23'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eeff13d6-e745-447c-9528-c329ef33f7cd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should media inquiries received via social media be handled?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eeff13d6-e745-447c-9528-c329ef33f7cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '29ccc2bf-d90e-4d25-bf49-2b17298af413'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the purpose of the In-Office Work Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '29ccc2bf-d90e-4d25-bf49-2b17298af413'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c9734c49-7d30-4a5e-a0b8-994d6b67b916'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When must new employees complete the workplace violence compliance training?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c9734c49-7d30-4a5e-a0b8-994d6b67b916'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3f2239a0-903e-44c7-bdb3-808219763295'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the maximum pickup radius for the India Bangalore cab service?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3f2239a0-903e-44c7-bdb3-808219763295'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eb4ac442-46fb-44a7-87da-90fee8452aa9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I book a workspace through Gable?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eb4ac442-46fb-44a7-87da-90fee8452aa9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '12393e09-4cc5-4d85-8773-f45aee6cb328'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What critical illness coverage do I have?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '12393e09-4cc5-4d85-8773-f45aee6cb328'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ac07aaaa-3b4e-4384-8fc3-e7a128e6f004'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which dependents can I enroll in the InLife HMO plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ac07aaaa-3b4e-4384-8fc3-e7a128e6f004'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c1047094-b352-431e-a0f2-5778b5874e12'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who should employees contact with questions about the Open Source Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c1047094-b352-431e-a0f2-5778b5874e12'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7b042466-5e41-4556-8d4f-69d33fc9c289'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do managers or department heads qualify for overtime pay or additional allowance when working beyond normal hours?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7b042466-5e41-4556-8d4f-69d33fc9c289'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ca3324d9-87a5-405f-884e-d6ad885f7f61'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are there any exceptions to the Box Usage Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ca3324d9-87a5-405f-884e-d6ad885f7f61'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ce239411-5a68-4731-8e38-8dcac81e097e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the FSA limits for 2026','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ce239411-5a68-4731-8e38-8dcac81e097e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5d4e4f3b-8049-442b-9c3a-3a8d818a631f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I get vision coverage?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5d4e4f3b-8049-442b-9c3a-3a8d818a631f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '52d888af-439c-4bb8-a2ad-8fd3e614ba43'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is unused OPST paid out upon separation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '52d888af-439c-4bb8-a2ad-8fd3e614ba43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6369f2fb-e7d8-451c-95a4-cd5a1509d3c0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the overtime rate for non-exempt employees outside California?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6369f2fb-e7d8-451c-95a4-cd5a1509d3c0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e6975649-0881-4d43-a5bd-6b7a11b3e1f1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What social media activities does Okta prohibit?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e6975649-0881-4d43-a5bd-6b7a11b3e1f1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd35dfbad-16f5-41bc-8194-d93c70c2b1e7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long does a UK verbal warning remain on an employee''s personnel file?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd35dfbad-16f5-41bc-8194-d93c70c2b1e7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2abee661-ce35-4b26-95ff-632179186ec1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are shifts scheduled or permitted on weekends under this policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2abee661-ce35-4b26-95ff-632179186ec1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5591c3ac-c3d7-4ba2-85cd-88ae313095f9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How far in advance must an employee discuss a temporary domestic move with their manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5591c3ac-c3d7-4ba2-85cd-88ae313095f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '199729d8-2c24-4635-a0b4-f2bdff1ebadd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does US 401(k) auto-enrollment work at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '199729d8-2c24-4635-a0b4-f2bdff1ebadd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd2bf0067-77a7-4f1d-9192-eca47a37437d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is required before contributing to a third-party open source project?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd2bf0067-77a7-4f1d-9192-eca47a37437d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ddaeac5-60bc-48bd-9c02-518694c3d611'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does the UK BUPA dental plan cover?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ddaeac5-60bc-48bd-9c02-518694c3d611'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4ce754a1-30a6-4e62-b06d-680351843c9d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What hours constitute night time work in Poland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4ce754a1-30a6-4e62-b06d-680351843c9d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b9d1c89f-6e9a-476e-b86d-bc818e2dac90'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long does the India Internal Committee have to complete the inquiry into a POSH complaint?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b9d1c89f-6e9a-476e-b86d-bc818e2dac90'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd5131fdf-1a1a-4db3-b9f8-4da67720d7c9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can concerns about improper conduct by Okta employees or partners be reported?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd5131fdf-1a1a-4db3-b9f8-4da67720d7c9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3ee1acc-5f67-49be-97d3-a8c47840c605'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s University Recruiting program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3ee1acc-5f67-49be-97d3-a8c47840c605'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f4ab27f0-b840-4d70-b89c-01307ae49e5f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should a manager bring culture into team meetings?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f4ab27f0-b840-4d70-b89c-01307ae49e5f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd4fa8c06-3c86-4ff8-96bf-2788daaba3a0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What vision benefit is available to me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd4fa8c06-3c86-4ff8-96bf-2788daaba3a0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2b6aa606-e29e-4238-af4a-03772e94eb7b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What mental health support is available to me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2b6aa606-e29e-4238-af4a-03772e94eb7b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bce9c728-a9c0-478d-9024-f4bf7c854eb6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Right to Work verification process?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bce9c728-a9c0-478d-9024-f4bf7c854eb6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '14c45969-aae6-48ed-9ff3-e7a74e445b0b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if an employee works unauthorized overtime?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '14c45969-aae6-48ed-9ff3-e7a74e445b0b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8d6802da-e5c2-46cf-906d-d17e47e02d76'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of a "Threat of violence" under the WVPP?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8d6802da-e5c2-46cf-906d-d17e47e02d76'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '32610fe9-8e3c-4ae2-8d46-1ec5ae271ce0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does bullying require multiple incidents under Ireland''s anti-bullying policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '32610fe9-8e3c-4ae2-8d46-1ec5ae271ce0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dcaafc84-2273-473a-af24-15209d9b698d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I eligible for OktaWell while on a leave of absence?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dcaafc84-2273-473a-af24-15209d9b698d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9fc4b58f-9b16-4e72-9e79-dfdb9d30c5ad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What do I need to return to Okta before my last day?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9fc4b58f-9b16-4e72-9e79-dfdb9d30c5ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a370825-71e7-4b61-8560-9444857f019c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does ''Methods & Targets'' (M&Ts) mean in the context of my goals?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a370825-71e7-4b61-8560-9444857f019c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '78b450b9-64c3-4e5e-9d20-406bb923b2f2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who are the key contacts for the Washington D.C. office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '78b450b9-64c3-4e5e-9d20-406bb923b2f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'baefbd9e-bbb2-460d-98e9-b2367a34ef8b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can I elevate or promote my referral pipeline?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'baefbd9e-bbb2-460d-98e9-b2367a34ef8b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c270a79a-f74b-4d28-91f2-e19495e07dc9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the reimbursement methods for OktaWell?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c270a79a-f74b-4d28-91f2-e19495e07dc9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '04e73ff7-0827-4eee-aec6-4c8cfe0b6e69'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Will I be taxed on OktaWell reimbursements?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '04e73ff7-0827-4eee-aec6-4c8cfe0b6e69'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '978844cf-9706-4091-a6d0-6b56c0ef73e1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I store my bike at the SF office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '978844cf-9706-4091-a6d0-6b56c0ef73e1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'aeff2201-7e15-400f-aedb-7902e86494e3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How often must the WVPP be reviewed for effectiveness?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'aeff2201-7e15-400f-aedb-7902e86494e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9be4174b-e42b-418b-a44c-f965da5ba939'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in the GMC plan as a new hire in India?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9be4174b-e42b-418b-a44c-f965da5ba939'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f411f72d-4d50-4375-a644-e7f14ba40218'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta offer mental health support?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f411f72d-4d50-4375-a644-e7f14ba40218'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5f5ec5c5-4b98-47b6-acec-251751ad4e11'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many bereavement days are provided for non-immediate family members?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5f5ec5c5-4b98-47b6-acec-251751ad4e11'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c39542b0-ba63-40d5-9085-df02a3e95e78'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which employees are covered under the basic working time system?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c39542b0-ba63-40d5-9085-df02a3e95e78'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74c4f2c2-70bb-4bd2-8c13-0981d2e973ab'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is eligible for the OktaWell program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74c4f2c2-70bb-4bd2-8c13-0981d2e973ab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cab2c3f1-167e-44be-b62c-3d9dc3795499'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should an employee do if they cannot perform their job without using medication in a potentially policy-violating manner?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cab2c3f1-167e-44be-b62c-3d9dc3795499'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a90c337e-e253-4467-9a6a-a233b489d021'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if an employee is absent without notice at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a90c337e-e253-4467-9a6a-a233b489d021'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4aad241f-afcd-4dac-9f4b-6faaba28d02d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the maximum number of overtime hours per calendar year in Poland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4aad241f-afcd-4dac-9f4b-6faaba28d02d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8fb6cf51-759d-4e1d-84e5-831cc89e44b8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When will I receive my ''Welcome to Okta'' email?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8fb6cf51-759d-4e1d-84e5-831cc89e44b8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ea08c6a5-e052-4a29-bcae-92df68108d3f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What life and long-term disability coverage do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ea08c6a5-e052-4a29-bcae-92df68108d3f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6825d9a5-a2fc-4e45-ba9c-b59c15161006'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is lending an access badge to another person permitted?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6825d9a5-a2fc-4e45-ba9c-b59c15161006'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fdc57f7e-09ea-42d1-9dc5-fcd80c1ad27f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many days per week are employees required to work in the office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fdc57f7e-09ea-42d1-9dc5-fcd80c1ad27f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5900ab71-209f-4a85-beb8-9db334302e77'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What types of compliance training does Okta require?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5900ab71-209f-4a85-beb8-9db334302e77'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '72f5da65-fa28-4430-91b9-55792cc530eb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the criminal penalties for insider trading violations?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '72f5da65-fa28-4430-91b9-55792cc530eb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '990a1b7d-1388-426f-a8ad-ff470122df5b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is eligible for the Shift Differential Premium?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '990a1b7d-1388-426f-a8ad-ff470122df5b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '84d54859-b7b7-4423-b455-2b539e67628e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can Okta employees use a personal Box account to share Okta business files?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '84d54859-b7b7-4423-b455-2b539e67628e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '44e284e7-c88f-4548-9d8e-304ea7c097f8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What disability coverage is included in the Belgium pension scheme?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '44e284e7-c88f-4548-9d8e-304ea7c097f8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '18c7a1b4-4514-41b1-8346-96b16e2bc937'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What countries does the TOIL Policy apply to?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '18c7a1b4-4514-41b1-8346-96b16e2bc937'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81a50961-5fb0-40f0-8d24-e03d0038e688'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the Toronto office guide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81a50961-5fb0-40f0-8d24-e03d0038e688'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '18cf3dc3-503e-4b40-a12e-2fef67ba80fa'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I request statutory Social Fund benefits or housing loans from Okta Poland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '18cf3dc3-503e-4b40-a12e-2fef67ba80fa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '529480b4-43c3-4f86-8e6a-06717e631e57'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I park at the San Francisco headquarters?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '529480b4-43c3-4f86-8e6a-06717e631e57'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '63cd9fde-67d4-4d6d-8f54-9559b94729d4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What visa types does Okta sponsor for non-immigrant visa sponsorship?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '63cd9fde-67d4-4d6d-8f54-9559b94729d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9ba8e0f4-26e0-4b2c-aad1-8d248783ff01'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s tolerance for workplace violence threats?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9ba8e0f4-26e0-4b2c-aad1-8d248783ff01'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '41047e54-20b5-48e2-9091-bc3e866d81df'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who pays for workers'' compensation insurance at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '41047e54-20b5-48e2-9091-bc3e866d81df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c9d8edb2-e600-4b59-b1b7-44809da56ed0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I join a healthcare collective through Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c9d8edb2-e600-4b59-b1b7-44809da56ed0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43e33892-fcc7-43ee-bae3-09e71f76d4ce'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Within how long must a UK grievance appeal be submitted?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43e33892-fcc7-43ee-bae3-09e71f76d4ce'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6fdd8833-851a-4463-b91c-d9002747d83f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can an Illinois employee with a concealed carry license bring a firearm into Okta''s office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6fdd8833-851a-4463-b91c-d9002747d83f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bfbd66c5-eff5-4c23-8c12-b407ecec9d31'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta cover the costs of naturalization?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bfbd66c5-eff5-4c23-8c12-b407ecec9d31'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cd8cde89-fc10-44a8-99ef-248792359d33'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta handle US immigration site visits for visa-sponsored employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cd8cde89-fc10-44a8-99ef-248792359d33'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f9e3a540-d81f-48cd-8c8e-9b70125bfbd2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the eligibility requirements for an Okta internship?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f9e3a540-d81f-48cd-8c8e-9b70125bfbd2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '17de68f0-9ab9-4c76-b641-9a8e8954073c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences if a manager or colleague retaliates against an employee for reporting bullying or serving as a witness?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '17de68f0-9ab9-4c76-b641-9a8e8954073c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd23bc56c-240e-42d8-8fd9-6175d437f272'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find information about Okta''s Bengaluru, India office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd23bc56c-240e-42d8-8fd9-6175d437f272'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99b2b928-9e97-4701-b889-380cb3ba442d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who qualifies as an immediate family member for US bereavement leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99b2b928-9e97-4701-b889-380cb3ba442d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a25dda0-4688-4bdd-b697-9202d080dded'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Within how long must a UK grievance meeting be held after receiving a written grievance?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a25dda0-4688-4bdd-b697-9202d080dded'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b64a6d9-9949-4222-b3d1-ec6edaa08a81'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the eligibility requirements for an internal transfer?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b64a6d9-9949-4222-b3d1-ec6edaa08a81'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '154a0fa6-073d-4616-b40d-39c23d265d03'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many vacation days do Canada employees get per year?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '154a0fa6-073d-4616-b40d-39c23d265d03'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '539d0b87-ef87-4ac6-9962-e8572fd17e5f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there a maximum vacation balance for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '539d0b87-ef87-4ac6-9962-e8572fd17e5f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c9d1b179-b9eb-4b58-927f-78b2ff661c6d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is a Career Development Plan at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c9d1b179-b9eb-4b58-927f-78b2ff661c6d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be64fb67-7195-49bc-9640-b36061eb5e70'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many sessions do I have with Modern Health?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be64fb67-7195-49bc-9640-b36061eb5e70'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e482173-30c6-4241-9332-39e9d037c236'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Uruguay have a volunteer time off (VTO) benefit?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e482173-30c6-4241-9332-39e9d037c236'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a4ba304d-2980-41db-8bf9-d2f75bd2ad1d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is "material" information under the Insider Trading Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a4ba304d-2980-41db-8bf9-d2f75bd2ad1d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b3462b6a-d349-45a9-8727-6775296a163e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Tokyo office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b3462b6a-d349-45a9-8727-6775296a163e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ec070105-f1bb-467d-bb95-64e772e55a5b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of a "Record" under Okta''s Records Management Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ec070105-f1bb-467d-bb95-64e772e55a5b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f217184c-da8e-4c39-804d-c4f9ac5b6560'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Evidence of Insurability (EOI)?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f217184c-da8e-4c39-804d-c4f9ac5b6560'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f5de60ac-9fce-4ca5-a798-a16bf0709b58'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When does a "reasonable connection to Okta" exist on social media?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f5de60ac-9fce-4ca5-a798-a16bf0709b58'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '075b38e6-4398-4e96-88b9-cc590a8a9385'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I use this benefit to cover expenses for my dependents?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '075b38e6-4398-4e96-88b9-cc590a8a9385'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5d3fa047-5006-4620-bce0-09188c979f93'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How are threats made in jest treated under the Workplace Violence Policy (2023)?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5d3fa047-5006-4620-bce0-09188c979f93'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0b361d8-a441-4fe5-a724-bb703f363c61'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is job architecture?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0b361d8-a441-4fe5-a724-bb703f363c61'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93aab254-6a5a-4ab2-8d98-8ef5b4fd4e3e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I be laid off or terminated while on pregnancy disability leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93aab254-6a5a-4ab2-8d98-8ef5b4fd4e3e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b6e23010-f865-42ed-aced-6dcc9aa42953'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can unused OPST be carried over to the following year?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b6e23010-f865-42ed-aced-6dcc9aa42953'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74afa1ee-c9e0-4c34-9636-d91def010367'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if an employee gave false or misleading information on their employment application?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74afa1ee-c9e0-4c34-9636-d91def010367'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5395143-8a32-4971-9941-d36f8abf1153'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s New York office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5395143-8a32-4971-9941-d36f8abf1153'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c0132c9e-abb3-41f7-ba69-be1a9b3d2502'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to my OktaWell benefit if I leave the company?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c0132c9e-abb3-41f7-ba69-be1a9b3d2502'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af89389d-a744-404c-8c0f-1a011976bb7f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Will my identity be protected if I raise a concern in the United States?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af89389d-a744-404c-8c0f-1a011976bb7f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7d27d1b3-9473-4eef-bdff-3c7dd49b533c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s Code of Conduct?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7d27d1b3-9473-4eef-bdff-3c7dd49b533c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ecd913ee-0934-4d07-813e-101e96773947'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I complete the ARP process as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ecd913ee-0934-4d07-813e-101e96773947'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b4a3b5ab-8ebe-41dd-b294-696e16e36a1f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get reimbursed for health insurance?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b4a3b5ab-8ebe-41dd-b294-696e16e36a1f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cb8181fb-5403-4a42-ac82-e8bde4acbfbc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many hours of Okta Paid Sick Time are provided annually to US employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cb8181fb-5403-4a42-ac82-e8bde4acbfbc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '630d3b57-8e94-4652-b143-b8a1221aa93f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What healthcare and dental coverage does Okta provide in Canada?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '630d3b57-8e94-4652-b143-b8a1221aa93f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '89d81131-f81c-434f-90ec-f9600c9135f3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is BrightHire?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '89d81131-f81c-434f-90ec-f9600c9135f3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c95ae4e7-8e59-48f4-9321-5a7d9c0cfdc1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What tools does Okta use to manage hiring?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c95ae4e7-8e59-48f4-9321-5a7d9c0cfdc1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'de802115-10cf-4152-80cd-84a84c9be104'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of violating the Source Code Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'de802115-10cf-4152-80cd-84a84c9be104'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da876e4e-54ac-4b91-81fb-ce3986141c9d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there anyone I can speak with to better understand my benefit offerings?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da876e4e-54ac-4b91-81fb-ce3986141c9d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9344b5a6-b431-4b40-ad13-6165ac8977f0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What private medical insurance does Okta provide for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9344b5a6-b431-4b40-ad13-6165ac8977f0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '66030d8c-ef38-4de7-aaf9-8b3b1426e483'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is US Flexible PTO paid out upon separation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '66030d8c-ef38-4de7-aaf9-8b3b1426e483'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c40f6d63-9826-4ac9-bf9a-232a449e927b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I prohibited from removing or defacing documents in my confidential 201 personnel file during a review?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c40f6d63-9826-4ac9-bf9a-232a449e927b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '03e1d1cb-248a-4a45-9d57-4f3dd9badd8d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I access my dental and vision ID cards?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '03e1d1cb-248a-4a45-9d57-4f3dd9badd8d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6bd50a57-89f4-43c2-a1b0-042517a8089e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should customer complaints received on social media be handled?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6bd50a57-89f4-43c2-a1b0-042517a8089e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74f35f09-041f-4cf3-97b9-760c739dc7c4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if an employee breaches confidentiality obligations?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74f35f09-041f-4cf3-97b9-760c739dc7c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'aa9d8c35-9c2b-46a7-ad1a-6ae82e59401b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What compliance training is required at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'aa9d8c35-9c2b-46a7-ad1a-6ae82e59401b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1aba9c2b-7b86-463f-b68c-2437e4bfeb64'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if a visa holder fails to notify the People Team of international travel plans?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1aba9c2b-7b86-463f-b68c-2437e4bfeb64'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9abbe9e-4920-43f9-9f0e-d142b9f39cd8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who does the Code of Conduct apply to?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9abbe9e-4920-43f9-9f0e-d142b9f39cd8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6d1909ff-be53-49ec-b2fc-e18bb4b0d3bc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences for violating the Code of Conduct?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6d1909ff-be53-49ec-b2fc-e18bb4b0d3bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b66ef635-b609-425d-aa4d-fe3602c4b30b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the retention period for Okta Accounting Books and Ledgers?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b66ef635-b609-425d-aa4d-fe3602c4b30b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c9507acd-79cd-48bb-9471-8860b704f32f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the retention period for Whistleblower Reporting records?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c9507acd-79cd-48bb-9471-8860b704f32f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '66cdf921-7c09-43a1-a9e2-667bc54e1e3a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channel should I join for the Tokyo office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '66cdf921-7c09-43a1-a9e2-667bc54e1e3a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3a6151e-66dc-4c6e-b306-4d82160db781'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do internal job transfers at Okta include an equity refresh grant?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3a6151e-66dc-4c6e-b306-4d82160db781'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2afe0158-bfb9-4f37-8264-e7d198c57fdd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What tools are employees expected to use during a warrior shift?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2afe0158-bfb9-4f37-8264-e7d198c57fdd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3624a043-ad38-496e-892b-b4170ab5a1b2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What qualifies as a "serious health condition" under FMLA/CFRA?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3624a043-ad38-496e-892b-b4170ab5a1b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '283d912b-a06c-4992-9074-4fe38da33378'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the deadline for taking parental leave after the birth or placement of a child?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '283d912b-a06c-4992-9074-4fe38da33378'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e72fd75c-fec9-49f6-bc87-230311dfd126'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When is remote onboarding for new hires?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e72fd75c-fec9-49f6-bc87-230311dfd126'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '062950ca-552a-4a9e-bba7-cbd9e1d2219c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the pre-approval threshold for free or discounted conference passes to non-Government Officials?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '062950ca-552a-4a9e-bba7-cbd9e1d2219c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '373bea67-4d9e-4581-9f09-5a509fb35a37'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What weapons are prohibited on Okta premises under the Global Workplace Violence Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '373bea67-4d9e-4581-9f09-5a509fb35a37'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c4047e56-47c1-409f-879b-705ac6ee8ece'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Singapore office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c4047e56-47c1-409f-879b-705ac6ee8ece'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4c162b87-b004-4f79-b0dc-077e3743763e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can an employee be fired for gross misconduct if a harassment complaint against them is upheld?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4c162b87-b004-4f79-b0dc-077e3743763e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'df28b454-e491-4af7-837e-e6055de43234'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long do I have to appeal a harassment ruling to the VP People Business Partner, and can I re-hear original evidence?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'df28b454-e491-4af7-837e-e6055de43234'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '69e14644-0488-4fec-8e31-ccdbb2602b69'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I start a career development conversation with my manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '69e14644-0488-4fec-8e31-ccdbb2602b69'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3b823236-753f-4be5-b2bc-559361beacca'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Early Careers ERG?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3b823236-753f-4be5-b2bc-559361beacca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '54f4133f-219e-4853-ac00-05f3383fe650'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does direct deposit work for U.S. employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '54f4133f-219e-4853-ac00-05f3383fe650'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6b7cb363-a157-4009-a089-7640b4a8969b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get to SFHQ using public transportation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6b7cb363-a157-4009-a089-7640b4a8969b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '017f9a09-277d-421a-907b-d77e06086ea0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the maximum internship length in Canada?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '017f9a09-277d-421a-907b-d77e06086ea0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '71cc0306-698c-4455-9373-d9a69b558203'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are internships currently supported in Germany?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '71cc0306-698c-4455-9373-d9a69b558203'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '947e43e5-9dc5-4248-8eb5-9ea1aa86153b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I use the elevator during a fire evacuation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '947e43e5-9dc5-4248-8eb5-9ea1aa86153b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b291112e-d3a9-40ab-9fc8-6da3a3b941b3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Group Medical Cover (GMC) does Okta provide for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b291112e-d3a9-40ab-9fc8-6da3a3b941b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3e7d0b92-ac60-4a72-9899-fb50de09701e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Uruguay follow the global Okta Wellbeing Week?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3e7d0b92-ac60-4a72-9899-fb50de09701e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0228ce9-14b5-4374-9d69-b0797e42812c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which job families are currently eligible for the Shift Differential Premium?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0228ce9-14b5-4374-9d69-b0797e42812c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '974f8566-d142-48bb-b3d5-fa0bc82a6432'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I submit a candidate to be eligible for a referral bonus?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '974f8566-d142-48bb-b3d5-fa0bc82a6432'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f9da4fb3-d4bb-4959-9556-3ec730797876'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are bonuses guaranteed under the Remuneration Regulations, or determined separately at Employer discretion?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f9da4fb3-d4bb-4959-9556-3ec730797876'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '58a9300d-f483-4031-bbc7-4993b22dd3bb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I see a list of eligible OktaWell expense categories?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '58a9300d-f483-4031-bbc7-4993b22dd3bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0659198f-2e7d-4e79-82e9-5c45d6658ccd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the insured sum under Mexico''s major medical insurance plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0659198f-2e7d-4e79-82e9-5c45d6658ccd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd4e73d46-7317-482c-b550-954499011813'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta monitor compliance with the in-office policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd4e73d46-7317-482c-b550-954499011813'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7a6f567c-4e49-4255-acec-b7dfe195ba16'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I make changes to my benefits enrollment?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7a6f567c-4e49-4255-acec-b7dfe195ba16'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5736b85c-3377-464c-b217-8691ee341276'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in Commuter Benefits','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5736b85c-3377-464c-b217-8691ee341276'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd3b6550e-ef59-4096-bbaa-1266f02a9f75'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in the Lux Med healthcare plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd3b6550e-ef59-4096-bbaa-1266f02a9f75'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4e167a42-523a-419e-bbff-d8837228be4e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I upgrade my health plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4e167a42-523a-419e-bbff-d8837228be4e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a77472d7-2b5a-4f44-9770-df49ca5925b6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What death benefit is available to me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a77472d7-2b5a-4f44-9770-df49ca5925b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6cea8c8a-998d-4c73-989f-739b72e0837b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does the supplemental healthcare coverage work for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6cea8c8a-998d-4c73-989f-739b72e0837b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2807ef3e-634e-4448-a1ef-bf7f28ad333e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is TOIL?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2807ef3e-634e-4448-a1ef-bf7f28ad333e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0942921d-d33b-4f76-8e88-136fd90f2efc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is the quarterly reimbursement period defined for OktaWell?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0942921d-d33b-4f76-8e88-136fd90f2efc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'becfec4b-a7f6-4b47-bb79-784cfc7c61e3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What will the reimbursement look like on my payslip?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'becfec4b-a7f6-4b47-bb79-784cfc7c61e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eb878143-c835-468f-b687-9bcf677e3e37'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who must complete time cards at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eb878143-c835-468f-b687-9bcf677e3e37'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '634619c9-5ff6-4dc9-a793-36041ef2880a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Performance Improvement Required rating?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '634619c9-5ff6-4dc9-a793-36041ef2880a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7b8fa490-21bf-4322-a84d-0c98396f2cdd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the FONTE complementary pension fund in Italy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7b8fa490-21bf-4322-a84d-0c98396f2cdd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e188759f-683a-4eb6-81d7-315b066435a9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What disability insurance do I have?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e188759f-683a-4eb6-81d7-315b066435a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0147fb2e-d19d-4850-8cc9-bf4c194d6281'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should harassment discrimination or bullying be reported?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0147fb2e-d19d-4850-8cc9-bf4c194d6281'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '54110c6a-cdd8-474f-9140-4d130045a9b4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can an employee take advantage of corporate opportunities discovered through their Okta role?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '54110c6a-cdd8-474f-9140-4d130045a9b4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74ce50b0-f9dc-4cc2-aab1-fd655995aa78'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the YubiKey used for?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74ce50b0-f9dc-4cc2-aab1-fd655995aa78'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dcfb8012-98a2-4eee-af7d-a66139e4cda9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the OPD benefit for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dcfb8012-98a2-4eee-af7d-a66139e4cda9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc9d6725-b2f3-4d2d-afd2-aaebfc666073'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much vacation do I in Puerto Rico receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc9d6725-b2f3-4d2d-afd2-aaebfc666073'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4ac63cbc-23f8-4ea5-a63c-d1d92230e895'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I allowed to work overtime if I am pregnant and willingly consent to it?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4ac63cbc-23f8-4ea5-a63c-d1d92230e895'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fccd7861-d853-4ca4-9798-4d76bfc9b7d5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are recurring monthly payments eligible for OktaWell reimbursement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fccd7861-d853-4ca4-9798-4d76bfc9b7d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '425c9ae1-00f7-4246-a44f-5a757305f04d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are employer-paid benefit premiums taxable in Canada?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '425c9ae1-00f7-4246-a44f-5a757305f04d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '307be5b6-31c9-47e0-8f54-2da760b61e96'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What must an employee do if their access badge is lost or stolen?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '307be5b6-31c9-47e0-8f54-2da760b61e96'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e1bd2eae-e56c-440c-a2d3-cb3deadb732c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should I do as a visa-dependent employee when my address or status changes?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e1bd2eae-e56c-440c-a2d3-cb3deadb732c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '113249ec-d4c0-4f26-bd67-790a8e9767b4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who should employees contact with questions about meeting recording or retention?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '113249ec-d4c0-4f26-bd67-790a8e9767b4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ecca7de-ee1e-4d8c-a0a3-e650d54c239e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is covered under the Israel health insurance plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ecca7de-ee1e-4d8c-a0a3-e650d54c239e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fa0ecaef-63f5-4751-8301-3c8a1286eb1c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I join an ERG?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fa0ecaef-63f5-4751-8301-3c8a1286eb1c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '966f97da-68e7-497c-921d-e5b2a4e82f2e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are France employees'' minimum rest requirements under the Right to Disconnect Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '966f97da-68e7-497c-921d-e5b2a4e82f2e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ac78b24-6959-4e46-b294-d063dccce4f3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find a list of eligible FSA expenses?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ac78b24-6959-4e46-b294-d063dccce4f3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3a2c2fec-4b88-4287-9a7e-b3bb6ab1628a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When do my benefits take effect?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3a2c2fec-4b88-4287-9a7e-b3bb6ab1628a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7efea96b-ca0a-4737-869f-d266b7e64cc9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Paris office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7efea96b-ca0a-4737-869f-d266b7e64cc9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '91cd1fca-e8ee-4c7a-80f8-8d8585359e59'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long is the working time settlement period for Okta Poland employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '91cd1fca-e8ee-4c7a-80f8-8d8585359e59'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9be5bbf0-5412-4d68-b091-6ccebdc61ea0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta tolerate retaliation against employees who report concerns in good faith?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9be5bbf0-5412-4d68-b091-6ccebdc61ea0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '94c505c7-2761-4a19-9848-1a81803192c1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need an AI goal this year?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '94c505c7-2761-4a19-9848-1a81803192c1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8c39998e-a066-497b-b65c-0fff8dd5b195'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the eligibility requirements for FMLA/CFRA leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8c39998e-a066-497b-b65c-0fff8dd5b195'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e2fb4d51-7181-4b21-ba90-bcc35f12523e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s London office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e2fb4d51-7181-4b21-ba90-bcc35f12523e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0fa4cfc1-c335-49fd-9bec-ed8627614755'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What personal views disclaimer is recommended for Okta employees on social media?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0fa4cfc1-c335-49fd-9bec-ed8627614755'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6430ee18-20af-4510-8698-cd9173089038'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can Okta''s security surveillance cameras use facial recognition technology?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6430ee18-20af-4510-8698-cd9173089038'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a0a215e5-9ecb-4b35-ac2c-8b6f51491480'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is releasing Okta source code under an open source license without authorization permitted?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a0a215e5-9ecb-4b35-ac2c-8b6f51491480'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '98ad0cf5-f990-4580-a6e6-f7e4993be5a1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is RethinkCare?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '98ad0cf5-f990-4580-a6e6-f7e4993be5a1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a344f6cf-76d6-4d38-8e0a-9096a04b6753'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta offer fertility and family forming support?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a344f6cf-76d6-4d38-8e0a-9096a04b6753'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db8c5a5f-1fbc-4853-9c06-83969b94ea29'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in benefits as a new hire in Belgium?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db8c5a5f-1fbc-4853-9c06-83969b94ea29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2c54ff9c-6e79-4d1d-8754-ecb898115e39'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does paid witness leave apply if I am serving as a witness in a personal judicial proceeding rather than subpoenaed?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2c54ff9c-6e79-4d1d-8754-ecb898115e39'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3f9f4b70-4397-4e66-afdd-120ff9c539fa'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much advance notice must a South Korea employee give before voluntarily resigning?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3f9f4b70-4397-4e66-afdd-120ff9c539fa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '150f29a1-d4c0-43be-9915-49fa110f6012'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long do I have to make benefits changes after a life event?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '150f29a1-d4c0-43be-9915-49fa110f6012'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db92b07d-f541-4b64-8495-dd3213b3c356'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I stay updated on global immigration changes that affect Okta employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db92b07d-f541-4b64-8495-dd3213b3c356'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99174555-7d53-4f41-93a1-1e22f817fc75'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many weeks of paid parental leave does Okta provide globally?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99174555-7d53-4f41-93a1-1e22f817fc75'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '666d0533-fde6-4263-af42-c92a7e4a5d55'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Munich office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '666d0533-fde6-4263-af42-c92a7e4a5d55'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7c53e6ec-7e00-4333-8ba4-c9a8113b61e4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What medical coverage does Okta provide for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7c53e6ec-7e00-4333-8ba4-c9a8113b61e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c278ac80-ddd5-480b-aae1-7f3e352da155'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should India POSH complaints be filed?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c278ac80-ddd5-480b-aae1-7f3e352da155'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '179708ba-2570-447b-9b54-ee44a145373b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do exempt employees receive overtime compensation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '179708ba-2570-447b-9b54-ee44a145373b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b3177436-4e28-41b2-9800-e7c911d1de34'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there a resource to help me lead rewards conversations as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b3177436-4e28-41b2-9800-e7c911d1de34'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '47e2c40b-7c5c-4caa-b01b-15d4ea19ecec'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should I do if I get injured at work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '47e2c40b-7c5c-4caa-b01b-15d4ea19ecec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c7da03c7-6f5c-4615-8fbf-abb1a5c34083'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'As a manager, when should I submit the resignation form in the People Portal?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c7da03c7-6f5c-4615-8fbf-abb1a5c34083'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af760dad-4f74-4743-90dc-d7818974fd26'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in healthcare coverage as a new hire in France?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af760dad-4f74-4743-90dc-d7818974fd26'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '918e1dfe-d289-40e5-b9e6-b155383847d2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta provide business travel accident coverage for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '918e1dfe-d289-40e5-b9e6-b155383847d2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3945c181-026e-4cad-9a6f-1cc511537051'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What constitutes a "qualifying instance" for Okta Medical Pay?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3945c181-026e-4cad-9a6f-1cc511537051'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '487f9729-8e75-471e-81f7-2fdf6acab094'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Workday tasks are critical to complete before my start date?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '487f9729-8e75-471e-81f7-2fdf6acab094'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5f2a00d0-fb36-45ea-b27e-753babc7ee2b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When does Australia''s FDVL entitlement reset?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5f2a00d0-fb36-45ea-b27e-753babc7ee2b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6ca67b05-e7a7-469e-a90f-5de9d58331f9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What tools can I use to plan my internal career path?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6ca67b05-e7a7-469e-a90f-5de9d58331f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '885e0c5a-19ed-40e1-a90a-67ec205e9215'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta retaliate against employees who report harassment?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '885e0c5a-19ed-40e1-a90a-67ec205e9215'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3fe8f05-c5d4-416b-89b6-db9874dca7e3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'My commute is over 90 minutes. Do I still have to come in?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3fe8f05-c5d4-416b-89b6-db9874dca7e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '314eaab2-fdbb-495a-8952-f3c92abcd7d8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much maternity leave is a South Korea employee entitled to?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '314eaab2-fdbb-495a-8952-f3c92abcd7d8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7352611e-505a-4cf9-8b5b-9db85f29eca6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can a rejected UK flexible working request be appealed?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7352611e-505a-4cf9-8b5b-9db85f29eca6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd88595d0-d08f-4989-bd50-0ce20beddb91'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I submit multiple claims to OktaWell as long as I don’t exceed the quarterly limit?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd88595d0-d08f-4989-bd50-0ce20beddb91'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f68a2448-3d6a-4327-831b-0a62a4a6499e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What counts as a "close personal relationship" under the Conflicts of Interest Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f68a2448-3d6a-4327-831b-0a62a4a6499e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '120165d3-f06b-4273-b280-e451ae236cca'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Seoul office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '120165d3-f06b-4273-b280-e451ae236cca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e1685f89-adae-4fc2-b4dd-bec306b6eb66'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the discretionary compensation increase limit for promotions in countries other than India?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e1685f89-adae-4fc2-b4dd-bec306b6eb66'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dbc7f6ac-2989-4339-a5ab-dd70139009a6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What medications do I need to be careful about when traveling internationally for business?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dbc7f6ac-2989-4339-a5ab-dd70139009a6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07129876-64d2-4f68-8aac-4e99f42c25c8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I request time off in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07129876-64d2-4f68-8aac-4e99f42c25c8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f5bc7450-cd5d-4776-b45c-52d13e12049d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I update my legal or preferred name in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f5bc7450-cd5d-4776-b45c-52d13e12049d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0216c3ce-6942-4b2d-8945-ad5083d1b3c7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What resources are available if team members have questions or concerns about Door 2 culture?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0216c3ce-6942-4b2d-8945-ad5083d1b3c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0e1d5043-ae66-4a52-9326-96c80391adef'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of violating the Box Usage Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0e1d5043-ae66-4a52-9326-96c80391adef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9cc29139-8f70-4ea5-a970-c1f105f5b38e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can I verify whether my doctor is in-network with my medical plan or find a new doctor?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9cc29139-8f70-4ea5-a970-c1f105f5b38e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6c500aa9-8871-45cd-88f6-30edaae196d7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to my HSA if I decide to switch medical plans and will no longer be enrolled in Okta’s HDHP?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6c500aa9-8871-45cd-88f6-30edaae196d7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8138246d-163b-4a0f-97b3-ab7d73280985'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What accommodations must Okta provide for pregnant or breastfeeding employees in DC?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8138246d-163b-4a0f-97b3-ab7d73280985'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3e70bafc-dea5-4822-9b9b-38c2dbf1b09f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many days of paid paternity leave are provided in South Korea?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3e70bafc-dea5-4822-9b9b-38c2dbf1b09f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '588e1829-ec64-4151-b3a0-34f97499ea2f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long does Okta have to communicate a decision on a UK flexible working request?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '588e1829-ec64-4151-b3a0-34f97499ea2f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '48a37e03-dc42-4a11-ad2d-d945d4187930'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How far in advance must an employee discuss a permanent international move with their manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '48a37e03-dc42-4a11-ad2d-d945d4187930'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dff27f4e-9824-405d-9198-99ffba4e0bf8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences for non-compliance with the in-office policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dff27f4e-9824-405d-9198-99ffba4e0bf8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f5450b1a-c8b5-483a-aa71-9ff404d116d7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is covered by the Global Workplace Violence Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f5450b1a-c8b5-483a-aa71-9ff404d116d7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1475ec16-ee82-4e8e-9bac-b1bef91b44af'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is eligible for the Okta Car Allowance in EMEA?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1475ec16-ee82-4e8e-9bac-b1bef91b44af'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1f16d103-a6ef-4641-81b2-a65788ee6cb8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much sick time do U.S. interns accrue?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1f16d103-a6ef-4641-81b2-a65788ee6cb8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ad50e804-7ba2-4d55-b324-3298c0d47470'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who pays for healthcare premiums for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ad50e804-7ba2-4d55-b324-3298c0d47470'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7745b6e8-80e3-4fb9-91fd-206e7755bb8f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Poland have a wellbeing program like LearnLux?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7745b6e8-80e3-4fb9-91fd-206e7755bb8f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '82d0509c-e37d-4175-803a-cebd5dd923af'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the retirement age for South Korea employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '82d0509c-e37d-4175-803a-cebd5dd923af'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1680300a-c32d-41ab-9572-596a63ddef15'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can a single incident constitute sexual harassment in Ireland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1680300a-c32d-41ab-9572-596a63ddef15'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7d72e360-f907-4e0a-a237-213e8d6014e8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of bullying at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7d72e360-f907-4e0a-a237-213e8d6014e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9cbf4c61-3412-4c5d-a87c-0e3da4e7e1eb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta protect employees who report Drug and Alcohol Policy violations from retaliation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9cbf4c61-3412-4c5d-a87c-0e3da4e7e1eb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0de63ad6-fda3-4fe7-a3e9-9bb07a6bcc3e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channels should I join for the Seoul office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0de63ad6-fda3-4fe7-a3e9-9bb07a6bcc3e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f767df5d-8869-440c-9442-2d8b2df3df1d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What financial wellness support is available to me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f767df5d-8869-440c-9442-2d8b2df3df1d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f19170c4-47d2-444a-9b70-c5bad016036a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the timing requirement for submitting a candidate referral?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f19170c4-47d2-444a-9b70-c5bad016036a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e35b5420-1738-4146-92fe-9e2f4cd08c3f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of violating the Drug and Alcohol Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e35b5420-1738-4146-92fe-9e2f4cd08c3f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e8e7199b-e422-4926-92a6-4e386829a953'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Driving to SFHQ','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e8e7199b-e422-4926-92a6-4e386829a953'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5892fac6-12e1-47a4-ab81-e89cd7819a75'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the F-1 OPT eligibility requirements for employment at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5892fac6-12e1-47a4-ab81-e89cd7819a75'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6c8d37d5-d169-40a2-ab89-dca73a24bac8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the I-9 reverification process for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6c8d37d5-d169-40a2-ab89-dca73a24bac8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af301f0d-eca0-4173-bdcf-ca5a1ab9ad55'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is bribery ever permitted at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af301f0d-eca0-4173-bdcf-ca5a1ab9ad55'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9ee5266b-b8af-4509-add5-753795fa1abd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the retention period for Video Surveillance recordings?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9ee5266b-b8af-4509-add5-753795fa1abd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9c780d87-2c4f-411f-a100-0b06fd03ab83'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of violating the Compensation Policy for Internal Job Transfers?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9c780d87-2c4f-411f-a100-0b06fd03ab83'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bb0c985c-ca8c-4b26-b0ff-7c0e8c44a413'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does the Ireland pension plan work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bb0c985c-ca8c-4b26-b0ff-7c0e8c44a413'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f030d0c5-cefb-4def-b833-e819ba0616a4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Will my Okta parental leave pay be reduced or offset by state disability or paid family leave benefits?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f030d0c5-cefb-4def-b833-e819ba0616a4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6069e64b-958d-469d-9c46-77796ae11390'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there a limit on how much US Flexible PTO an employee can take?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6069e64b-958d-469d-9c46-77796ae11390'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ed74534d-309a-40fd-8797-bc9fd0c18ba2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channels should I join for the Sydney office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ed74534d-309a-40fd-8797-bc9fd0c18ba2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6af9540b-5e78-459a-b2a7-373445d1198c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get an office badge at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6af9540b-5e78-459a-b2a7-373445d1198c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b51a2067-d8ce-4603-8833-bca3b8a168ed'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I request an ergonomic assessment?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b51a2067-d8ce-4603-8833-bca3b8a168ed'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2abe9fa7-d36d-465f-9f7f-d0ca614b8df0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Japan have a group health insurance association benefit?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2abe9fa7-d36d-465f-9f7f-d0ca614b8df0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '63d786cf-44cb-4bd3-bd7e-f08b5714e34e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is self-review required for the Mid-Year Check-In?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '63d786cf-44cb-4bd3-bd7e-f08b5714e34e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6373feea-6f15-4c60-a071-dcbf88563753'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What vision benefit does Okta provide in Sweden?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6373feea-6f15-4c60-a071-dcbf88563753'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e572a9f7-9c0d-46ee-ab6e-5d300d620ad7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I allowed to work overtime without prior written clearance from my Department Head?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e572a9f7-9c0d-46ee-ab6e-5d300d620ad7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '539e703c-cded-4da4-b443-e993e90d4dd7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the correct way to submit a Workday case through the People Portal?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '539e703c-cded-4da4-b443-e993e90d4dd7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '929e4a97-388d-4ac5-a89d-2830df6f105a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many vacation days does an Argentina employee with less than 5 years of service receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '929e4a97-388d-4ac5-a89d-2830df6f105a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5cd65fc2-7bb4-407a-82ca-e3e651bb6dbc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can records subject to a Legal Hold be disposed of under the Retention Schedule?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5cd65fc2-7bb4-407a-82ca-e3e651bb6dbc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '63ffc413-e12c-47f2-98f9-bb52e025732c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channel should I join to connect with the Chicago office community?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '63ffc413-e12c-47f2-98f9-bb52e025732c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9eac1e61-1f85-44b3-a2fc-0cda7ae8c312'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if an emergency work assignment prevents me from getting 11 hours of uninterrupted daily rest?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9eac1e61-1f85-44b3-a2fc-0cda7ae8c312'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '231f9e09-234f-40eb-9574-aa88d91d0403'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When do my Modern Health sessions reset?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '231f9e09-234f-40eb-9574-aa88d91d0403'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '336badd8-a4de-4be8-a943-837dabf4b7cb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What healthcare coverage does Okta provide for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '336badd8-a4de-4be8-a943-837dabf4b7cb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '20e46fa5-8749-4257-a884-ae6f2b8f209e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Stockholm office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '20e46fa5-8749-4257-a884-ae6f2b8f209e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '97202d41-5587-49fd-a0e8-1d382aa6522b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I qualify in OktaWell if I am a contractor or intern?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '97202d41-5587-49fd-a0e8-1d382aa6522b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6fa1f5b0-9f59-499a-9431-4d00030cc6a5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can the at-will employment policy be changed at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6fa1f5b0-9f59-499a-9431-4d00030cc6a5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '59cdb2df-f8b7-41cd-946f-c3439f68f1ce'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should I ask candidates to assess AI proficiency?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '59cdb2df-f8b7-41cd-946f-c3439f68f1ce'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a433c295-a5e7-4977-b9b5-b724e0870f70'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to the car allowance when an employee goes on unpaid leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a433c295-a5e7-4977-b9b5-b724e0870f70'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '910e861c-73f5-45a4-8b2f-68d561bf4658'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s RAPID decision-making framework?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '910e861c-73f5-45a4-8b2f-68d561bf4658'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6c8b171e-457a-4551-910b-7369742d980a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the deadline for aligning on FY27 individual goals with my manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6c8b171e-457a-4551-910b-7369742d980a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1aee993d-bc4f-4e26-8ded-e3b561c4f5b2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Amsterdam office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1aee993d-bc4f-4e26-8ded-e3b561c4f5b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e2476327-4248-4d63-bddb-cc564cf83479'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What if I am a U.S. employee and do not want to provide my direct deposit information?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e2476327-4248-4d63-bddb-cc564cf83479'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '89064d4e-dc7a-4e3d-9ae1-10c1c761f5b9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the three-part green card application process at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '89064d4e-dc7a-4e3d-9ae1-10c1c761f5b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5b0a96bd-8b61-4469-a378-be064226bfd4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does superannuation work work for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5b0a96bd-8b61-4469-a378-be064226bfd4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4678e65d-c39d-43ad-8d46-20c644ab5483'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need to include an AI goal in my FY27 individual goals even if my role is not technical?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4678e65d-c39d-43ad-8d46-20c644ab5483'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dfb38961-e18b-4874-9cca-f05a0012c962'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What types of complaints do the Audit Committee Complaint Procedures cover?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dfb38961-e18b-4874-9cca-f05a0012c962'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ea4c4ff9-64e3-4534-9a30-e8980d2c520e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if I exceed my session limits with Modern Health?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ea4c4ff9-64e3-4534-9a30-e8980d2c520e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2cacb5ca-b9ea-413e-be1a-430d1409c0a9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Sydney office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2cacb5ca-b9ea-413e-be1a-430d1409c0a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc55b103-febe-4df7-a279-e7995f4cda0f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is responsible for ensuring internet access in any work location?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc55b103-febe-4df7-a279-e7995f4cda0f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b30afdbe-d102-46f9-be0c-5670f164a590'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there a cure for HIV according to the workplace policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b30afdbe-d102-46f9-be0c-5670f164a590'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6e8d3c6f-e244-4e86-ae84-f161860c4cea'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much maternity leave is a Japan employee eligible for before childbirth?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6e8d3c6f-e244-4e86-ae84-f161860c4cea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f69aeee-bbbe-497a-a8a6-db02da885034'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find information about Okta''s London, United Kingdom office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f69aeee-bbbe-497a-a8a6-db02da885034'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6495963e-516d-4746-b2a7-c0c14f3eacec'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I assign someone else to manage recognition on my behalf in Oktappreciate?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6495963e-516d-4746-b2a7-c0c14f3eacec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '328691dc-9dc9-4e4f-a153-8d433fbd462b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When are Founder''s Awards nominations open?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '328691dc-9dc9-4e4f-a153-8d433fbd462b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99c59f49-ac93-4f0a-aad4-c8cb6c7b3824'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are senior managers covered under these Remuneration Regulations?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99c59f49-ac93-4f0a-aad4-c8cb6c7b3824'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db5559ec-2d1f-4e9f-bb2d-183d8008cb37'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who do I contact if a reimbursement is missing from my payslip?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db5559ec-2d1f-4e9f-bb2d-183d8008cb37'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '700ca375-57ff-4902-92c8-8365cf12b2bc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can personnel with a close personal relationship work together in a direct reporting line?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '700ca375-57ff-4902-92c8-8365cf12b2bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf714ab3-b1af-4bcb-96fa-7cf16004980d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is the exercise of employee stock options exempt from the Insider Trading Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf714ab3-b1af-4bcb-96fa-7cf16004980d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ef035281-10f0-429a-bb61-5c17703327ae'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many hours of OPST do US employees hired between July 1 and December 31 receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ef035281-10f0-429a-bb61-5c17703327ae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e13061a8-ee9e-4c98-b076-f134481f6411'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When must I complete their benefits enrollment?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e13061a8-ee9e-4c98-b076-f134481f6411'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '084d4773-f79e-4865-8afc-a9cdae54011a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does every arrest result in suspension or termination at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '084d4773-f79e-4865-8afc-a9cdae54011a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c2337920-4b7a-40cb-900a-a9c35265f525'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long can a temporary international move last?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c2337920-4b7a-40cb-900a-a9c35265f525'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4203e88b-0e63-48f4-9c52-1644c5569aef'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What information does Okta disclose in employee references?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4203e88b-0e63-48f4-9c52-1644c5569aef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf8d3aa7-737c-4f18-8632-7281e6b15753'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What steps do I need to take when my home address changes as a visa-dependent employee?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf8d3aa7-737c-4f18-8632-7281e6b15753'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd0f78856-ae2d-42e8-a834-90681c2fb655'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the four types of workplace violence defined in the WVPP?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd0f78856-ae2d-42e8-a834-90681c2fb655'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4205cc0c-1b73-4523-b8c3-588b76869972'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channel should I join for the Bellevue, Washington office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4205cc0c-1b73-4523-b8c3-588b76869972'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3cf35b43-2710-4973-98df-73a0ff19e6e8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is Zoom AI approved for interviewing?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3cf35b43-2710-4973-98df-73a0ff19e6e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2860119e-9e47-450b-a89a-4e236b9f50e3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the purpose of the Home Location Change Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2860119e-9e47-450b-a89a-4e236b9f50e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b219ee5f-a392-46c0-9c03-ef5607d03f1a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is the in-office requirement waived during business travel?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b219ee5f-a392-46c0-9c03-ef5607d03f1a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '37e570da-2bbb-40bc-8ca8-f7338c4cc214'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s vision?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '37e570da-2bbb-40bc-8ca8-f7338c4cc214'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4d018472-5c52-4e8c-a7c9-acfb429a5b03'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should an employee do if their conflict of interest situation changes?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4d018472-5c52-4e8c-a7c9-acfb429a5b03'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '964ffe8d-28c0-4710-99e0-0d1e7f54d70e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should an employee do if they sustain a work-related injury?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '964ffe8d-28c0-4710-99e0-0d1e7f54d70e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a12a8bbb-ddd4-4a2c-ad69-c36acfbeff73'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can employees record meetings with the legal team?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a12a8bbb-ddd4-4a2c-ad69-c36acfbeff73'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bcbe5066-cb80-42d8-89e9-28f8ac969280'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to my health insurance if I do not pay my employee contributions during PDL?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bcbe5066-cb80-42d8-89e9-28f8ac969280'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5af716fa-7661-486b-a323-6ba56db17a77'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is in-person onboarding at Okta and when is it required?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5af716fa-7661-486b-a323-6ba56db17a77'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '47846727-baf6-4454-b148-e2c74d15d41b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is the probation period counted toward continuous years of service in South Korea?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '47846727-baf6-4454-b148-e2c74d15d41b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7994ccdf-72ad-42a5-9875-656a235f00c1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What break is provided to employees working at least 6 hours a day?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7994ccdf-72ad-42a5-9875-656a235f00c1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c1135c39-59ec-4f05-8d49-36259e165f42'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s approach to compensation for country-to-country transfers?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c1135c39-59ec-4f05-8d49-36259e165f42'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd692031e-5690-422c-bf79-eacf09ff66e9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s Physical Security and Safety approach?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd692031e-5690-422c-bf79-eacf09ff66e9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff93bbdf-b100-4ed9-acaf-d23b04d74b7a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long does Zoom retain cloud recordings?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff93bbdf-b100-4ed9-acaf-d23b04d74b7a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0dfaaf21-5e88-4844-a74d-697e82ed8f6c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is it permissible to access Box if an external partner shares a Box link?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0dfaaf21-5e88-4844-a74d-697e82ed8f6c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ef0f0e1-6d95-4161-9e55-7e5cf900c693'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the education fund (Keren Hishtalmut) benefit in Israel?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ef0f0e1-6d95-4161-9e55-7e5cf900c693'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8c51ec07-b31b-4855-9d56-4722fbd7155e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What do I need to complete in my first week at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8c51ec07-b31b-4855-9d56-4722fbd7155e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '59edf0c1-b15b-4d06-ae36-263ee6975ce2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s Flexible PTO policy for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '59edf0c1-b15b-4d06-ae36-263ee6975ce2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '55be1aac-9824-4c06-8967-4a1d50c630d7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the San Francisco office guide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '55be1aac-9824-4c06-8967-4a1d50c630d7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af03d606-41b4-4e7f-afe3-cccc0a81f0f0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are U.S. non-exempt employees eligible for the Global Warrior Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af03d606-41b4-4e7f-afe3-cccc0a81f0f0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f50e9189-6283-46b5-8be2-0fd35f94dc8a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What do I need to do to onboard a new employee as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f50e9189-6283-46b5-8be2-0fd35f94dc8a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd8206c95-b6fb-4264-841e-5128916c8543'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I receive business travel accident coverage?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd8206c95-b6fb-4264-841e-5128916c8543'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dde1bed1-1096-49c3-b19b-edbc0c4f7a92'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can I verify whether my dentist is in-network or find a new dentist?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dde1bed1-1096-49c3-b19b-edbc0c4f7a92'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3d2c0ddd-4d6d-422d-a308-b00be8dc6221'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do employees have a right to inspect their personnel files?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3d2c0ddd-4d6d-422d-a308-b00be8dc6221'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '780963b8-0932-4017-9941-d2847975bdda'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'As an engagement manager, do I decide if a KMC contractor observes Philippine public holidays?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '780963b8-0932-4017-9941-d2847975bdda'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7bf2f934-0709-450f-8fac-cbd4bf40f23e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long must workplace violence hazard identification records be retained?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7bf2f934-0709-450f-8fac-cbd4bf40f23e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'beb38e43-3f07-498f-82bd-0fa89c8111c1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is the accommodation process confidential?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'beb38e43-3f07-498f-82bd-0fa89c8111c1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd671fe73-05c1-4cbc-9c98-af6280a09559'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I set clear expectations without writing formal goals as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd671fe73-05c1-4cbc-9c98-af6280a09559'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c77b694c-6a81-4ca4-8dec-50b8ea46fd20'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the possible consequences if a harassment complaint is upheld in Ireland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c77b694c-6a81-4ca4-8dec-50b8ea46fd20'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5b389aec-11e3-4c1e-b109-26474e1826e3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Stockholm office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5b389aec-11e3-4c1e-b109-26474e1826e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc62f5d8-cf2e-4976-9a44-e9c1c1d23ef3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When must a home location change be approved?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc62f5d8-cf2e-4976-9a44-e9c1c1d23ef3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6d6492f5-cf1c-4a6d-96b1-1d780256e012'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who does the Okta Partner Code of Conduct apply to?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6d6492f5-cf1c-4a6d-96b1-1d780256e012'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f6317644-b911-444c-9107-a49a214f726d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of a Compa-ratio?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f6317644-b911-444c-9107-a49a214f726d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0408236-a43f-4315-ab76-62b715350735'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which internal transfers require PBP and Compensation Business Partner review?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0408236-a43f-4315-ab76-62b715350735'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f84fdf6-ff28-4300-861f-03f7d435368c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to the car allowance upon termination of employment?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f84fdf6-ff28-4300-861f-03f7d435368c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '49d86a44-1e84-4ba3-8442-6d33118e7332'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are "screen scraper" AI tools permitted at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '49d86a44-1e84-4ba3-8442-6d33118e7332'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ddf926f-4fa4-4155-a4c2-808d5c494fb7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long does Okta US Medical Pay continue?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ddf926f-4fa4-4155-a4c2-808d5c494fb7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fb369cde-4e6f-41b6-a7c2-c5fa24d91264'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What constitutes sexual harassment at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fb369cde-4e6f-41b6-a7c2-c5fa24d91264'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fadeabef-6080-4eb4-bd25-e71ad3e215de'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the consequence of violating the Home Location Change Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fadeabef-6080-4eb4-bd25-e71ad3e215de'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1a589380-ad28-4ac8-b692-5db117ee0982'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find all of Okta''s policies in one place?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1a589380-ad28-4ac8-b692-5db117ee0982'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dce5222f-53d0-4da6-a489-cd968896139e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are Okta''s guiding principles?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dce5222f-53d0-4da6-a489-cd968896139e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '36674b42-bb60-4f12-8854-d32ed4782876'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of a Promotion in the context of internal transfers?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '36674b42-bb60-4f12-8854-d32ed4782876'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bdfbf8d3-c4b0-4505-8527-195d7f95e81b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What travel and expense reimbursements are interns eligible for?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bdfbf8d3-c4b0-4505-8527-195d7f95e81b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0072ff1-b4c7-492c-839c-e5311d9eb875'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When is the Bengaluru office open?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0072ff1-b4c7-492c-839c-e5311d9eb875'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07e00926-b8ad-453f-8118-33148436cca2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the annual coverage limit for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07e00926-b8ad-453f-8118-33148436cca2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '92ce3704-d900-4e51-8096-0d9e08df29d0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I forfeit my regular holiday pay if I am absent without pay on the working day immediately preceding a regular holiday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '92ce3704-d900-4e51-8096-0d9e08df29d0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8e2b585-ca58-4c7d-8900-fa39cacc7aae'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is HIV/AIDS defined under the workplace policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8e2b585-ca58-4c7d-8900-fa39cacc7aae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '330fb1f6-7ad5-43ac-9a94-859bb6558050'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How quickly must a Poland employee notify their superior about an absence?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '330fb1f6-7ad5-43ac-9a94-859bb6558050'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '97dfd73e-b273-457d-a313-c876b0fddf0a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Biking directions to SFHQ','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '97dfd73e-b273-457d-a313-c876b0fddf0a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b2e31dcd-58e4-44ab-bf58-38cad35999a9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When is the SF office open?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b2e31dcd-58e4-44ab-bf58-38cad35999a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '758ceb34-0ec7-486f-a09b-6f7262f7ea77'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should an employee do if faced with a situation not clearly covered by the Code of Conduct?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '758ceb34-0ec7-486f-a09b-6f7262f7ea77'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0df8175e-e1f9-4922-b6c1-e49c890076a9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does a KMC contractor handle sick leave when their PTO is exhausted?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0df8175e-e1f9-4922-b6c1-e49c890076a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b9ec1bb8-50c4-4ec0-8a85-e9108fd035d5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What Slack channels should I join for the Singapore office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b9ec1bb8-50c4-4ec0-8a85-e9108fd035d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e3de1fbd-9e53-4550-b686-64ec43a002e7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does the policy apply to temporary, contractual, or probationary employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e3de1fbd-9e53-4550-b686-64ec43a002e7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c42c5ab0-af21-4a7e-b153-ed6bf26e6265'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the four stages of UK disciplinary sanctions?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c42c5ab0-af21-4a7e-b153-ed6bf26e6265'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a0046c69-b510-4c0e-8233-424f605cbd32'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should I do if my claim is denied?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a0046c69-b510-4c0e-8233-424f605cbd32'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc9795fe-f350-4b4d-82ff-76598303d685'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are "facilitating payments" and are they permitted?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc9795fe-f350-4b4d-82ff-76598303d685'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1adcdaa-9eae-4e12-8755-9bb78cc34323'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When are gifts entertainment and hospitality permitted under the Anti-Corruption Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1adcdaa-9eae-4e12-8755-9bb78cc34323'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'abff799f-4dff-433f-a2a6-0d3da1044794'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are contingent workers eligible for company-sponsored benefits like parental leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'abff799f-4dff-433f-a2a6-0d3da1044794'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a75ffa94-df93-44c1-80fc-788c2ff1e3b6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Seoul office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a75ffa94-df93-44c1-80fc-788c2ff1e3b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0f8e5a77-3503-44c2-adef-4fe9e296aee1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When does an employee become eligible for Okta US Medical Pay?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0f8e5a77-3503-44c2-adef-4fe9e296aee1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6b812fb4-f689-40b4-be3f-f0cd61caee6b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I find my payslips in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6b812fb4-f689-40b4-be3f-f0cd61caee6b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f783a088-3683-444e-a955-6c4c4eef8496'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which Okta offices are located in Australia?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f783a088-3683-444e-a955-6c4c4eef8496'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1b2d296b-967c-4a1f-b186-600363556817'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can a domestic partner be enrolled in Okta''s US benefits?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1b2d296b-967c-4a1f-b186-600363556817'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '06b617f3-59b3-4098-b487-86450034af18'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Will Okta sponsor premium processing for H-1B extensions?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '06b617f3-59b3-4098-b487-86450034af18'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '59f1e9b1-efcf-48c5-ba2a-05b61c1e0c51'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences for personnel who violate the Anti-Corruption Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '59f1e9b1-efcf-48c5-ba2a-05b61c1e0c51'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7027dc0c-74c1-4aad-acc2-9d62f85332b3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does a CGS Romania contractor follow Okta''s standard time-off policies?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7027dc0c-74c1-4aad-acc2-9d62f85332b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6f338f57-614f-478f-ad05-79a9243c7c18'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens after three cab "No Shows" for India employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6f338f57-614f-478f-ad05-79a9243c7c18'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '793ee619-b4f4-4d97-924a-be8253e2c404'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the High Impact Feedback model at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '793ee619-b4f4-4d97-924a-be8253e2c404'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '319a3660-3be4-42dd-88e7-ad5b657014e9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which language version of the South Korea Rules of Employment prevails in case of conflict?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '319a3660-3be4-42dd-88e7-ad5b657014e9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '226e8c1f-2e45-4037-92ef-2c2c17d9679e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When are referral bonuses paid out?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '226e8c1f-2e45-4037-92ef-2c2c17d9679e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6d058728-8100-43d7-b4fd-297cc7c1fac9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get to the Dublin office by public transit?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6d058728-8100-43d7-b4fd-297cc7c1fac9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ef0b970-3989-4b30-863b-b6278b2310b2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When do regular full-time employees become eligible for Okta-sponsored benefits?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ef0b970-3989-4b30-863b-b6278b2310b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c6112958-2733-4163-88dd-5a06556e6928'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there parking available at the Bengaluru office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c6112958-2733-4163-88dd-5a06556e6928'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9863bc15-e643-4fad-99e6-8777af71c766'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the Bengaluru office guide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9863bc15-e643-4fad-99e6-8777af71c766'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6c303dc6-b34e-4b73-b718-5135d4c3707a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What health-related reimbursements is available to me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6c303dc6-b34e-4b73-b718-5135d4c3707a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8fc7f4ce-49bc-4218-af6e-1bbd7804faca'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of violating the Social Media Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8fc7f4ce-49bc-4218-af6e-1bbd7804faca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8c41c6ae-faa2-4e8e-8b5d-2088f651592c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the start and end times for the four available work shifts?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8c41c6ae-faa2-4e8e-8b5d-2088f651592c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd7e8cb7a-4864-4d58-921f-3200f1c9f1d2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the standard working hours for Poland employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd7e8cb7a-4864-4d58-921f-3200f1c9f1d2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ec301155-c0ef-4685-a9f5-3aaf495e828d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When is remuneration paid in Poland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ec301155-c0ef-4685-a9f5-3aaf495e828d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '20410b08-df99-4662-8735-a158ae390441'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get access to BrightHire?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '20410b08-df99-4662-8735-a158ae390441'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0b60067f-e59a-4363-bf30-4a2f75a51fa0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the GEH pre-approval threshold for non-Government Officials?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0b60067f-e59a-4363-bf30-4a2f75a51fa0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ed8e1c41-7049-439e-b6bb-1aa630239e7f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can an employee be suspended from work on full pay while a bullying investigation is ongoing?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ed8e1c41-7049-439e-b6bb-1aa630239e7f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fef4334f-5f93-40a3-873f-ce0040968fb7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What life and total permanent disability coverage do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fef4334f-5f93-40a3-873f-ce0040968fb7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '80b0d48d-fcc1-436e-a1f4-7e72ad03b8d1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in benefits as a new hire in Spain?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '80b0d48d-fcc1-436e-a1f4-7e72ad03b8d1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6b575434-116a-4383-9213-70a87bd06183'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if I fail to submit a copy of the original summons to my manager before taking jury leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6b575434-116a-4383-9213-70a87bd06183'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be5c4101-cc5f-43d9-9447-1f9c3cb11577'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is the Stockholm office easily accessible by public transport?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be5c4101-cc5f-43d9-9447-1f9c3cb11577'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ad3fe5de-0c01-4d0a-a15f-4e4551fdbc84'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What do I do if my laptop or YubiKey doesn''t arrive on time?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ad3fe5de-0c01-4d0a-a15f-4e4551fdbc84'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db0ea97d-bd08-48b0-b40c-ef6eb332b939'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Annual Health Check-Up benefit for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db0ea97d-bd08-48b0-b40c-ef6eb332b939'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0c4b69de-229c-4d23-b9c9-0d5a2939051a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I submit OPD and AHC reimbursements?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0c4b69de-229c-4d23-b9c9-0d5a2939051a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3eb29e77-2f3c-4e2b-9e70-6dccba06e3bc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where should meeting recordings be stored?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3eb29e77-2f3c-4e2b-9e70-6dccba06e3bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3df29db6-263a-442b-940b-66433fe880cf'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the purpose of the Box Usage Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3df29db6-263a-442b-940b-66433fe880cf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '23ec954a-7ab6-44b7-9dc5-3bcc3b08fbc3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can Okta require me to request a postponement or excusal from jury service if my absence creates a hardship?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '23ec954a-7ab6-44b7-9dc5-3bcc3b08fbc3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fa755f8e-3131-4992-9653-2e0adaed174d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to my health insurance coverage if I fail to pay employee contributions during parental leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fa755f8e-3131-4992-9653-2e0adaed174d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f9ff636d-eb66-442e-8a69-a60d536ad1cf'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is South Korea severance pay calculated?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f9ff636d-eb66-442e-8a69-a60d536ad1cf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3bb1dc6a-fd0b-4ef2-b97c-b8db506225c6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the mandatory retirement age for Japan employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3bb1dc6a-fd0b-4ef2-b97c-b8db506225c6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f05959cc-07e8-4682-80e7-221bc8bfd066'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What costs is an employee responsible for when receiving a car allowance?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f05959cc-07e8-4682-80e7-221bc8bfd066'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ad2176f7-9f26-47eb-b3f7-aae58f884933'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are my team’s designated team days in Bengaluru?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ad2176f7-9f26-47eb-b3f7-aae58f884933'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d60721f-3e46-49ff-9467-e69d1ed74482'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I verify my employment at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d60721f-3e46-49ff-9467-e69d1ed74482'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eb906534-2811-4a1e-a6dd-0e8716810b43'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the purpose of the Social Media Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eb906534-2811-4a1e-a6dd-0e8716810b43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ccaf0db7-9cf4-40e1-8a46-96d46a377dad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s policy on insider trading per the Code of Conduct?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ccaf0db7-9cf4-40e1-8a46-96d46a377dad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0648f401-d53c-4607-b08a-62ae58230a30'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can complaints be submitted to the Audit Committee?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0648f401-d53c-4607-b08a-62ae58230a30'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be278cdb-690d-44f5-88a3-07e5997a42df'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find a copy of my life insurance + ad&d policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be278cdb-690d-44f5-88a3-07e5997a42df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '97e905be-8d59-43e4-b0ef-718b0c74dc58'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if I miss the enrollment deadline?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '97e905be-8d59-43e4-b0ef-718b0c74dc58'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '08db236f-bd9b-4af0-9abd-90035bce74b7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the EST healthcare fund for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '08db236f-bd9b-4af0-9abd-90035bce74b7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bde28f44-6a43-4a90-af2a-50515f271529'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta''s pension contribution work for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bde28f44-6a43-4a90-af2a-50515f271529'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eaf0b42e-51fd-4bf7-9ccb-d21a6c12b66b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does the I-9 verification process look like for me as a new hire in the US?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eaf0b42e-51fd-4bf7-9ccb-d21a6c12b66b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '96ee1b72-7840-45dd-99cc-e6800217f34d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need to be enrolled in an Okta health insurance plan to participate in OktaWell?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '96ee1b72-7840-45dd-99cc-e6800217f34d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6729d1b6-d70a-42f1-bb72-7c4d329bf8dd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I purchase an expensive item and have it reimbursed through OktaWell over multiple quarters?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6729d1b6-d70a-42f1-bb72-7c4d329bf8dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f1fd6998-4c1c-4860-8e16-5f1472789c5f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What approval is needed for WFH arrangements exceeding 6 weeks?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f1fd6998-4c1c-4860-8e16-5f1472789c5f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e96969f9-4aef-4497-86af-2e4277ff49b6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I update my bank details or direct deposit in Workday after relocating?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e96969f9-4aef-4497-86af-2e4277ff49b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '52089327-0e53-4cd4-a475-f8b579a13cde'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences for violating the Conflicts of Interest Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '52089327-0e53-4cd4-a475-f8b579a13cde'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5cb0ca2-6875-436d-b4bc-bb5229e5556f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is BrightHire and how is it used?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5cb0ca2-6875-436d-b4bc-bb5229e5556f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4c510582-e0b1-49c6-a871-629017f29186'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I access my OktaWell account?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4c510582-e0b1-49c6-a871-629017f29186'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bab5f058-d9cd-411a-8c64-850169ce3362'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta India''s stance on sexual harassment?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bab5f058-d9cd-411a-8c64-850169ce3362'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'beed3dd5-710b-447d-92a4-bff826627f1f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which countries are employees prohibited from working in due to export control restrictions?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'beed3dd5-710b-447d-92a4-bff826627f1f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af5238a0-c5f4-4824-8a4e-21a947aac9c2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I am a new hire. When must international employees complete their benefits enrollment? / When must I complete my benefits enrollment?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af5238a0-c5f4-4824-8a4e-21a947aac9c2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4e0a3d3f-bbad-4f75-a06d-48c745ac0dd5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in Allianz healthcare as a new hire in Singapore?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4e0a3d3f-bbad-4f75-a06d-48c745ac0dd5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db5936d0-89fb-449f-9096-175f755319ac'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I increase my GMC base coverage?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db5936d0-89fb-449f-9096-175f755319ac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8345760c-6f05-4022-90f4-6836ae897797'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much vacation time can I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8345760c-6f05-4022-90f4-6836ae897797'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '21c5861d-ae90-4177-94f7-1bf5daaa4d9f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does taking pregnancy disability leave reduce or exhaust my available CFRA leave balance?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '21c5861d-ae90-4177-94f7-1bf5daaa4d9f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bb52c59e-64a6-461e-9a77-e8aedd16bcd3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What disciplinary penalties can the employer impose in Poland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bb52c59e-64a6-461e-9a77-e8aedd16bcd3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '002ccb98-6e87-497a-b78c-0e631405b823'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What public transit options are near the SF office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '002ccb98-6e87-497a-b78c-0e631405b823'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8684bb61-41c9-4929-bbb5-0e05fe5c5f4e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the shift differential premium percentage for U.S. non-exempt employees on a night shift?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8684bb61-41c9-4929-bbb5-0e05fe5c5f4e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '33b1bd9c-2203-4f65-8b02-73479f82d231'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the consequence for failing to comply with the Car Allowance Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '33b1bd9c-2203-4f65-8b02-73479f82d231'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a1d02ef6-c1ee-4f31-97b2-d7e285b99669'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What resources are available for the Bengaluru Office community?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a1d02ef6-c1ee-4f31-97b2-d7e285b99669'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7665f8e5-b14c-4265-8af5-5c523be1994f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Bengaluru office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7665f8e5-b14c-4265-8af5-5c523be1994f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8ec7434-541b-44c2-afb8-8cea52b46e8c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should happen if a meeting participant does not consent to being recorded?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8ec7434-541b-44c2-afb8-8cea52b46e8c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '38ba3f72-b62d-4f72-8fa8-a22689b73801'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many vacation days do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '38ba3f72-b62d-4f72-8fa8-a22689b73801'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b81af9c-8f25-4f62-886b-f7b115cfb48f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I access Okta''s New York City office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b81af9c-8f25-4f62-886b-f7b115cfb48f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3b870735-f6bb-426f-a32e-68f2229d9818'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is responsible for setting my individual shift schedule?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3b870735-f6bb-426f-a32e-68f2229d9818'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '33bc6c94-aca0-4d89-ab6a-645878301ccf'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'If my spouse and I are both eligible Okta employees, do we each receive OktaWell reimbursements?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '33bc6c94-aca0-4d89-ab6a-645878301ccf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '17e1214c-802b-4a8f-bb48-5ad3eba39f35'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of a Non-Exempt employee at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '17e1214c-802b-4a8f-bb48-5ad3eba39f35'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93fdca92-17be-4829-a7d5-940d726dbcf8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I submit the Mid-Year Check-In after the conversation as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93fdca92-17be-4829-a7d5-940d726dbcf8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '640fad8a-f6af-4667-a61e-8befb774689d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What if my employee is on leave during the Mid-Year Check-In cycle?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '640fad8a-f6af-4667-a61e-8befb774689d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cd3d6fbf-4893-49d2-84e1-9792fc02e9b9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I go to find out about detailed coverage regarding prescription drugs under my Blue Shield medical plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cd3d6fbf-4893-49d2-84e1-9792fc02e9b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c12096ee-1d01-4165-8319-a926ac843636'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What healthcare plan does Okta provide in Ireland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c12096ee-1d01-4165-8319-a926ac843636'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0cb97d9d-0806-467c-b29f-d1459baaa375'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I entitled to basic salary during periods when work is not performed?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0cb97d9d-0806-467c-b29f-d1459baaa375'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f9518048-a502-42c2-8738-26d15c826c40'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can I run better career conversations with my teams as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f9518048-a502-42c2-8738-26d15c826c40'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7136f978-caa2-48a3-958e-6b2e307c48af'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I know if I’m eligible to elect an HSA?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7136f978-caa2-48a3-958e-6b2e307c48af'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '35506692-a329-4533-9722-db9f5b950ab2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need to be enrolled in Oktas medical plan to be eligible for the Carrot program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '35506692-a329-4533-9722-db9f5b950ab2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8dc5fced-85c1-4989-8710-d93b575cdd23'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does my medical insurance cover me if I have a medical emergency out of the country?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8dc5fced-85c1-4989-8710-d93b575cdd23'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0b743be2-2459-47da-9a07-4c556fd17207'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta have an official dress code?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0b743be2-2459-47da-9a07-4c556fd17207'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'decd5dc6-ff32-423c-b723-c2f3e4ae32dd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Sydney office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'decd5dc6-ff32-423c-b723-c2f3e4ae32dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8afac951-2483-404b-9b16-a691ee253cd5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the shift differential premium percentage for U.S. non-exempt employees on a swing shift?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8afac951-2483-404b-9b16-a691ee253cd5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7bbce6cb-fc86-4035-ad18-ada028c091e2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the QuAS supplementary healthcare fund for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7bbce6cb-fc86-4035-ad18-ada028c091e2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2245fdf1-fd82-4632-ab88-2581a15ff2c0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which countries can access payslips through Workday or ADP?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2245fdf1-fd82-4632-ab88-2581a15ff2c0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8d9d8421-c691-46ae-a35e-9b23996ddc6d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I submit an expense for reimbursement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8d9d8421-c691-46ae-a35e-9b23996ddc6d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '096fd87b-c83f-45bc-93fa-173f45d9a339'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the reimbursement cutoff time for each quarter?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '096fd87b-c83f-45bc-93fa-173f45d9a339'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '75501887-e406-4692-ba4b-a707873ae238'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the guidelines for booking meeting rooms in SF?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '75501887-e406-4692-ba4b-a707873ae238'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ce0616b8-2b07-4436-a30e-38b3ed027f8d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I am a new hire. What are my essential HR and payroll tasks?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ce0616b8-2b07-4436-a30e-38b3ed027f8d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a52dad3-17a8-4fe3-8041-833b0dd45151'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta coordinate parental leave pay with local statutory leave laws?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a52dad3-17a8-4fe3-8041-833b0dd45151'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '566655c9-456f-48ee-8f96-0e8017d82f67'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is The Galleri test through Grail?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '566655c9-456f-48ee-8f96-0e8017d82f67'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6019867a-3061-4a79-8acb-0133073cacc8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What healthcare coverage does Okta provide for me in the United Kingdom?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6019867a-3061-4a79-8acb-0133073cacc8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ce5f8f8a-20d2-4596-a891-14bf82e474c8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does the UK AXA PMI plan cover chronic or long-term illnesses?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ce5f8f8a-20d2-4596-a891-14bf82e474c8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7176abd5-60fa-4f47-ab3d-4b4a2169b3ae'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much does Okta contribute to the pension plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7176abd5-60fa-4f47-ab3d-4b4a2169b3ae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c15e4305-4516-49cc-9e6b-be918015929d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What healthcare provider does Okta use for my country?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c15e4305-4516-49cc-9e6b-be918015929d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1e1e897a-82eb-4736-8b52-74175f0700c4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What exact medical certification details must my healthcare provider submit to approve my PDL?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1e1e897a-82eb-4736-8b52-74175f0700c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1e0c1524-b541-468b-8fd6-3f198e1dc94b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I update my pronouns in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1e0c1524-b541-468b-8fd6-3f198e1dc94b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9aa5901c-b4ab-4d4e-b616-c4d23313535f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I received a People Portal notification but I''m not sure what action is needed. What do I do?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9aa5901c-b4ab-4d4e-b616-c4d23313535f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4cf0ba70-5160-4fda-a9c7-c61cc774b67f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'N/A','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4cf0ba70-5160-4fda-a9c7-c61cc774b67f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b573bfe1-4e9c-490b-821e-e0bebcb996c0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does the sexual harassment policy apply when I am traveling on business or at work functions outside the office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b573bfe1-4e9c-490b-821e-e0bebcb996c0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6954c03f-d086-476b-bb0d-e4e7d3418976'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I be reimbursed for healthcare-related expenses under OktaWell?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6954c03f-d086-476b-bb0d-e4e7d3418976'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99594f5a-b2cf-4f3a-aa36-6b1c5ae69f29'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if my expense is denied on the last day of the quarter?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99594f5a-b2cf-4f3a-aa36-6b1c5ae69f29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '965aae73-e54c-4916-a5c3-1d9f8bdc219b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long do I have to complete mandatory compliance training as a new hire?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '965aae73-e54c-4916-a5c3-1d9f8bdc219b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6deae98a-7ce9-4c7e-8057-6605f2658818'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who should employees report workplace violence to under the 2023 policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6deae98a-7ce9-4c7e-8057-6605f2658818'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '525eb1d9-dea7-477b-ae17-af0475b749bc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to my car allowance if I am on paid leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '525eb1d9-dea7-477b-ae17-af0475b749bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '038df729-e5d5-46df-827b-ab9e252dc4ee'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I allowed to repair office equipment if it breaks down?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '038df729-e5d5-46df-827b-ab9e252dc4ee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1e9c35a0-3b76-448b-a50e-2341c23ea280'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is the Global Parental Leave Policy gender-neutral?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1e9c35a0-3b76-448b-a50e-2341c23ea280'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6a9c313d-0405-4988-961a-1d1300b65f8d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s policy on revoking an approved I-140 when an employee departs?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6a9c313d-0405-4988-961a-1d1300b65f8d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ef22139f-0a40-4f53-9800-3789c2a72e76'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I book hotels near the Bengaluru office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ef22139f-0a40-4f53-9800-3789c2a72e76'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '54d265bd-b7aa-460b-955b-ae5afbb57675'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is a workplace accommodation and who is eligible?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '54d265bd-b7aa-460b-955b-ae5afbb57675'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd81bd07c-5ede-4407-8810-3c62cdfa902a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can employees record meetings with personal devices?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd81bd07c-5ede-4407-8810-3c62cdfa902a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff3f6c02-ede8-4e0a-a3ff-46a83b6f7c38'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What must be done with AI-generated content before sharing it externally?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff3f6c02-ede8-4e0a-a3ff-46a83b6f7c38'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1308f2b9-fa29-47a2-af33-fd3820865ca9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the probation period for new Japan employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1308f2b9-fa29-47a2-af33-fd3820865ca9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8962ca4f-abdb-4b83-964e-b4e6d1fc143a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Melbourne office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8962ca4f-abdb-4b83-964e-b4e6d1fc143a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd2dbd478-0d3c-4b80-a677-66d332eb6daa'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I raise a concern at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd2dbd478-0d3c-4b80-a677-66d332eb6daa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db296c17-e267-40f4-8bde-6cf95951abf3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the retention period for Personnel Files after employment terminates?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db296c17-e267-40f4-8bde-6cf95951abf3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b55b6cf1-815d-4f56-8e0e-388a156cc6e2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who does the Okta Intern Policy apply to?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b55b6cf1-815d-4f56-8e0e-388a156cc6e2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8b880163-0d9f-43fb-be9b-b6899fa7070d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can a person who files a fake or malicious harassment report be subjected to disciplinary action?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8b880163-0d9f-43fb-be9b-b6899fa7070d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8e04f459-b672-422f-a3de-b91f1bfccca7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta''s equity program work for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8e04f459-b672-422f-a3de-b91f1bfccca7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '928f3494-ab05-4653-9d2b-e4deec05698a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is eligible for The Galleri Test through Grail?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '928f3494-ab05-4653-9d2b-e4deec05698a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '86f43514-1651-4b2a-b092-093d170c70c4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is covered under the Okta HIV/AIDS Workplace Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '86f43514-1651-4b2a-b092-093d170c70c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b4c86606-e76e-498c-b0e9-9bead05d6d3b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What type of receipt is required for reimbursement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b4c86606-e76e-498c-b0e9-9bead05d6d3b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c53ee84e-7333-4a44-8fa9-244533ec1448'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What protected categories does Okta''s EEO Policy cover?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c53ee84e-7333-4a44-8fa9-244533ec1448'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '05436f8f-38ca-4866-affe-34d33a1ca5ad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much should I contribute towards my HSA','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '05436f8f-38ca-4866-affe-34d33a1ca5ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bd66ab0a-2e9b-46f5-bd99-eaa05ab09435'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I track my candidate referrals?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bd66ab0a-2e9b-46f5-bd99-eaa05ab09435'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a280c698-7cb6-4ea2-816c-945e40b06b8d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much military family leave does Illinois provide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a280c698-7cb6-4ea2-816c-945e40b06b8d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0fdbd2a3-df83-473c-8a89-1c0ec648f196'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many paid Personal Days do Canada employees receive per year?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0fdbd2a3-df83-473c-8a89-1c0ec648f196'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74d10515-7546-47a0-9f89-cb4d670dfed2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How often must emergency response drills be conducted at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74d10515-7546-47a0-9f89-cb4d670dfed2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7082a6fb-9e4a-4d98-ba81-5c2cad4d5b82'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if I fail to comply with health and safety rules?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7082a6fb-9e4a-4d98-ba81-5c2cad4d5b82'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '06863460-4782-4a23-a2c7-bfffbc748979'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s 401k match?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '06863460-4782-4a23-a2c7-bfffbc748979'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11c2af29-266c-4bba-9aee-8512356fd951'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can my employment be terminated due to a workforce reduction while I am actively on protected parental leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11c2af29-266c-4bba-9aee-8512356fd951'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a8ababda-41d6-4aea-83e8-8388a196999e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is prohibited under the Drug and Alcohol Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a8ababda-41d6-4aea-83e8-8388a196999e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc84fc97-1c4c-4c6b-a491-703d8b0553ea'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can employees pledge Company securities as collateral for a loan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc84fc97-1c4c-4c6b-a491-703d8b0553ea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'abe7f90f-49a8-4cad-8dd4-98a0c8012754'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What health coverage does Okta provide for me in Switzerland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'abe7f90f-49a8-4cad-8dd4-98a0c8012754'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b139d739-5434-4308-9d0e-5d25a6020931'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What life cover does Okta provide for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b139d739-5434-4308-9d0e-5d25a6020931'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf2a6c83-e5c4-4282-9bb4-843e3b6e8dd6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What sales-specific requirements exist for internal transfers?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf2a6c83-e5c4-4282-9bb4-843e3b6e8dd6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1bd6c58-3bd9-4496-b999-1267340708af'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much military family leave is available in Washington State?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1bd6c58-3bd9-4496-b999-1267340708af'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '92bd7b90-b810-4f9a-b1d3-51c2f43baa46'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I handle performance issues with my team as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '92bd7b90-b810-4f9a-b1d3-51c2f43baa46'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8393182e-061f-403a-be69-34d006c6208c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What development programs does Okta offer me as a manager?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8393182e-061f-403a-be69-34d006c6208c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '25e29c38-0f35-4839-98a6-48056eaec79a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Dublin office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '25e29c38-0f35-4839-98a6-48056eaec79a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3af04dae-6df9-421c-9e01-fe269e900325'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What must visitors do before entering an Okta office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3af04dae-6df9-421c-9e01-fe269e900325'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd7b6df35-3055-49ee-9382-53d15be4f504'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I need event catering in SF.','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd7b6df35-3055-49ee-9382-53d15be4f504'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8207db76-dca0-47da-bb88-0f14358d5381'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What benefits do I receive as a KMC contractor in the Philippines?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8207db76-dca0-47da-bb88-0f14358d5381'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf5c9364-5c33-45e4-a89b-2ae3fa98505d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who owns Okta''s records?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf5c9364-5c33-45e4-a89b-2ae3fa98505d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7824d9fd-1c7c-4eee-94ee-37a4c297edfe'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of failing to comply with the Open Source Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7824d9fd-1c7c-4eee-94ee-37a4c297edfe'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e428133f-f33b-47cb-897f-00a4dbf8d30b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What disability benefits are available in Switzerland?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e428133f-f33b-47cb-897f-00a4dbf8d30b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b0a6b5b5-52ea-4b90-9d43-0fd31c564591'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does the Ireland pension contribution schedule look like over time?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b0a6b5b5-52ea-4b90-9d43-0fd31c564591'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bcd1c521-ec76-4094-85d3-49d058c95709'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Melbourne office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bcd1c521-ec76-4094-85d3-49d058c95709'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '59779773-3baf-411e-9581-1eca362836ee'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Gem used for in recruiting?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '59779773-3baf-411e-9581-1eca362836ee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '714778a3-a62d-4eff-9959-e7a9c18182fd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is required before posting photos of coworkers on social media?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '714778a3-a62d-4eff-9959-e7a9c18182fd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '00715018-3c7a-4b85-81d0-8974968a743f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should an accommodation request related to the in-office policy be submitted?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '00715018-3c7a-4b85-81d0-8974968a743f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1fc1ee80-8902-4f6f-a8d7-d3b2fa0c2b00'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are dependents covered under the UK health plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1fc1ee80-8902-4f6f-a8d7-d3b2fa0c2b00'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a831e22-ec66-41f8-a8dc-e79553b73bf8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I complete my compliance training?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a831e22-ec66-41f8-a8dc-e79553b73bf8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e6c95fbc-8865-4ee5-bd85-0546afc415c3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are France employees obligated to respond to professional communications during rest periods?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e6c95fbc-8865-4ee5-bd85-0546afc415c3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '550f8d1c-5ec5-4783-a4db-08b94934a111'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What healthcare does Okta provide for me in Spain?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '550f8d1c-5ec5-4783-a4db-08b94934a111'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '36d9b09d-da3c-40d1-b3e4-a2359e3360bb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is eligible for Okta''s Global Parental Leave Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '36d9b09d-da3c-40d1-b3e4-a2359e3360bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6ae92ad1-c02a-4d3b-849f-4588b2a7ae66'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Within how long must a UK disciplinary appeal be submitted?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6ae92ad1-c02a-4d3b-849f-4588b2a7ae66'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '08126cd6-1488-425d-bb3d-d0d8fef140df'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should employees avoid disclosing on social media about Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '08126cd6-1488-425d-bb3d-d0d8fef140df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a476616a-2647-4950-9a7b-8d5ab7779dae'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long can a direct manager approve a temporary work-from-home arrangement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a476616a-2647-4950-9a7b-8d5ab7779dae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '65f5b279-7bf9-48dd-aa8d-0d3f56ead76c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need to book all business travel through Navan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '65f5b279-7bf9-48dd-aa8d-0d3f56ead76c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '587c8e80-c664-4cc9-9c6d-4e9c5f282180'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I cancel or correct an approved time-off request?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '587c8e80-c664-4cc9-9c6d-4e9c5f282180'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '509a54bf-9f78-4dae-ab61-05cd12519250'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Argentina observe Okta''s global Wellbeing Week?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '509a54bf-9f78-4dae-ab61-05cd12519250'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b4f80cdd-cc9d-4dd3-b16c-da4ce8d09669'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does the Netherlands pension plan cover in terms of survivor benefits?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b4f80cdd-cc9d-4dd3-b16c-da4ce8d09669'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4d0794c6-f1b9-409e-9a27-688bcd56d014'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the Washington D.C. office guide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4d0794c6-f1b9-409e-9a27-688bcd56d014'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fce694ea-bb3b-4829-a231-cd9d87798a70'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need to make up an in-office day if it falls on a holiday or PTO?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fce694ea-bb3b-4829-a231-cd9d87798a70'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd7bd8641-015f-4845-9182-c1c015076776'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences for personnel who violate the Export Controls Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd7bd8641-015f-4845-9182-c1c015076776'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b4c33eef-c917-4f04-ae60-a658d0ed9b6b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I convert a contractor to a full-time employee?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b4c33eef-c917-4f04-ae60-a658d0ed9b6b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2535194e-688c-4b3d-998a-6572878f6944'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Bellevue office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2535194e-688c-4b3d-998a-6572878f6944'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8f6c7149-ea8f-4e3a-b364-9e2c91ca2db2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who administers Okta’s HSA?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8f6c7149-ea8f-4e3a-b364-9e2c91ca2db2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f81de86a-160e-457d-9550-49f69467375f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is responsible for managing the Okta HIV/AIDS Workplace Program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f81de86a-160e-457d-9550-49f69467375f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '609020bf-0713-49d3-b86a-db74a8167987'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Women@Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '609020bf-0713-49d3-b86a-db74a8167987'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1c14ff37-3014-42ab-bfa2-0959c70c96bd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the marriage leave entitlement for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1c14ff37-3014-42ab-bfa2-0959c70c96bd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e12a0762-5f27-46d8-b2af-b4d0b4e63364'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the retention period for Corporate Governance records?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e12a0762-5f27-46d8-b2af-b4d0b4e63364'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '305900fe-653c-4894-92cb-3f0e09e1910c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What data can be input into an approved AI Tool?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '305900fe-653c-4894-92cb-3f0e09e1910c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b97a91b9-2c90-4339-9fa3-05087802b085'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Tokyo office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b97a91b9-2c90-4339-9fa3-05087802b085'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2cd98def-086f-4daa-8eb9-aaed7242474f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What HMO plan does Okta provide for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2cd98def-086f-4daa-8eb9-aaed7242474f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0785df61-1d03-48dc-b7f5-859723787af3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is accountable for AI tool usage and its outcomes?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0785df61-1d03-48dc-b7f5-859723787af3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7759218d-8606-4f0d-9521-a92d573b8a29'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is retaliation permitted against employees who report complaints in good faith to the Audit Committee?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7759218d-8606-4f0d-9521-a92d573b8a29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff240a2c-6898-4f1e-9a78-b3329b447fa5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta contribute to pension savings for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff240a2c-6898-4f1e-9a78-b3329b447fa5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3ff54f1b-7d39-4e10-a576-9b454f793482'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is FMLA/CFRA leave paid?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3ff54f1b-7d39-4e10-a576-9b454f793482'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '01e88a78-9869-4099-a19e-e108c12e2415'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many paid bereavement days are provided for an immediate family member?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '01e88a78-9869-4099-a19e-e108c12e2415'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c2476cf8-9414-42c7-9ea8-b536b570e0ae'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does the Employee Relations and Compliance team investigate?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c2476cf8-9414-42c7-9ea8-b536b570e0ae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4fc91daf-a186-4f5c-87a0-bbaaf39ae3e8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is responsible for Okta''s health and safety program governance?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4fc91daf-a186-4f5c-87a0-bbaaf39ae3e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5a937358-c8fa-466c-906e-af3bf40ccdb3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What events qualify for a mid-year benefits change in Puerto Rico?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5a937358-c8fa-466c-906e-af3bf40ccdb3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c63c7343-96fa-41f3-a047-1e86ec0f8c50'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What sickness benefit do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c63c7343-96fa-41f3-a047-1e86ec0f8c50'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd8fc826b-9acf-4f2c-8a53-dcad25ffb996'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many paid sick days do Canada employees get per year?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd8fc826b-9acf-4f2c-8a53-dcad25ffb996'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4ce5105d-3bc2-4aab-82dd-ae90804cd00f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can employees report ethics concerns under the Code of Conduct?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4ce5105d-3bc2-4aab-82dd-ae90804cd00f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b7b29211-ea08-464d-905a-590be45d2222'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long is paid maternity leave in India?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b7b29211-ea08-464d-905a-590be45d2222'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8bff222e-be60-4a57-81fb-3ce64d2611c1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I view my time-off requests in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8bff222e-be60-4a57-81fb-3ce64d2611c1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '850d88de-fb2e-4056-b0fb-bdd3e4e8e171'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should an employee do if a participant objects to the use of AI meeting features?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '850d88de-fb2e-4056-b0fb-bdd3e4e8e171'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '191f5267-c4b1-44e4-9337-225c52ef86e3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there a minimum percentage to enroll in 401k for Okta to match?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '191f5267-c4b1-44e4-9337-225c52ef86e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '846ce8e4-524f-427b-9b90-184664b37a90'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the standard working hours and days in South Korea?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '846ce8e4-524f-427b-9b90-184664b37a90'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7c4a4d8b-0adc-4d7c-a0bd-e7ddcdea5358'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What financial wellness resources is available to me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7c4a4d8b-0adc-4d7c-a0bd-e7ddcdea5358'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7acd3c3c-6868-426a-a162-ac8d4051379f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What protections exist if I report sexual harassment or testify as a witness?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7acd3c3c-6868-426a-a162-ac8d4051379f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7488109d-e07e-42df-ae77-48f7d816cbd8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does a permanent domestic relocation change an employee''s compensation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7488109d-e07e-42df-ae77-48f7d816cbd8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '13e1ca01-edb1-451c-b169-0ba302bb12ad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are there session limits for RethinkCare?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '13e1ca01-edb1-451c-b169-0ba302bb12ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5232e338-f1c8-42b6-b976-c472773dd161'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens to my pay and status if my jury duty or witness service exceeds 10 days?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5232e338-f1c8-42b6-b976-c472773dd161'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ac8a8cd1-a9e3-4fb2-b71f-92de0da44398'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if multiple employees submit a referral for the same candidate?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ac8a8cd1-a9e3-4fb2-b71f-92de0da44398'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '274c60bb-2a21-4af1-a622-4c448181598d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When am I eligible for my next quarterly reimbursement after using my full amount?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '274c60bb-2a21-4af1-a622-4c448181598d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1f2b488-3a7f-4922-a406-4ee2cfa702e5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What healthcare allowance do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1f2b488-3a7f-4922-a406-4ee2cfa702e5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1dcab7aa-7d18-41de-8487-1f91b8e0c7d7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I apply for an internal role if I''m on a Performance Improvement Plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1dcab7aa-7d18-41de-8487-1f91b8e0c7d7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab2ef52e-0a95-49c8-94a2-1b5ea003439f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are U.S. and Canada interns eligible for a housing stipend?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab2ef52e-0a95-49c8-94a2-1b5ea003439f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f6036327-e6fb-4050-a826-9dc57ea1b313'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s Clean Desk Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f6036327-e6fb-4050-a826-9dc57ea1b313'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'de21572f-2c04-4084-8c05-aba7595b30fb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in the Medibank health plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'de21572f-2c04-4084-8c05-aba7595b30fb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bed3dd26-6d4e-4fa9-aa45-d4b8dc28ff16'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Toronto office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bed3dd26-6d4e-4fa9-aa45-d4b8dc28ff16'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '19c92fb8-d823-4d27-9c21-456f42fc5fa0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if I attempt to return to work without submitting a medical clearance certification?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '19c92fb8-d823-4d27-9c21-456f42fc5fa0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81a2edb3-8503-4d62-8f92-6edd6d3df49e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Why does my net bank transfer differ from the gross basic remuneration listed in my employment agreement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81a2edb3-8503-4d62-8f92-6edd6d3df49e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '80440d20-a146-46c3-b691-8365bd76ae2e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What amenities are available at Okta''s San Francisco, California office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '80440d20-a146-46c3-b691-8365bd76ae2e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ef4a7ab-909f-4fdb-893b-b54827e8bd3a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are employees responsible for regarding time tracking on warrior shifts?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ef4a7ab-909f-4fdb-893b-b54827e8bd3a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '845a19f4-ac43-41b2-8007-402b228b60bf'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I prepare for safe business travel at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '845a19f4-ac43-41b2-8007-402b228b60bf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '90167ef0-d72c-475e-9b94-90b52320f7ff'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who owns source code developed by Okta employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '90167ef0-d72c-475e-9b94-90b52320f7ff'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b63ce29e-7324-4bea-af29-0449c58f74ef'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is a QLE?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b63ce29e-7324-4bea-af29-0449c58f74ef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5888211-e954-44ae-8c5b-aa606980a0c0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When do I vest in the Okta pension plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5888211-e954-44ae-8c5b-aa606980a0c0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e434dc89-e4f8-47b0-afc7-26901b385695'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can US Flexible PTO be used instead of giving notice upon resignation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e434dc89-e4f8-47b0-afc7-26901b385695'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07eee2d1-1270-4b14-980e-882e42ba32f9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the New York office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07eee2d1-1270-4b14-980e-882e42ba32f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be618dc0-793a-4c2a-afd0-20fc943f58e8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I access my mandatory compliance training courses?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be618dc0-793a-4c2a-afd0-20fc943f58e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db794378-010f-4f4f-bf3e-7b06c7e91f6d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of failing to comply with export control laws?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db794378-010f-4f4f-bf3e-7b06c7e91f6d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '60d4e799-f248-4607-81e7-5cc817cbaeef'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What trips are ineligible for mileage reimbursement claims?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '60d4e799-f248-4607-81e7-5cc817cbaeef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2fe8ed8c-ae40-43bd-a1cf-e2eafc10cac6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I verify my income for a mortgage or loan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2fe8ed8c-ae40-43bd-a1cf-e2eafc10cac6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93bf16cb-d188-4b1b-9838-f95897ca8e37'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What special restrictions apply to Production Personnel on social media?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93bf16cb-d188-4b1b-9838-f95897ca8e37'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cd483eed-3e1c-43be-b6cd-98b2b5e89cc4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is DC Emancipation Day leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cd483eed-3e1c-43be-b6cd-98b2b5e89cc4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '879d8bbe-412b-4cfe-b2e1-054eddcea966'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are Argentina vacation days paid out upon termination?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '879d8bbe-412b-4cfe-b2e1-054eddcea966'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '864dfe82-406e-4a9d-8099-780d09f9e516'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where should suspected improper payments by business partners be reported?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '864dfe82-406e-4a9d-8099-780d09f9e516'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e31a06d-a000-4170-ac5b-2af7841ce10e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What information is shared with LearnLux','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e31a06d-a000-4170-ac5b-2af7841ce10e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '776cf3e5-6766-48a6-bf45-d97122260dab'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How long is a candidate referral considered valid?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '776cf3e5-6766-48a6-bf45-d97122260dab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c519b10b-e426-451d-a181-7f5146b7a2b2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is eligible to make a flexible working request in the UK?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c519b10b-e426-451d-a181-7f5146b7a2b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7adefc9c-ac01-4aad-96d5-9ef9f6fcdd02'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are my commute options besides driving to the SF office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7adefc9c-ac01-4aad-96d5-9ef9f6fcdd02'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8189de0a-ed72-4a1c-8dd6-d0309efea017'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I update my home address in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8189de0a-ed72-4a1c-8dd6-d0309efea017'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '26b3fbb1-bf0a-4eaf-800d-50494f090841'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the goals of Okta''s Health and Safety Program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '26b3fbb1-bf0a-4eaf-800d-50494f090841'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2ece2c92-5916-4b9f-8028-8c83bcebbc50'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many sick leave days do India employees get per year?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2ece2c92-5916-4b9f-8028-8c83bcebbc50'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6e355fed-a79b-4d4e-bb9d-b88a25d0cb1f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I attempt to extinguish a fire in the office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6e355fed-a79b-4d4e-bb9d-b88a25d0cb1f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f4164024-645a-4501-90c0-a159641002fe'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s Social Media policy for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f4164024-645a-4501-90c0-a159641002fe'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '16ea4e6b-283f-4618-800f-f7ed80af9f2d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who qualifies as a dependent for dependent visa sponsorship?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '16ea4e6b-283f-4618-800f-f7ed80af9f2d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e76cd2c2-836c-4f8d-b3f7-d2ebdcef1ff9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is a warrior shift filled if no employees volunteer?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e76cd2c2-836c-4f8d-b3f7-d2ebdcef1ff9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '662e90a2-80e9-46b8-b752-cd8f10873344'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I request an employee badge for an Okta office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '662e90a2-80e9-46b8-b752-cd8f10873344'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'afac5b94-bb24-471b-ad41-2e5687a70069'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is my quarterly reimbursement limit for OktaWell?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'afac5b94-bb24-471b-ad41-2e5687a70069'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2ae08031-2e11-4e9f-bc29-a13ef2670c94'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I covered by travel insurance for international business trips?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2ae08031-2e11-4e9f-bc29-a13ef2670c94'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cb2c563c-e70b-45e8-abbd-598bd5396ba6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is a Legal Hold?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cb2c563c-e70b-45e8-abbd-598bd5396ba6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6a385ebf-a86b-4290-b831-47f2a615214b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What must employees do regarding export-controlled source code?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6a385ebf-a86b-4290-b831-47f2a615214b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '897c88e3-e01d-4a64-a142-698895656d68'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does my intern referral get priority status?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '897c88e3-e01d-4a64-a142-698895656d68'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1b4c3ce4-385d-4869-ae21-68bb05356633'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should employees report an imminent threat of workplace violence?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1b4c3ce4-385d-4869-ae21-68bb05356633'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '249f5d18-1474-40cd-ae3b-f7024708f55f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What support does Okta offer to victims of workplace violence?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '249f5d18-1474-40cd-ae3b-f7024708f55f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2629e72d-4fa5-4609-b902-76760a5de27b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I access my medical ID card after enrolling in benefits?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2629e72d-4fa5-4609-b902-76760a5de27b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dbc4c2b9-382d-43fa-9150-118ce9714ec4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the discretionary compensation increase limit for promotions in India?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dbc4c2b9-382d-43fa-9150-118ce9714ec4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8988d8ed-b62c-44e8-a3cf-ccb2ee6ea48b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the global new hire start dates for FY27?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8988d8ed-b62c-44e8-a3cf-ccb2ee6ea48b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '830ce902-4303-4ec6-ba6f-372f932bdbe6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta cover airfare and hotel costs for onboarding?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '830ce902-4303-4ec6-ba6f-372f932bdbe6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e59dd4cb-5acc-4e08-99ac-0a1c7d01226c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Neurodiversity ERG?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e59dd4cb-5acc-4e08-99ac-0a1c7d01226c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1cee9045-c7d3-47cd-8c0d-5ab5a40c42b5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are Okta''s guidelines on personal views and speech?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1cee9045-c7d3-47cd-8c0d-5ab5a40c42b5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '35668b61-b314-4868-9205-6c18b4d8a5b0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How often must health and safety training be provided to employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '35668b61-b314-4868-9205-6c18b4d8a5b0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd8f009d6-b288-47ce-8adf-193e4333bdea'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the maximum internship length in the U.S.?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd8f009d6-b288-47ce-8adf-193e4333bdea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '04cdc6b8-0416-41f1-a27d-db32f528fc33'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I prohibited from exceeding 376 overtime hours in a single calendar year?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '04cdc6b8-0416-41f1-a27d-db32f528fc33'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6ee9499f-6e9c-4d53-a97f-fd4dd2309016'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I am looking for advice on how much to contribute to my 401(k). Where can I go to learn more?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6ee9499f-6e9c-4d53-a97f-fd4dd2309016'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1dad643-d396-4d3e-9006-6acf1122a0c4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are dependents covered under the Ireland health plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1dad643-d396-4d3e-9006-6acf1122a0c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2565e311-e865-4372-a825-dde80e693ef9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I make changes to AXA PMI coverage?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2565e311-e865-4372-a825-dde80e693ef9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9fe4ef7-335c-4aeb-91de-c1e74f9e7947'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the Munich office guide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9fe4ef7-335c-4aeb-91de-c1e74f9e7947'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b48044f0-6019-4bd8-80c2-897b6c76d5ff'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What types of caregiver leave does Okta support?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b48044f0-6019-4bd8-80c2-897b6c76d5ff'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1f6ed728-b456-4165-be25-f5567c70138d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When must an employee disclose an arrest to Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1f6ed728-b456-4165-be25-f5567c70138d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c64659d4-ba4a-4b21-97a9-553c56d9162d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How should a conflict of interest be disclosed at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c64659d4-ba4a-4b21-97a9-553c56d9162d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e32696d8-6e8a-43bd-a312-c727a2233e29'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of "Workplace violence" under the WVPP?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e32696d8-6e8a-43bd-a312-c727a2233e29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77b6a7c9-f58a-46ad-bddf-9ffd1ca048de'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are legitimate business reasons for recording a meeting?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77b6a7c9-f58a-46ad-bddf-9ffd1ca048de'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '13011768-a02c-47cf-8cd4-34b3dbe63c85'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When does Argentina vacation entitlement expire?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '13011768-a02c-47cf-8cd4-34b3dbe63c85'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a2e455e-331c-4229-b4a5-79611ba33739'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does emergency care fall under the Okta supplemental healthcare plan in Sweden?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a2e455e-331c-4229-b4a5-79611ba33739'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '359a07dc-d1ba-4e30-a887-c4fb3ae1415a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the vision and dental outpatient reimbursement cap in Belgium?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '359a07dc-d1ba-4e30-a887-c4fb3ae1415a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ffb6daa8-462f-4f83-8b1a-4e119fcc0bc2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s Employee Referral Program and how do I submit a referral?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ffb6daa8-462f-4f83-8b1a-4e119fcc0bc2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a123de18-f341-4fbc-8963-69512078d674'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Dublin office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a123de18-f341-4fbc-8963-69512078d674'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cab210b8-a33f-4671-9f3d-384d84f3a184'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'To what aspects of employment does the EEO Policy apply?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cab210b8-a33f-4671-9f3d-384d84f3a184'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '183bb5e4-cb4e-4221-b0df-3a34420b4e58'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Exploring Management Program?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '183bb5e4-cb4e-4221-b0df-3a34420b4e58'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ebb70981-1ac0-4988-a10b-99f088b56f51'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What must an employee do before using any AI Tool at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ebb70981-1ac0-4988-a10b-99f088b56f51'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0cef9dc-297d-45b7-91f9-b9528581b293'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is included as part of in-person onboarding?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0cef9dc-297d-45b7-91f9-b9528581b293'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2b33b6ad-a121-4a3e-b760-b2699c7b6a4a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I update my personal information in Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2b33b6ad-a121-4a3e-b760-b2699c7b6a4a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dce054b8-a269-4b89-b492-123ec3ff255d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When does TOIL expire?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dce054b8-a269-4b89-b492-123ec3ff255d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '598b70a5-5ba3-4d42-a43f-5214b62e57a0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Toronto office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '598b70a5-5ba3-4d42-a43f-5214b62e57a0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3a6a6f1f-2e4a-43b6-8210-f5e3bb46e880'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can I track the status of my reimbursement?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3a6a6f1f-2e4a-43b6-8210-f5e3bb46e880'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be3e6b9d-cf4e-4d1b-98e8-bfbf03490890'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I invite external guests, visitors, or vendors to the SF office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be3e6b9d-cf4e-4d1b-98e8-bfbf03490890'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e75d9c7b-acae-4bc8-82de-da287ba80cc9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are cash and gift cards permitted as GEH?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e75d9c7b-acae-4bc8-82de-da287ba80cc9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '632e9c40-f97b-49e4-bde8-1ce97991749a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can a France employee be disciplined for not using work tools outside regular hours?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '632e9c40-f97b-49e4-bde8-1ce97991749a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5bbc79e9-f76b-45f3-ae35-ef96eb79bfb3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the deductible for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5bbc79e9-f76b-45f3-ae35-ef96eb79bfb3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'edd6290b-f312-416a-88d0-e2757e9fa5d9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much notice must be given before requesting Australia long-service leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'edd6290b-f312-416a-88d0-e2757e9fa5d9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab37319f-4f70-45a8-8dc3-70dc3adcfe2e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is adult entertainment ever permitted as GEH?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab37319f-4f70-45a8-8dc3-70dc3adcfe2e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7d577f4b-f4ea-4a84-b572-cec8c0095139'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When can Okta Covered Persons trade Company securities?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7d577f4b-f4ea-4a84-b572-cec8c0095139'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b6115a99-a8e0-41d7-89df-f979713658ae'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the address of Okta''s Bellevue office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b6115a99-a8e0-41d7-89df-f979713658ae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8250edeb-fe40-4be9-a599-408d38718206'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I submit future-dated claims?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8250edeb-fe40-4be9-a599-408d38718206'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dee5e3c0-14d2-458c-995e-b38fac9c034e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where is the San Francisco headquarters located?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dee5e3c0-14d2-458c-995e-b38fac9c034e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af7297a4-1121-4002-b578-d31b90996cf0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where is the Bengaluru office located?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af7297a4-1121-4002-b578-d31b90996cf0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5ec307bc-62a1-446f-bb8b-ec0f09969520'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I book a meeting room in an Okta office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5ec307bc-62a1-446f-bb8b-ec0f09969520'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4001801f-8b7d-4988-a552-d0f65c7d43ea'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are spouses and children covered under Japan''s private medical plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4001801f-8b7d-4988-a552-d0f65c7d43ea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f143b15f-f124-46d2-a46c-f0de13bf1d53'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What must all code include before release under the Open Source Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f143b15f-f124-46d2-a46c-f0de13bf1d53'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a5b56e67-5bff-4c66-894b-8370b1b66964'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many paid days of family and domestic violence leave are Australian employees entitled to?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a5b56e67-5bff-4c66-894b-8370b1b66964'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '15c8a6bc-40f9-4f10-9648-c59fdcea77c7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if an employee fails to self-report an arrest?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '15c8a6bc-40f9-4f10-9648-c59fdcea77c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '16c18cff-0f5d-4df8-8ce4-48c9a97c9669'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What resources are available for the SF Office community?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '16c18cff-0f5d-4df8-8ce4-48c9a97c9669'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '925435cf-59ed-4a52-8fa8-3d636badc764'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the annual GEH cap for a Government Official?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '925435cf-59ed-4a52-8fa8-3d636badc764'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6550bf53-6678-4583-a541-ec015e098bb7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does the Lux Med plan cover for I?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6550bf53-6678-4583-a541-ec015e098bb7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc04f50f-972f-4a14-9561-11ba59b8e1f1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the healthcare spending account for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc04f50f-972f-4a14-9561-11ba59b8e1f1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9c54229-cbf9-486a-b688-d8337f2c88b1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where must all business travel transportation and lodging be booked?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9c54229-cbf9-486a-b688-d8337f2c88b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1dadf6e-3e5a-457a-854d-8805a01ec68b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is required before starting employment regarding confidential information?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1dadf6e-3e5a-457a-854d-8805a01ec68b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2aff1143-3378-4d4a-8782-b342a6ad6356'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What must employees do with records when they leave Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2aff1143-3378-4d4a-8782-b342a6ad6356'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c6da649b-d6fe-42dc-924e-be2356d4d299'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the purpose of export control laws and economic sanctions?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c6da649b-d6fe-42dc-924e-be2356d4d299'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '09556961-99f1-46af-8161-201655e2ea14'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What key principles apply to all external GEH?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '09556961-99f1-46af-8161-201655e2ea14'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e04c167c-3ba3-466d-9201-578bc31d2706'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What prohibited activities constitute "tipping" under the Insider Trading Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e04c167c-3ba3-466d-9201-578bc31d2706'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7a7f6743-6d4b-41f6-808d-e8a9655a0975'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can employees report workplace violence concerns per the WVPP?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7a7f6743-6d4b-41f6-808d-e8a9655a0975'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8c1f34fa-9875-4c45-a14d-f277a232576f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I submit a sexual harassment complaint?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8c1f34fa-9875-4c45-a14d-f277a232576f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ac53a55d-b066-411e-8d3e-7e04723fcdf2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How are bonuses determined for Japan employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ac53a55d-b066-411e-8d3e-7e04723fcdf2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b0db938-6fc1-4aa0-81fd-58dcff186be9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is Benepass?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b0db938-6fc1-4aa0-81fd-58dcff186be9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a2975357-1860-4f95-8c47-e2ead4e36b2a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of falsifying a time card?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a2975357-1860-4f95-8c47-e2ead4e36b2a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5afbf658-a1fd-447b-af7c-3cc6c97c498c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of failing to comply with the GEH Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5afbf658-a1fd-447b-af7c-3cc6c97c498c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1702953c-ead6-4f2b-8f1a-5ccecfdba15b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need to be actively employed on the bonus payment date to receive my bonus?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1702953c-ead6-4f2b-8f1a-5ccecfdba15b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '816781a2-af2f-45a8-8750-ca4b76b6cc86'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I am a new hire. What are my essential tasks?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '816781a2-af2f-45a8-8750-ca4b76b6cc86'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc50932a-2983-4c95-83ed-d2ef395d242b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the steps for resigning from Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc50932a-2983-4c95-83ed-d2ef395d242b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6ca6a75d-7421-48d5-9ecf-5a9e9312282f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Singapore office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6ca6a75d-7421-48d5-9ecf-5a9e9312282f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2c66cd2a-7822-44dd-89be-62f6a258f592'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does the UK Grievance Procedure apply to all employees regardless of length of service?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2c66cd2a-7822-44dd-89be-62f6a258f592'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '611d40b0-ff7f-4102-98ba-635f05e1b36c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the consequences of violating the Okta Partner Code of Conduct?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '611d40b0-ff7f-4102-98ba-635f05e1b36c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '28fcb48c-4a65-418f-b0a0-f4b7089dd240'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the EMEA Career Growth & Development resource for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '28fcb48c-4a65-418f-b0a0-f4b7089dd240'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3a6d5738-abda-4539-9116-ff608d7cfd8a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is the car allowance intended to cover the full cost of a vehicle?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3a6d5738-abda-4539-9116-ff608d7cfd8a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b2246ff5-3714-4e73-af3c-e68ba5a02dcb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s pension contribution for I?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b2246ff5-3714-4e73-af3c-e68ba5a02dcb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '12506679-9f2f-4fb0-892f-dbfc7a0cd206'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is covered under Okta''s India GMC plan?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '12506679-9f2f-4fb0-892f-dbfc7a0cd206'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '840f71cd-810d-423e-81db-374888c07ec8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is an HSA, and what is it used for?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '840f71cd-810d-423e-81db-374888c07ec8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8065f060-8cc2-40c6-8cd6-b5b8e1275540'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much advance notice must a Japan employee give before resigning?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8065f060-8cc2-40c6-8cd6-b5b8e1275540'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8946ea96-6b63-486f-a69d-7bb80c5c176e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta offer mobile phone and internet reimbursement to me in South Korea?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8946ea96-6b63-486f-a69d-7bb80c5c176e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '55c7f348-ce90-46de-82a1-b1364ce9e294'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I request a workplace accommodation?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '55c7f348-ce90-46de-82a1-b1364ce9e294'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d0c7364-b228-4f2e-bec0-6e2c1d60da6c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does the Records Management Policy apply to records on personal devices?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d0c7364-b228-4f2e-bec0-6e2c1d60da6c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '30395366-e45d-4de1-a486-3b61e3aba7db'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can Okta source code be stored in personal repositories or computer systems?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '30395366-e45d-4de1-a486-3b61e3aba7db'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '24e897ce-f817-451b-afa5-a73bc2ad4ebc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is designated as the Compliance Officer for Audit Committee purposes?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '24e897ce-f817-451b-afa5-a73bc2ad4ebc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d152339-8e57-44e4-a82b-a7818beca082'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What process does Okta follow for ADA accommodation requests?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d152339-8e57-44e4-a82b-a7818beca082'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'efb48f84-2215-48b3-9841-3d9925f1141c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is the currency of the referral bonus determined?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'efb48f84-2215-48b3-9841-3d9925f1141c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '634182b1-3d5c-4e73-b4af-7f2dcd46ecc3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta ban the consumption of alcohol in its offices?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '634182b1-3d5c-4e73-b4af-7f2dcd46ecc3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2f4907f0-be9f-42dd-bfc8-256fa3aca3a7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s equal opportunity policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2f4907f0-be9f-42dd-bfc8-256fa3aca3a7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7231d9db-1789-4d08-b707-dd71ce310e9a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are employees'' health and safety reporting responsibilities?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7231d9db-1789-4d08-b707-dd71ce310e9a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '28e527b8-f267-456e-bb41-78af377a7b8f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What health insurance provider covers Puerto Rico?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '28e527b8-f267-456e-bb41-78af377a7b8f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f1576d09-617c-405b-ac03-3d8334544158'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is a Shift Differential Premium?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f1576d09-617c-405b-ac03-3d8334544158'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8bae84f3-b710-4e3d-ba68-0243d2339a90'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What parental leave is available in Uruguay?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8bae84f3-b710-4e3d-ba68-0243d2339a90'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '00bc64f9-eae4-44d3-a266-9f97719c7179'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What life insurance does Okta provide for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '00bc64f9-eae4-44d3-a266-9f97719c7179'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff9f9363-fb05-4db3-b583-34f3d3f5990e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the Paris office guide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff9f9363-fb05-4db3-b583-34f3d3f5990e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bb4b0ef4-8f64-4c42-8775-27df781b8ee2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the Amsterdam office guide?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bb4b0ef4-8f64-4c42-8775-27df781b8ee2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ef7870ab-db4f-40d6-b67e-da115dacaecd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What business travel accident coverage do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ef7870ab-db4f-40d6-b67e-da115dacaecd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '25e2fd82-2f0f-485c-81fa-349a04cf63ee'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of Reasonable Commuting Distance?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '25e2fd82-2f0f-485c-81fa-349a04cf63ee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '416ddf9d-cde4-4557-a453-e65b47ca9c9b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Why was Box deactivated at Okta?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '416ddf9d-cde4-4557-a453-e65b47ca9c9b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0a23c15e-d402-4b2f-9203-c582992d8add'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta cover the full cost of health insurance premiums in Israel?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0a23c15e-d402-4b2f-9203-c582992d8add'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0df7a80e-9190-49df-8984-f6dbf7882f9b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Germany pension auto-enrollment work?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0df7a80e-9190-49df-8984-f6dbf7882f9b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1f5b517f-fec3-4a5b-9b92-22759b9484bf'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is an Oktaversary and how is it recognized?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1f5b517f-fec3-4a5b-9b92-22759b9484bf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ee66a824-ca0e-4f79-9d16-4ea5154ef185'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta define a candidate referral?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ee66a824-ca0e-4f79-9d16-4ea5154ef185'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5ad0e7d4-34be-498c-8e23-8ec4070b2fad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who is the key contact for the Amsterdam office?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5ad0e7d4-34be-498c-8e23-8ec4070b2fad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0dcf5cf1-34a5-4952-8340-0c3e43fb3795'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the definition of "Overconsumption" under the Drug and Alcohol Policy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0dcf5cf1-34a5-4952-8340-0c3e43fb3795'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6b7946e1-c150-47f2-a87a-9dffda285efd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who does Okta''s Immigration Policy apply to?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6b7946e1-c150-47f2-a87a-9dffda285efd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab2e4556-f5d0-411f-87e9-e1a9d68c2517'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should an employee do if they unexpectedly receive GEH they cannot refuse?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab2e4556-f5d0-411f-87e9-e1a9d68c2517'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9bcc9a36-23dc-47aa-a859-a65313c7c28f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if an employee''s position is eliminated during parental leave?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9bcc9a36-23dc-47aa-a859-a65313c7c28f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '84b58057-59fd-4bc0-a0cf-952313f4c071'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the probation period for new South Korea employees?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '84b58057-59fd-4bc0-a0cf-952313f4c071'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5730a48b-92c6-48e4-9737-6ea2048d22ad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the overtime and holiday work premium rate in South Korea?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5730a48b-92c6-48e4-9737-6ea2048d22ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0833146b-5f84-4b95-833e-4e8a9fe656ab'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta recognize cultural observances?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0833146b-5f84-4b95-833e-4e8a9fe656ab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5d7dab2-8e0b-4291-b9bc-796f3b34e917'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the rules for managing KMC staffing workers?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5d7dab2-8e0b-4291-b9bc-796f3b34e917'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1fcd1e04-e68d-484a-8d34-cb49c01d7e2a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much sick time do I receive?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1fcd1e04-e68d-484a-8d34-cb49c01d7e2a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f4a6aaef-e782-4466-917d-0431dfb5e3d3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does life insurance work work for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f4a6aaef-e782-4466-917d-0431dfb5e3d3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b617d443-5380-4c1e-9446-49034f01a729'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the purpose of the Compensation Policy for Internal Job Transfers?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b617d443-5380-4c1e-9446-49034f01a729'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a3e42d70-ee7b-4bfa-88eb-0fbacf592857'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta offer telemedicine for me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a3e42d70-ee7b-4bfa-88eb-0fbacf592857'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '083568e8-b000-4a1b-be7e-5acc47778b09'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the People Portal and how is it different from Workday?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '083568e8-b000-4a1b-be7e-5acc47778b09'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6af46d76-0ebb-41e8-8eb7-1e05616c014e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the compensation ceiling for all other lateral moves?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6af46d76-0ebb-41e8-8eb7-1e05616c014e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '92ad0e31-3eb9-4bbf-aeea-e9de4e9ad49e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Job architecture vs. career development','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '92ad0e31-3eb9-4bbf-aeea-e9de4e9ad49e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '984a177f-2ec7-4e5a-84f3-58dda23b22dd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the Buddy Program and what should I expect from my buddy?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '984a177f-2ec7-4e5a-84f3-58dda23b22dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0e6cc67f-cad1-447e-86d2-334450f63087'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who provides healthcare to me?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0e6cc67f-cad1-447e-86d2-334450f63087'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0caa3c13-5426-4545-8140-a9f38d3cc566'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'AI tools and usage policy','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0caa3c13-5426-4545-8140-a9f38d3cc566'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e09144a9-335b-435b-a248-2515bbb398a1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'ESPP and RSU stock plans','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e09144a9-335b-435b-a248-2515bbb398a1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2f518426-7395-4def-913b-4d4fda546dfe'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'HSA and FSA','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2f518426-7395-4def-913b-4d4fda546dfe'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e70a40b6-b8ef-4aad-85dc-cc0291ed051b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Okta core values and vision','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e70a40b6-b8ef-4aad-85dc-cc0291ed051b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '62a4635a-378c-400e-bd54-32b766bb5f2d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'PTO and leave policies','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '62a4635a-378c-400e-bd54-32b766bb5f2d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6110c4be-5223-4264-beb3-dfbdf4f87876'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'benefits enrollment and eligibility','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6110c4be-5223-4264-beb3-dfbdf4f87876'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cd1a6c1d-e90b-4f57-b529-197cca67c1c9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'business travel policy','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cd1a6c1d-e90b-4f57-b529-197cca67c1c9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ed96574e-b0ec-4ad0-98ef-911873c14c1f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'car allowance','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ed96574e-b0ec-4ad0-98ef-911873c14c1f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '96217ad9-71ec-43d2-8ac1-489ef8f74ba3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'code of conduct and ethics','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '96217ad9-71ec-43d2-8ac1-489ef8f74ba3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1cfe0019-6032-4798-80b7-9850714cee41'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'compensation and pay','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1cfe0019-6032-4798-80b7-9850714cee41'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'afc1733a-1355-4ff6-b2cd-927486b3905b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'contractor and intern policies','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'afc1733a-1355-4ff6-b2cd-927486b3905b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5eb8195-37f4-49ff-bffa-54b9fc2d85d5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'data security and source code policy','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5eb8195-37f4-49ff-bffa-54b9fc2d85d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a519112a-828c-4f58-93c0-c503a4ddd3bb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'disciplinary and grievance procedures','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a519112a-828c-4f58-93c0-c503a4ddd3bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '595baea9-49e6-4b53-b360-02772fa17f43'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'drug and alcohol policy','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '595baea9-49e6-4b53-b360-02772fa17f43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '071397ac-61c4-46eb-b854-1a7badfb8a0b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'employee onboarding','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '071397ac-61c4-46eb-b854-1a7badfb8a0b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dbeefccb-0aeb-43da-a688-151a45b55cdc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'employee resource groups','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dbeefccb-0aeb-43da-a688-151a45b55cdc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1525f64-d52e-4195-95c1-f7deda625f65'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'employment status and termination','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1525f64-d52e-4195-95c1-f7deda625f65'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7a5be537-355b-4e43-bec3-91203640fd6d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'export controls and trade compliance','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7a5be537-355b-4e43-bec3-91203640fd6d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cd95d2ec-7a87-4d3b-ac8a-0e0f5a1b1539'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'financial wellness and OktaWell','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cd95d2ec-7a87-4d3b-ac8a-0e0f5a1b1539'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '910d7534-069c-4715-9b33-df2b2c02a551'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'flexible work arrangements','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '910d7534-069c-4715-9b33-df2b2c02a551'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '481183cf-848a-40dc-8d73-99e666b687e6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'general HR policy and compliance','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '481183cf-848a-40dc-8d73-99e666b687e6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7dfc1972-0a78-467e-a796-4ee14a313cf6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'harassment and discrimination','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7dfc1972-0a78-467e-a796-4ee14a313cf6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ef3aa7f1-479c-4575-8d87-76ebce66901d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'healthcare and medical coverage','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ef3aa7f1-479c-4575-8d87-76ebce66901d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1aa21786-2180-4f39-9714-fb0db990ac03'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'immigration and visa sponsorship','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1aa21786-2180-4f39-9714-fb0db990ac03'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2daee56e-0e18-400f-865f-b180a549883a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'in-office and hybrid work policy','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2daee56e-0e18-400f-865f-b180a549883a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc4080c3-12b1-4aef-9bd2-e5a8cdae8de9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'internal mobility and career growth','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc4080c3-12b1-4aef-9bd2-e5a8cdae8de9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a0c80fa-5f1c-41e6-88d2-a21b2ff573ca'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'international mobility and relocation','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a0c80fa-5f1c-41e6-88d2-a21b2ff573ca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fa3dbd9f-a5a8-44ab-bdd7-1d7ca963abe2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'life insurance and disability','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fa3dbd9f-a5a8-44ab-bdd7-1d7ca963abe2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e73cba89-a70e-4e18-8609-8a2b020deca3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'meeting recording and privacy policy','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e73cba89-a70e-4e18-8609-8a2b020deca3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f9899eac-55f6-4ce0-a517-9e743c8a8757'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'mental health and wellbeing','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f9899eac-55f6-4ce0-a517-9e743c8a8757'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db37e0dd-5be1-4d0b-a8ef-74ffb5542896'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'office locations and amenities','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db37e0dd-5be1-4d0b-a8ef-74ffb5542896'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '546015a0-7cc2-415d-899e-ea2aa9a209c9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'parental and family leave','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '546015a0-7cc2-415d-899e-ea2aa9a209c9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7a29dc48-bdb4-4424-a5ea-17d5b093e535'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'performance management and goals','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7a29dc48-bdb4-4424-a5ea-17d5b093e535'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ea9d39d-55f3-42e5-8620-133b6ee77558'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'recognition and rewards','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ea9d39d-55f3-42e5-8620-133b6ee77558'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4d609477-dd88-4486-83dd-3233ea0c38f9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'records management and data retention','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4d609477-dd88-4486-83dd-3233ea0c38f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a092b7e-6110-4480-9dda-f5c6560cf618'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'recruiting and referrals','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a092b7e-6110-4480-9dda-f5c6560cf618'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bc67f595-dff3-4ccb-a095-89ce09d1bb1b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'retirement and 401k','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bc67f595-dff3-4ccb-a095-89ce09d1bb1b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1f0567c-69fc-44c2-baf9-20dee19cb2d4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'shift scheduling and overtime','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1f0567c-69fc-44c2-baf9-20dee19cb2d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '06895402-e68e-406a-8e30-f985927983f8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'social media policy','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '06895402-e68e-406a-8e30-f985927983f8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c52510a3-279a-4097-ba38-bee5c7cacd1b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'workday and hr systems','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c52510a3-279a-4097-ba38-bee5c7cacd1b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da0d90c4-9ec5-44cf-8fec-e7ac04d3560d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'workplace accommodations','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da0d90c4-9ec5-44cf-8fec-e7ac04d3560d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43a1d6ba-87b5-421f-a2e7-1aedb78ef879'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'workplace safety and violence prevention','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43a1d6ba-87b5-421f-a2e7-1aedb78ef879'::uuid);

-- ── skill_utterance: Expensepert (edafeffa-d4b1-4ba9-a0ef-490011b05688) ─────

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11db5d0a-5813-4feb-a0b4-f20c14f03c2a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'should you purchase refundable airplane tickets or non-refundable airplane tickets?','utterance'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11db5d0a-5813-4feb-a0b4-f20c14f03c2a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b0f4e626-7fad-43eb-9b38-0046d0d2f0cd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'travel tickets','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b0f4e626-7fad-43eb-9b38-0046d0d2f0cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b453721d-8646-491d-8510-5ddd23a1b21e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'flight tickets','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b453721d-8646-491d-8510-5ddd23a1b21e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bfb21c09-38e5-44f2-a9fe-9d38a6c1eb24'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'refundable tickets','topic'::public."utterance_type_enum",'2026-08-06 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-06 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bfb21c09-38e5-44f2-a9fe-9d38a6c1eb24'::uuid);
