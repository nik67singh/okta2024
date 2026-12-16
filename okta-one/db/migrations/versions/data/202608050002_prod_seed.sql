-- ── skill_utterance: Expensepert (edafeffa-d4b1-4ba9-a0ef-490011b05688) ─────

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f5960eaf-b707-48da-b220-b34a18b3b62f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are the deadlines for submitting my expenses?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f5960eaf-b707-48da-b220-b34a18b3b62f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07a5d058-f894-483e-85b6-c5b078450486'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is a valid business purpose and what should I include in the "Memo" field on my expense report in Workday?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07a5d058-f894-483e-85b6-c5b078450486'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fae01e65-6581-49e7-8529-c4ed4948fc27'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When am I required to provide a receipt for my expenses?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fae01e65-6581-49e7-8529-c4ed4948fc27'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'afd546b3-1635-4c07-9a1d-e38de45eb9ee'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What makes a receipt "valid" for reimbursement?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'afd546b3-1635-4c07-9a1d-e38de45eb9ee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '513cbf2c-04ec-47be-b7c8-324f57b98150'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What details must be present on receipts?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '513cbf2c-04ec-47be-b7c8-324f57b98150'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d88596d-0858-4245-9f8e-ba9d5362e36d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What documentation do I need if I lose a receipt?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d88596d-0858-4245-9f8e-ba9d5362e36d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3280b588-e3c9-4148-afdf-6cb4410771ec'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When traveling internationally, what currency should be selected on my expense report?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3280b588-e3c9-4148-afdf-6cb4410771ec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3189db9b-8676-40d7-8fc7-fe9f06dbc586'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Am I required to obtain a Corporate Travel Card?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3189db9b-8676-40d7-8fc7-fe9f06dbc586'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf911737-406c-47e6-82fe-297e61683283'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What should I use my Corporate Travel Card for?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf911737-406c-47e6-82fe-297e61683283'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3ccd2b32-2bce-4b79-a25c-17acfe316509'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is prohibited on my Corporate Travel Card?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3ccd2b32-2bce-4b79-a25c-17acfe316509'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8ebdbd3-8244-4ada-b9f7-b900f1599c1b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if my Corporate Travel Card transactions are submitted late?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8ebdbd3-8244-4ada-b9f7-b900f1599c1b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc632fec-fc17-4477-99dc-9b12c6c66fb8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What should I do if I accidentally used my Corporate Travel Card for a personal charge?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc632fec-fc17-4477-99dc-9b12c6c66fb8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '80237ef4-2519-4c06-81f0-ee4cb6802112'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are the consequences of having personal charges on my Corporate Travel Card?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '80237ef4-2519-4c06-81f0-ee4cb6802112'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '73726398-4f89-49b8-a098-e24bb771b88a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How should I handle a late fee on my Corporate Travel Card?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '73726398-4f89-49b8-a098-e24bb771b88a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95e5d07d-10d8-4d90-bc94-ecd73ab99637'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How should I handle the annual fee that appears on my Corporate Travel Card in Workday?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95e5d07d-10d8-4d90-bc94-ecd73ab99637'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bd694fc3-baf6-4de2-8445-7e5e65990a7e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the required booking method for business travel?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bd694fc3-baf6-4de2-8445-7e5e65990a7e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ada37270-4a65-4dc1-bb73-c9096c45f854'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the approved cabin class for air travel?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ada37270-4a65-4dc1-bb73-c9096c45f854'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '88b74380-a189-40fc-852a-ba5034037308'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is in-flight Wi-Fi an allowable expense?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '88b74380-a189-40fc-852a-ba5034037308'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a14642ea-0543-4a07-83e8-cb6f7a1e0abd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What documentation is required for hotel lodging reimbursement?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a14642ea-0543-4a07-83e8-cb6f7a1e0abd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8874bacf-e350-4832-96d7-bb666f8f0f78'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are travel meals reimbursable, and what is the guidance?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8874bacf-e350-4832-96d7-bb666f8f0f78'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd30d3a7a-029b-4828-8ada-6e31cf0e3bd2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense ground transportation and parking?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd30d3a7a-029b-4828-8ada-6e31cf0e3bd2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fe30688f-d5f5-42ed-91ad-ac067b4c19c7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are the spending limits for business meals?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fe30688f-d5f5-42ed-91ad-ac067b4c19c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4037be82-da90-4ea5-aee2-4eb789e2e7ef'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What information must I provide for meal and entertainment expenses?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4037be82-da90-4ea5-aee2-4eb789e2e7ef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3ae86b83-67ff-4bba-a7c7-24e6f1a91ca8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the maximum allowable tip?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3ae86b83-67ff-4bba-a7c7-24e6f1a91ca8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9feacbe4-17de-49d6-8a7b-bb8dca7ec0b7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How does getting a corporate device impact my mobile and internet reimbursement?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9feacbe4-17de-49d6-8a7b-bb8dca7ec0b7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8125534-4469-449e-8dd6-b55acb47ce77'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are the documentation requirements for mobile and internet reimbursement?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8125534-4469-449e-8dd6-b55acb47ce77'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '72364c18-d710-4903-9208-89a327a75f6d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Am I eligible to expense mobile and internet costs while on leave?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '72364c18-d710-4903-9208-89a327a75f6d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'deaacb76-5c09-4d67-be8a-90b78688dbab'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are International mobile charges reimbursable if they exceed the normal limit?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'deaacb76-5c09-4d67-be8a-90b78688dbab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5896cd89-cd30-471b-a38d-4919dce05a65'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How should I purchase software for work purposes?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5896cd89-cd30-471b-a38d-4919dce05a65'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '10271f0d-8393-4e52-b65d-f2bc96dceeae'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Where can I find information on country-specific expense reimbursements?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '10271f0d-8393-4e52-b65d-f2bc96dceeae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6c2e0052-32c6-4001-bf60-cab66f5c0943'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'If I use my personal mobile device, what is the maximum amount I can expense each month for phone and internet services?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6c2e0052-32c6-4001-bf60-cab66f5c0943'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '04dd1dbc-f6ae-42f6-8e66-59be7647e593'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Who is eligible for WFH equipment reimbursement and what is the limit?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '04dd1dbc-f6ae-42f6-8e66-59be7647e593'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6a865257-895d-4c81-b663-bced28d6a7cd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What items are non-reimbursable under the WFH policy?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6a865257-895d-4c81-b663-bced28d6a7cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'edb738ca-cb28-4ec6-9884-1c3bc85e7c23'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How can I recognize a colleague or peer while adhering to company policy?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'edb738ca-cb28-4ec6-9884-1c3bc85e7c23'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4d4b8779-e6ff-429d-b77f-a6deb63ba5e6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What items are permissible for condolence/bereavement reimbursement for an employee?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4d4b8779-e6ff-429d-b77f-a6deb63ba5e6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '920ec872-f1d0-48c0-8454-4785d45933aa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the policy for expensing giveaways for internal events?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '920ec872-f1d0-48c0-8454-4785d45933aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3c727169-7663-4a98-aef6-34033e8c03d0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What items are excluded from employee reimbursement?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3c727169-7663-4a98-aef6-34033e8c03d0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '61229bc4-7e2a-4cf5-854b-f03661a96fb1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the policy for anniversary gifts for direct reports?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '61229bc4-7e2a-4cf5-854b-f03661a96fb1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '54c9511d-ad73-477b-a559-7335a751a1a5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense gifts for customers, prospects, or partners?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '54c9511d-ad73-477b-a559-7335a751a1a5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1a249aea-356c-47f3-8021-1226f8907368'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are the policies regarding meal delivery gift cards for virtual meetings?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1a249aea-356c-47f3-8021-1226f8907368'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '396705f9-8381-45af-9b0d-c31c2bf69044'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are there different receipt requirements for Okta Federal employees?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '396705f9-8381-45af-9b0d-c31c2bf69044'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '413a3883-50f9-4d78-b15b-acc76e805a28'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Does Okta''s Travel & Expense Policy apply to Okta Federal employees?','utterance'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '413a3883-50f9-4d78-b15b-acc76e805a28'::uuid);

-- ── skill_utterance topics: Expensepert (edafeffa-d4b1-4ba9-a0ef-490011b05688) ─
-- 40 net-new topics verified clean against live DB.

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3af8d3c5-dc10-4a7c-8514-11c3a2768406'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'business purpose memo','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3af8d3c5-dc10-4a7c-8514-11c3a2768406'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bf1cbcb9-9372-4b44-8578-5ac23ae0f2d3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'receipt submission threshold','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bf1cbcb9-9372-4b44-8578-5ac23ae0f2d3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b611e9c-de45-4c89-b903-fe0244859ca5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'valid receipt criteria','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b611e9c-de45-4c89-b903-fe0244859ca5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '207b85bb-e0d2-46dd-b362-4c9715ec4879'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'receipt required details','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '207b85bb-e0d2-46dd-b362-4c9715ec4879'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '51c9b01d-5507-42d0-b6ee-e2c6347cab3e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'lost receipt documentation','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '51c9b01d-5507-42d0-b6ee-e2c6347cab3e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93b3b39b-e9fa-4f60-83f9-c60f49cdcba1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'prohibited card charges','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93b3b39b-e9fa-4f60-83f9-c60f49cdcba1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7d538654-e681-49de-acc0-b3c1de3fbbc2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'late card submission','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7d538654-e681-49de-acc0-b3c1de3fbbc2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '18db5f08-4ca1-44c8-a4a6-e0a8d062ba4e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'personal charges repayment','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '18db5f08-4ca1-44c8-a4a6-e0a8d062ba4e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ecf164cf-3cd9-48ee-b519-379d24a4d378'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'personal charges consequences','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ecf164cf-3cd9-48ee-b519-379d24a4d378'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '936bb348-84cf-4532-850a-ff89649ac3ff'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'corporate card annual fee','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '936bb348-84cf-4532-850a-ff89649ac3ff'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b0d39669-f598-4cb2-aa36-6a12f5f3ea9b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'travel booking method','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b0d39669-f598-4cb2-aa36-6a12f5f3ea9b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2c16fa36-ba68-44fb-8b5b-13f1ef5fb93d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'air travel cabin class','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2c16fa36-ba68-44fb-8b5b-13f1ef5fb93d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b66a4609-bcfb-4ea3-8619-5e70a2ae9bdf'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'inflight wifi expense','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b66a4609-bcfb-4ea3-8619-5e70a2ae9bdf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5da1da9-deb6-4e8e-9ca1-3e9855d0d44c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'hotel lodging documentation','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5da1da9-deb6-4e8e-9ca1-3e9855d0d44c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5f6b3cb1-b4af-42e9-aa14-52755cb79a27'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'travel meal reimbursement','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5f6b3cb1-b4af-42e9-aa14-52755cb79a27'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '92550a74-1f5d-4065-9058-c960781583e3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'ground transportation parking','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '92550a74-1f5d-4065-9058-c960781583e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2633dd46-a438-4506-982e-e0934d977663'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'business meal spending limits','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2633dd46-a438-4506-982e-e0934d977663'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '790e7f28-12e8-4abc-be7c-f8fedf53cc4b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'meal entertainment attendees','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '790e7f28-12e8-4abc-be7c-f8fedf53cc4b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '20b5f8c7-9046-49a9-a18b-f1d6b0ae73e9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'gratuity tip policy','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '20b5f8c7-9046-49a9-a18b-f1d6b0ae73e9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5479eb32-076b-4be5-ab03-bf0e25c8b767'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'corporate device reimbursement impact','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5479eb32-076b-4be5-ab03-bf0e25c8b767'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7c229fdb-b967-4098-a0e0-febb8bb0a1f6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'mobile internet documentation','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7c229fdb-b967-4098-a0e0-febb8bb0a1f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a32790d8-9b95-45b3-a568-b83864ccc8bc'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'mobile reimbursement on leave','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a32790d8-9b95-45b3-a568-b83864ccc8bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a0f339b2-2e72-4183-ac68-68caf98896dc'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'international mobile charges','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a0f339b2-2e72-4183-ac68-68caf98896dc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4fd7d256-3818-468c-96ad-77bfe5b1cee5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'software purchase approval','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4fd7d256-3818-468c-96ad-77bfe5b1cee5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eb14a837-5623-4d37-9eda-1c65e5bcfa62'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'country specific reimbursements','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eb14a837-5623-4d37-9eda-1c65e5bcfa62'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0f64eb51-42bd-4074-b571-5e00f0ccfc6a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'personal mobile device limits','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0f64eb51-42bd-4074-b571-5e00f0ccfc6a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3547093f-fbb9-4355-95f0-42894855d87e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'WFH equipment reimbursement','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3547093f-fbb9-4355-95f0-42894855d87e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '16934e7b-15de-464e-b2cf-62b078273ee9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'WFH non-reimbursable items','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '16934e7b-15de-464e-b2cf-62b078273ee9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '896b93af-7c04-4080-b1b3-7557d3570d1a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'peer recognition policy','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '896b93af-7c04-4080-b1b3-7557d3570d1a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9f3b2a59-93e7-4b1c-89e8-3760b86e7fe1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'bereavement condolence gifts','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9f3b2a59-93e7-4b1c-89e8-3760b86e7fe1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a18f2460-a696-4993-a7e1-a3f1d8525daf'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'internal event giveaways','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a18f2460-a696-4993-a7e1-a3f1d8525daf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e9f68a8e-f643-4e89-be30-53aa3da945be'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'non-reimbursable expenses','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e9f68a8e-f643-4e89-be30-53aa3da945be'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '88ebf152-8433-4492-b495-42b87e428de3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'anniversary gifts policy','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '88ebf152-8433-4492-b495-42b87e428de3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db8ab22c-a3c9-4259-ba2b-8f64bd877fcb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'external customer gifts','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db8ab22c-a3c9-4259-ba2b-8f64bd877fcb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bb7ced22-ccca-4391-ba4d-ddd12c9b4b7b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'meal delivery gift cards','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bb7ced22-ccca-4391-ba4d-ddd12c9b4b7b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '58963993-bdb9-4d7e-9882-db90a76f4ee6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Okta Federal receipt requirements','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '58963993-bdb9-4d7e-9882-db90a76f4ee6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7af9885a-9565-4bb9-8d98-44ce0a0cc128'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Okta Federal policy applicability','topic'::public."utterance_type_enum",'2026-08-05 00:00:00.000000','alembic_migration_script','alembic_migration_script','2026-08-05 00:00:00.000000'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7af9885a-9565-4bb9-8d98-44ce0a0cc128'::uuid);
