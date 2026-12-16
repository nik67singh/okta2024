-- ── documentcollections ────────────────────────────────────────
INSERT INTO public.documentcollections (collection_id,collection_name,collection_description,status,is_deleted,last_modified_date,last_modified_user)
SELECT '0c3f6ee5-eb55-4bfe-bde4-e423ed075cbc'::uuid,'Collection for ask-bt',NULL,NULL,false,'2026-07-30 18:54:12.376651','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.documentcollections WHERE collection_id = '0c3f6ee5-eb55-4bfe-bde4-e423ed075cbc'::uuid);

INSERT INTO public.documentcollections (collection_id,collection_name,collection_description,status,is_deleted,last_modified_date,last_modified_user)
SELECT 'e494a854-3e9e-4ab5-8b38-427903e3823f'::uuid,'Collection for EXPENSE_BOT',NULL,NULL,false,'2026-07-30 18:54:16.621128','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.documentcollections WHERE collection_id = 'e494a854-3e9e-4ab5-8b38-427903e3823f'::uuid);

INSERT INTO public.documentcollections (collection_id,collection_name,collection_description,status,is_deleted,last_modified_date,last_modified_user)
SELECT '3fb238a3-06cd-4986-870e-00e4f2cd695e'::uuid,'Collection for POPS_BOT',NULL,NULL,false,'2026-07-30 18:54:19.729414','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.documentcollections WHERE collection_id = '3fb238a3-06cd-4986-870e-00e4f2cd695e'::uuid);


-- ── skill_category ──────────────────────────────────────────────
INSERT INTO public.skill_category (category_id,category_name,category_description,deleted_at,created_at,updated_at,created_by,last_updated_by,priority)
SELECT '50489915-676c-4dda-8138-614d1c546429'::uuid,'IT Support','Business Technology and IT support including password resets, software installations, VPN, network troubleshooting, hardware requests, and general helpdesk inquiries.',NULL,'2026-03-19 20:48:55.055399+05:30','2026-03-19 20:48:55.055399+05:30','alembic_migration_script','alembic_migration_script',NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill_category WHERE category_id = '50489915-676c-4dda-8138-614d1c546429'::uuid);

INSERT INTO public.skill_category (category_id,category_name,category_description,deleted_at,created_at,updated_at,created_by,last_updated_by,priority)
SELECT 'ab68560b-cce0-4e22-8671-1c7225a7855e'::uuid,'Finance','Finance and expense management including travel policies, reimbursement limits, per diem rates, expense report submission, receipts, and corporate spending guidelines.',NULL,'2026-03-19 20:48:58.549234+05:30','2026-03-19 20:48:58.549234+05:30','alembic_migration_script','alembic_migration_script',NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill_category WHERE category_id = 'ab68560b-cce0-4e22-8671-1c7225a7855e'::uuid);

INSERT INTO public.skill_category (category_id,category_name,category_description,deleted_at,created_at,updated_at,created_by,last_updated_by,priority)
SELECT '3501a9bb-253a-4e14-ac5e-909565affb66'::uuid,'General Info','General meta information about Okta One',NULL,'2026-06-02 19:38:11.449338+05:30','2026-06-02 19:38:11.449338+05:30','alembic_migration_script','alembic_migration_script',NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill_category WHERE category_id = '3501a9bb-253a-4e14-ac5e-909565affb66'::uuid);

INSERT INTO public.skill_category (category_id,category_name,category_description,deleted_at,created_at,updated_at,created_by,last_updated_by,priority)
SELECT '58679432-c4a7-442d-83bb-3a5bdec816b8'::uuid,'People','Human Resources and People Operations covering benefits enrollment, PTO and time off, payroll, performance management, onboarding, leave policies, and internal HR processes.',NULL,'2026-03-19 20:49:02.241305+05:30','2026-03-19 20:49:02.241305+05:30','alembic_migration_script','alembic_migration_script',6
WHERE NOT EXISTS (SELECT 1 FROM public.skill_category WHERE category_id = '58679432-c4a7-442d-83bb-3a5bdec816b8'::uuid);


-- ── skill ───────────────────────────────────────────────────────
INSERT INTO public.skill (skill_id,skill_name,skill_description,system_prompt_name,collection_id,is_fga,min_confidence,escalation_rule,guardrail_config,created_at,updated_at,embedding,created_by,last_updated_by,status,deleted_at,category_id,"version",allow_ask_user,collection_source)
SELECT '270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Kota','Handles IT support requests — password resets, software installations, VPN issues, network troubleshooting, device setup, MDM enrollment, application access, hardware requests — and IT policy questions including acceptable use of company devices, personal use of work laptops or phones, approved applications, software licensing, security and compliance policies, and device security requirements. In case of request to fetch any support ticket details, use this skill','ask-bt-system-prompt','0c3f6ee5-eb55-4bfe-bde4-e423ed075cbc'::uuid,false,0.7,'{"rules": [{"name": "physical_hardware_failure", "topics": ["physically damaged, broken, or non-functioning hardware (won''t power on, cracked or broken screen, liquid spill)", "a lost or stolen company device"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "2", "urgency": "2", "category": "Hardware"}}, {"name": "active_security_incident", "topics": ["a compromised, hacked, or breached account", "a suspicious or unrecognized login, phishing, or unauthorized access", "suspected malware, ransomware, or a virus on a device"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "1", "urgency": "1", "category": "Software"}}, {"name": "vendor_wide_outage", "topics": ["a suspected vendor-wide or platform-wide outage affecting many users (e.g. Salesforce, Slack, AWS, or Zoom is down or unreachable for everyone)"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "1", "urgency": "1", "category": "Network"}}, {"name": "access_or_role_design_decision", "topics": ["whether the employee should or shouldn''t have access to a specific system or resource", "why the employee cannot see or reach something — an access-entitlement or role-design question rather than a technical fault"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "3", "urgency": "3", "category": "Inquiry / Help"}}, {"name": "cross_system_provisioning", "topics": ["setting up all accounts and access for a new hire at once, or bulk cross-system provisioning across multiple systems"], "tool_id": "99b6d03b-10aa-408c-8d20-7a98529730b3", "injected_params": {"impact": "2", "urgency": "2", "category": "Software"}}]}','{"hitl_rules": [], "pii_policy": "allow", "blocked_topics": []}','2026-07-30 18:56:27.309634','2026-07-30 18:56:27.309634',NULL,'alembic_migration_script','alembic_migration_script','active',NULL,'50489915-676c-4dda-8138-614d1c546429'::uuid,1,true,NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill WHERE skill_id = '270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid);

INSERT INTO public.skill (skill_id,skill_name,skill_description,system_prompt_name,collection_id,is_fga,min_confidence,escalation_rule,guardrail_config,created_at,updated_at,embedding,created_by,last_updated_by,status,deleted_at,category_id,"version",allow_ask_user,collection_source)
SELECT 'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Expensepert','Assists employees with travel and expense related policy queries including reimbursement limits, travel policies, per diem rates, and expense report submission guidelines. Covers employee, vendor, and contractor expense policies.','expense-bot-system-prompt','e494a854-3e9e-4ab5-8b38-427903e3823f'::uuid,false,0.7,NULL,'{"hitl_rules": [], "pii_policy": "allow", "blocked_topics": []}','2026-07-30 18:56:31.644022','2026-07-30 18:56:31.644022',NULL,'alembic_migration_script','alembic_migration_script','active',NULL,'ab68560b-cce0-4e22-8671-1c7225a7855e'::uuid,1,true,NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill WHERE skill_id = 'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid);

INSERT INTO public.skill (skill_id,skill_name,skill_description,system_prompt_name,collection_id,is_fga,min_confidence,escalation_rule,guardrail_config,created_at,updated_at,embedding,created_by,last_updated_by,status,deleted_at,category_id,"version",allow_ask_user,collection_source)
SELECT '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'People Team Knowledge','Expert HR knowledge assistant supporting Okta employees with People Operations(POPS) and HR policy questions across: benefits (healthcare, financial,retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick leave, parental and other leaves of absence; payroll, tax, direct deposit, payslips, time & pay, equity/stock (or queries about the E*TRADE portal), commissions, compensation, salary/job range requests, one-time payments and spot awards; performance management, OARs, SMART goals, appraisals, employee relations, medical accommodations; onboarding, offboarding/involuntary exits, employee data changes (manager, location, job, promotions, transfers, hours, cost center); badge requests, office locations, amenities, meeting rooms, workplace requests; work arrangements, remote/hybrid policies, WFH exceptions, flexible work, home address changes, work location changes; international travel and duty of care, working from abroad, travel support letters and business visa letters; employment verification letters, legal name change, government/national ID, I-9 and right-to-work reverification, immigration/visa, conflict of interest disclosures; gifting policies and Oktappreciate (recognition, one-time and recurring points, Oktaversary, new hire swag); recruiting, employee referrals, recruiting coordination, contractor inquiries and data changes, new contractor requests; Okta University training and workshops, Okta Voice survey, HR reports and HR systems, knowledge article requests, personal data (PII) erasure; Workers Compensation; Okta Core values and Door 2 principles/strategy; and general employment policies.','pops-bot-system-prompt','3fb238a3-06cd-4986-870e-00e4f2cd695e'::uuid,false,0.7,NULL,'{"pii_policy": "allow", "blocked_topics": []}','2026-07-30 18:56:34.774467','2026-07-30 18:56:34.774467',NULL,'alembic_migration_script','alembic_migration_script','active',NULL,'58679432-c4a7-442d-83bb-3a5bdec816b8'::uuid,1,true,NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill WHERE skill_id = '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid);

INSERT INTO public.skill (skill_id,skill_name,skill_description,system_prompt_name,collection_id,is_fga,min_confidence,escalation_rule,guardrail_config,created_at,updated_at,embedding,created_by,last_updated_by,status,deleted_at,category_id,"version",allow_ask_user,collection_source)
SELECT '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'People Team Escalation','Expert HR knowledge assistant supporting Okta employees with People Operations(POPS) and HR policy questions across: benefits (healthcare, financial,retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick leave, parental and other leaves of absence; payroll, tax, direct deposit, payslips, time & pay, equity/stock (or queries about the E*TRADE portal), commissions, compensation, salary/job range requests, one-time payments and spot awards; performance management, OARs, SMART goals, appraisals, employee relations, medical accommodations; onboarding, offboarding/involuntary exits, employee data changes (manager, location, job, promotions, transfers, hours, cost center); badge requests, office locations, amenities, meeting rooms, workplace requests; work arrangements, remote/hybrid policies, WFH exceptions, flexible work, home address changes, work location changes; international travel and duty of care, working from abroad, travel support letters and business visa letters; employment verification letters, legal name change, government/national ID, I-9 and right-to-work reverification, immigration/visa, conflict of interest disclosures; gifting policies and Oktappreciate (recognition, one-time and recurring points, Oktaversary, new hire swag); recruiting, employee referrals, recruiting coordination, contractor inquiries and data changes, new contractor requests; Okta University training and workshops, Okta Voice survey, HR reports and HR systems, knowledge article requests, personal data (PII) erasure; Workers Compensation; Okta Core values and Door 2 principles/strategy; and general employment policies.','pops-bot-escalation-system-prompt','3fb238a3-06cd-4986-870e-00e4f2cd695e'::uuid,false,0.7,NULL,'{"pii_policy": "allow", "blocked_topics": []}','2026-07-30 18:56:38.298837','2026-07-30 18:56:38.298837',NULL,'alembic_migration_script','alembic_migration_script','active',NULL,'58679432-c4a7-442d-83bb-3a5bdec816b8'::uuid,1,true,NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill WHERE skill_id = '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid);

INSERT INTO public.skill (skill_id,skill_name,skill_description,system_prompt_name,collection_id,is_fga,min_confidence,escalation_rule,guardrail_config,created_at,updated_at,embedding,created_by,last_updated_by,status,deleted_at,category_id,"version",allow_ask_user,collection_source)
SELECT 'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Dex Info','Handles questions about the assistant (Okta One) itself — its identity, supported topics, current capabilities, and upcoming features on the roadmap.','okta-one-self-awareness-prompt',NULL,false,0.7,'{}','{"pii_policy": "allow", "blocked_topics": []}','2026-07-30 18:57:26.615453','2026-07-30 18:57:26.615453',NULL,'alembic_migration_script','alembic_migration_script','active',NULL,'3501a9bb-253a-4e14-ac5e-909565affb66'::uuid,1,true,NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill WHERE skill_id = 'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid);

INSERT INTO public.skill (skill_id,skill_name,skill_description,system_prompt_name,collection_id,is_fga,min_confidence,escalation_rule,guardrail_config,created_at,updated_at,embedding,created_by,last_updated_by,status,deleted_at,category_id,"version",allow_ask_user,collection_source)
SELECT '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'People Team ServiceNow','Looks up, tracks, and follows up on the caller''s EXISTING ServiceNow HR cases. Use to: check the status of an HR case the caller has already opened, list the caller''s open cases, add a follow-up comment to one of their cases, or retrieve case history. Also handles explicit requests such as "what''s the status of my case", "any update on my HR ticket", or "did HR respond to my case yet". Does NOT create new HR cases — new case creation for sensitive, disputed, or escalation-eligible matters (compensation disputes, ADA/accommodation requests, discrimination/harassment/misconduct complaints, whistleblower/ethics reports, benefits enrollment errors, medical claim denials, statutory-leave coordination, immigration, court-order legal name change, voluntary resignation, etc.) is handled by People Ops Escalation. Not for self-service Workday transactions (leave balance, time-off, preferred-name/title updates, verification letters) or for general policy/how-to questions.','pops-bot-servicenow-system-prompt',NULL,false,0.7,NULL,'{"pii_policy": "allow", "blocked_topics": []}','2026-02-26 17:59:16.107','2026-02-26 17:59:16.107',NULL,'alembic_migration_script','alembic_migration_script','active',NULL,'58679432-c4a7-442d-83bb-3a5bdec816b8'::uuid,1,true,NULL
WHERE NOT EXISTS (SELECT 1 FROM public.skill WHERE skill_id = '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid);


-- ── agent_tools ─────────────────────────────────────────────────
INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT '6aff79bf-e43b-4710-bf1a-38ef64149d4d'::uuid,'servicenow','lookup_user_by_email','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-04-28 16:33:25.123466','alembic_migration_script','okta_bearer','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = '6aff79bf-e43b-4710-bf1a-38ef64149d4d'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT '99b6d03b-10aa-408c-8d20-7a98529730b5'::uuid,'servicenow','get_user_open_hr_cases','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-04-28 16:33:25.123466','alembic_migration_script','okta_bearer','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b5'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT '80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid,'kendra-mcp-v2','KendraSearch','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/kendra/v2/mcp','mcp-servers-auth0-config-client-credentials-prod','kendra-mcp-v2',NULL,'2026-04-29 19:56:51.453264','alembic_migration_script','m2m_auth0','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = '80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT '35049eaf-0f12-4d51-b0af-c7cb7528d198'::uuid,'Kendra MCP','KendraAdvancedRAGQuery','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/kendra/mcp','mcp-servers-auth0-config-client-credentials-prod','Kendra MCP',NULL,'2026-04-16 22:01:52.296458','alembic_migration_script','m2m_auth0','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = '35049eaf-0f12-4d51-b0af-c7cb7528d198'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT '28d2c1f3-5f5e-4a0b-a51f-dee3f49ce23b'::uuid,'Web Search','domain_restricted_web_search','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/websearch/mcp','mcp-servers-auth0-config-client-credentials-prod','Web Search',NULL,'2026-04-16 22:01:52.361152','alembic_migration_script','m2m_auth0','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = '28d2c1f3-5f5e-4a0b-a51f-dee3f49ce23b'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT '99b6d03b-10aa-408c-8d20-7a98529730b3'::uuid,'servicenow','create_incident','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-04-28 16:33:25.123466','alembic_migration_script','okta_bearer','active','[{"type": "always", "decisions": ["approve", "reject"]}]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b3'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT '99b6d03b-10aa-408c-8d20-7a98529730b6'::uuid,'servicenow','prepare_hr_case','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-04-28 16:33:25.123466','alembic_migration_script','okta_bearer','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b6'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT '99b6d03b-10aa-408c-8d20-7a98529730b7'::uuid,'servicenow','submit_hr_case','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-04-28 16:33:25.123466','alembic_migration_script','okta_bearer','active','[{"type": "always", "decisions": ["approve", "reject"]}]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b7'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT 'c54b5059-7052-49b3-b381-3cefab739c7b'::uuid,'servicenow','update_incident','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-04-28 16:33:25.123466','alembic_migration_script','okta_bearer','active','[{"type": "always", "decisions": ["approve", "reject"]}]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = 'c54b5059-7052-49b3-b381-3cefab739c7b'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT 'cd438936-14c5-4cf0-a25a-7a12b637f079'::uuid,'servicenow','get_incident','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-04-28 16:33:25.123466','alembic_migration_script','okta_bearer','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = 'cd438936-14c5-4cf0-a25a-7a12b637f079'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT 'a1b2c3d4-1000-4a00-9000-0000000000e1'::uuid,'servicenow','prepare_te_case','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-07-14 18:19:07.189','alembic_migration_script','okta_bearer','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = 'a1b2c3d4-1000-4a00-9000-0000000000e1'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT 'a1b2c3d4-1000-4a00-9000-0000000000e2'::uuid,'servicenow','create_expense_case','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-07-14 18:20:22.784','alembic_migration_script','okta_bearer','active','[{"type": "always", "decisions": ["approve", "reject"]}]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = 'a1b2c3d4-1000-4a00-9000-0000000000e2'::uuid);

INSERT INTO public.agent_tools (tool_id,tool_server_name,tool_name,tool_server_url,aws_secret_name,ref_id_name,deleted_at,last_modified_date,last_modified_user,auth_method,status,hitl_rules)
SELECT 'cd438936-14c5-4cf0-a25a-7a12b637f090'::uuid,'servicenow','escalation_tool','http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp','okta_bearer','servicenow',NULL,'2026-04-28 16:33:25.123466','alembic_migration_script','okta_bearer','active','[]'
WHERE NOT EXISTS (SELECT 1 FROM public.agent_tools WHERE tool_id = 'cd438936-14c5-4cf0-a25a-7a12b637f090'::uuid);


-- ── skill_tool_config ───────────────────────────────────────────
INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'cd438936-14c5-4cf0-a25a-7a12b637f079'::uuid,'{}',false,NULL,'2026-04-28 19:54:00.546885','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid AND tool_id = 'cd438936-14c5-4cf0-a25a-7a12b637f079'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid,'{}',false,NULL,'2026-02-26 17:59:16.107456','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid AND tool_id = '80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT 'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid,'{}',false,NULL,'2026-02-26 17:58:30.658911','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = 'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid AND tool_id = '80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid,'{}',false,NULL,'2026-02-26 17:59:16.107456','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid AND tool_id = '80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'99b6d03b-10aa-408c-8d20-7a98529730b3'::uuid,'{}',false,NULL,'2026-04-28 19:54:00.546885','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid AND tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b3'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'99b6d03b-10aa-408c-8d20-7a98529730b5'::uuid,'{}',false,NULL,'2026-06-03 23:11:01.307005','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid AND tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b5'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'99b6d03b-10aa-408c-8d20-7a98529730b6'::uuid,'{}',false,NULL,'2026-06-03 23:11:01.307005','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid AND tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b6'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'99b6d03b-10aa-408c-8d20-7a98529730b7'::uuid,'{}',false,NULL,'2026-06-03 23:11:01.307005','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid AND tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b7'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT 'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'a1b2c3d4-1000-4a00-9000-0000000000e1'::uuid,'{}',false,NULL,'2026-07-14 18:21:47.36','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = 'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid AND tool_id = 'a1b2c3d4-1000-4a00-9000-0000000000e1'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT 'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'a1b2c3d4-1000-4a00-9000-0000000000e2'::uuid,'{}',false,NULL,'2026-07-14 18:22:50.438','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = 'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid AND tool_id = 'a1b2c3d4-1000-4a00-9000-0000000000e2'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'99b6d03b-10aa-408c-8d20-7a98529730b6'::uuid,'{}',false,NULL,'2026-07-13 19:43:13.038','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid AND tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b6'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'99b6d03b-10aa-408c-8d20-7a98529730b7'::uuid,'{}',false,NULL,'2026-07-13 19:43:13.038','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid AND tool_id = '99b6d03b-10aa-408c-8d20-7a98529730b7'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid,'{}',false,NULL,'2026-07-13 19:43:13.038','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid AND tool_id = '80cc131b-173d-4dc9-a201-af1538bfd6a3'::uuid);

INSERT INTO public.skill_tool_config (skill_id,tool_id,injected_params,requires_hitl,deleted_at,created_at,created_by,last_updated_by)
SELECT '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'cd438936-14c5-4cf0-a25a-7a12b637f090'::uuid,'{}',false,NULL,'2026-07-13 19:43:13.038','alembic_migration_script','alembic_migration_script'
WHERE NOT EXISTS (SELECT 1 FROM public.skill_tool_config WHERE skill_id = '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid AND tool_id = 'cd438936-14c5-4cf0-a25a-7a12b637f090'::uuid);


-- ── skill_utterance ───────────────────────────────────────────

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '841f29e8-b38c-431f-8c6f-b82434209ec3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I reset my YubiKey PIN?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '841f29e8-b38c-431f-8c6f-b82434209ec3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be4542ca-694f-42b4-8e96-17c26799e2e4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where is the Managed Software Center?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be4542ca-694f-42b4-8e96-17c26799e2e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf3de5dc-0314-4ed5-a555-9df57c514626'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I install approved software on my Mac?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf3de5dc-0314-4ed5-a555-9df57c514626'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '20f3cb42-e1fb-4597-8c42-ad5f3ccb0e17'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What AI platform does Okta use for work?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '20f3cb42-e1fb-4597-8c42-ad5f3ccb0e17'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0f7a082-5d75-4b62-8fdf-972e135532c8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Should I publish internal documentation in Confluence or The Landing?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0f7a082-5d75-4b62-8fdf-972e135532c8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4ea0bc40-86f2-49d8-beac-1f9f454ca1f6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Are we using Auth0 for AI agents?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4ea0bc40-86f2-49d8-beac-1f9f454ca1f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7bd7cec2-e10a-4334-af3f-97fcfeb1307d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Do I need to undergo I-9 reverification if my work authorization expires in the future?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7bd7cec2-e10a-4334-af3f-97fcfeb1307d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e62a7559-412d-459d-9b79-7552eebb7a77'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Which AI tools have access to my corporate email?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e62a7559-412d-459d-9b79-7552eebb7a77'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b6a3a2a8-4d7a-40a9-8b82-bfdae12ca94b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'password reset','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b6a3a2a8-4d7a-40a9-8b82-bfdae12ca94b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '667e85b2-4c0f-4346-b4cf-ef7c873e27cb'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'I am onboarding and my HireRight background check is in progress — do you have any queries before I resign from my current employer?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '667e85b2-4c0f-4346-b4cf-ef7c873e27cb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a4ba2673-ff13-41dc-adf1-4c1d7b39c6fe'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'flight cabin class policy','topic'::public."utterance_type_enum",'2026-07-22 17:58:52.660341+05:30','system','system','2026-07-22 17:58:52.660341+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a4ba2673-ff13-41dc-adf1-4c1d7b39c6fe'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8e08582e-ce9d-4c0a-a576-59240b2315a0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What''s the best way to install Docker?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8e08582e-ce9d-4c0a-a576-59240b2315a0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7c6866b5-82c3-4cb9-a71b-3499422e5cf9'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Do I need to use PTO to observe a religious holiday not on the Okta holiday schedule?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7c6866b5-82c3-4cb9-a71b-3499422e5cf9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd68c110c-4317-4026-b0de-e613a6a0f20b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'How do I take time off for a religious holiday?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd68c110c-4317-4026-b0de-e613a6a0f20b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd018e4c2-028b-4a73-8c10-ca1bcb619b84'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Can I get a religious accommodation for a holiday not on the calendar?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd018e4c2-028b-4a73-8c10-ca1bcb619b84'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '695acf8f-0b22-4623-8dc0-f00e9a71a7b4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I find the Managed Software Center on my Mac?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '695acf8f-0b22-4623-8dc0-f00e9a71a7b4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '602c9ff9-4760-42e7-830c-734185a8b244'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Should I resign from my current job before my background check clears?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '602c9ff9-4760-42e7-830c-734185a8b244'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '86185f87-a794-4e34-801d-aeeb7b0504a9'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'When is it safe to give notice to my current employer before joining Okta?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '86185f87-a794-4e34-801d-aeeb7b0504a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '23a500bc-9a53-485e-9883-f8b4dac78d1d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'voluntarily terminating my employment','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '23a500bc-9a53-485e-9883-f8b4dac78d1d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '39c19dbb-89e1-4311-8f28-58d39a505c4f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'quitting my job at Okta','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '39c19dbb-89e1-4311-8f28-58d39a505c4f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0acbbfaa-c3bb-4274-913b-8350bf2a0e46'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'how to give notice of resignation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0acbbfaa-c3bb-4274-913b-8350bf2a0e46'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a3f29f8-cc46-48e7-86bb-6a1fc8f5295e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'self-service resignation submission','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a3f29f8-cc46-48e7-86bb-6a1fc8f5295e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3c2b2218-d819-4003-85ed-df8875bfe867'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'account lockout','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3c2b2218-d819-4003-85ed-df8875bfe867'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77100a90-4c74-498a-9bf0-8d03a1c377b3'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'I''ve decided to resign what steps do I need to take','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77100a90-4c74-498a-9bf0-8d03a1c377b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '334b6526-d41f-467b-9025-47ddff7f1435'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'thinking about resigning what does offboarding look like','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '334b6526-d41f-467b-9025-47ddff7f1435'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '97b0d371-0ac9-491f-acdb-03eaf7be7cba'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'manager-initiated resignation submission','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '97b0d371-0ac9-491f-acdb-03eaf7be7cba'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0a98ebd9-de00-458f-8f8e-b6c2793aa931'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'VPN connectivity','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0a98ebd9-de00-458f-8f8e-b6c2793aa931'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '51e754d2-878d-4a7c-9f15-4bacb325f488'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My laptop is running slow','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '51e754d2-878d-4a7c-9f15-4bacb325f488'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e4676342-80b4-43f6-bfef-86b69f162d21'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'network troubleshooting','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e4676342-80b4-43f6-bfef-86b69f162d21'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2791cebf-2107-49b9-a30c-140b1f231ccd'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'software installation','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2791cebf-2107-49b9-a30c-140b1f231ccd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cb9e79ef-4b07-4212-ad16-09e1aa79ee68'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'manager-initiated resignation submission for a direct report','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cb9e79ef-4b07-4212-ad16-09e1aa79ee68'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '46b482af-692b-46df-838b-de6e611f05ac'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'expense reimbursement policy','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '46b482af-692b-46df-838b-de6e611f05ac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e2e877e2-060b-4af2-9f5b-944565ccc860'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'manager submitting resignation on behalf of an employee','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e2e877e2-060b-4af2-9f5b-944565ccc860'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '086c2d6b-b4f1-4935-b432-1c41507c7a20'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'my direct report is quitting how do I submit their resignation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '086c2d6b-b4f1-4935-b432-1c41507c7a20'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1df557de-d643-4c20-a0db-09a21031e2d6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'travel booking guidelines','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1df557de-d643-4c20-a0db-09a21031e2d6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bf652ab2-1f6e-43dd-a999-0e11851b26ca'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'per diem rates','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bf652ab2-1f6e-43dd-a999-0e11851b26ca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ebb77a11-467a-42f6-beab-3a1f062ceca0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request account deactivation for a departing employee?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ebb77a11-467a-42f6-beab-3a1f062ceca0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b3dcd33d-36e0-498c-952f-ddb140734daf'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I turn off automatic photo backup?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b3dcd33d-36e0-498c-952f-ddb140734daf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '33153fc1-9e0d-47c3-aa80-a24468090747'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'application access','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '33153fc1-9e0d-47c3-aa80-a24468090747'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5eb72b0a-8880-4329-a0a4-511848a42fac'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'processing an employee resignation as a manager','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5eb72b0a-8880-4329-a0a4-511848a42fac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '90662c2a-dad0-4745-ba50-82e58ff20a69'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'manager offboarding a departing employee','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '90662c2a-dad0-4745-ba50-82e58ff20a69'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '483f0745-c132-4084-807a-d82c6cc1feb0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'my employee gave notice what do I do as manager','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '483f0745-c132-4084-807a-d82c6cc1feb0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0256e29b-79e4-4cd3-b1dd-7b78169691bb'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'manager resignation intake for reporting employee','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0256e29b-79e4-4cd3-b1dd-7b78169691bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a380f537-c5ea-45e3-b880-805869a2676e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'license provisioning','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a380f537-c5ea-45e3-b880-805869a2676e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3ab1a0f3-5537-4db7-b61a-60d1d6048889'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'one of my direct reports told me they are quitting','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3ab1a0f3-5537-4db7-b61a-60d1d6048889'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43027157-be9c-4e7e-8369-f197131978bf'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'layoffs and severance','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43027157-be9c-4e7e-8369-f197131978bf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a6b83539-b7be-4781-a422-c7c4bc473bc0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'being laid off what do I do','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a6b83539-b7be-4781-a422-c7c4bc473bc0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5c4b2274-e28c-4de0-8bc7-04c173c52b8c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'retirement and 401k','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5c4b2274-e28c-4de0-8bc7-04c173c52b8c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '47ce2c20-ae8a-4185-83b6-af871490b662'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'device setup','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '47ce2c20-ae8a-4185-83b6-af871490b662'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '41485157-9c16-4e7e-8c2e-962b408bacd2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'FSA and HSA','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '41485157-9c16-4e7e-8c2e-962b408bacd2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '20c6f24d-206d-4d91-90bc-568052c81511'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'severance calculation and packages','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '20c6f24d-206d-4d91-90bc-568052c81511'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a2b414f-98d3-4ab1-ae03-1feb18fefb55'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'reduction in force RIF questions','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a2b414f-98d3-4ab1-ae03-1feb18fefb55'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99d73a88-ed3b-4215-9edb-05133873f9f9'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'included in a layoff who do I contact','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99d73a88-ed3b-4215-9edb-05133873f9f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '01a1c3a6-55c2-4478-bff7-27ec93387f60'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'severance package inquiry','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '01a1c3a6-55c2-4478-bff7-27ec93387f60'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '643ad4d9-78ad-47a1-a14a-40faadcc9531'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'hardware requests','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '643ad4d9-78ad-47a1-a14a-40faadcc9531'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd57ee8ab-47fd-4be1-a0e1-9ec7ec100112'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'MDM enrollment','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd57ee8ab-47fd-4be1-a0e1-9ec7ec100112'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2411622f-418d-4373-b0f1-d4f292fc3d22'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'IT support tickets','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2411622f-418d-4373-b0f1-d4f292fc3d22'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c2c6e629-8791-40f7-949f-23c958b59245'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'helpdesk requests','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c2c6e629-8791-40f7-949f-23c958b59245'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1ba36f4-5e22-4558-9f4e-f233fbaea6ac'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'expense report submission','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1ba36f4-5e22-4558-9f4e-f233fbaea6ac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f8e7db39-dad5-4da6-bf48-1344f6788dc8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'receipt requirements','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f8e7db39-dad5-4da6-bf48-1344f6788dc8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a33617c8-e3b2-42b5-95df-411c6bf39c8d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'meal allowances','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a33617c8-e3b2-42b5-95df-411c6bf39c8d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b860497a-f60c-4565-8cb3-0140b39a2c67'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'mileage reimbursement','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b860497a-f60c-4565-8cb3-0140b39a2c67'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8e8de3d6-1746-490e-bf4f-5a209f6f1a10'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'corporate Amex card','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8e8de3d6-1746-490e-bf4f-5a209f6f1a10'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '18ab52b0-0295-4442-b23b-72cd40c98ecf'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What problem does Okta One solve?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '18ab52b0-0295-4442-b23b-72cd40c98ecf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '21f6ced7-0cfd-409c-850e-0b19e98289c7'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Do you ever make mistakes or hallucinate?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '21f6ced7-0cfd-409c-850e-0b19e98289c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '235eba1e-39ab-4189-9752-a067e4e39b61'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What improvements are planned for latency and accuracy?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '235eba1e-39ab-4189-9752-a067e4e39b61'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ec4a13a2-88d3-42f1-a140-2f3e77f9bd0d'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What are your current limitations?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ec4a13a2-88d3-42f1-a140-2f3e77f9bd0d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0c4a2362-f81f-466c-b22a-fb7cc4c33a7b'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Will you support Workday write actions like updating my address or preferred name?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0c4a2362-f81f-466c-b22a-fb7cc4c33a7b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77d08a4c-4b1b-4489-beb0-b3618ae0bc50'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What are you able to do right now?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77d08a4c-4b1b-4489-beb0-b3618ae0bc50'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2521131e-92fe-4655-b7c1-0074eb775a3e'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What new features are coming?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2521131e-92fe-4655-b7c1-0074eb775a3e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2931c11f-49c9-456a-9762-e781defdfd43'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'When was Okta One released?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2931c11f-49c9-456a-9762-e781defdfd43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7b0f0afa-84e6-4136-84c8-13260b8b8206'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What is the purpose of Okta One?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7b0f0afa-84e6-4136-84c8-13260b8b8206'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b0d0c462-a9c2-4e02-9328-849f4bccdb86'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What is on the Okta One roadmap?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b0d0c462-a9c2-4e02-9328-849f4bccdb86'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf97e3da-3da7-4d65-aaff-9d1da3e57c99'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Navan platform','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf97e3da-3da7-4d65-aaff-9d1da3e57c99'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3918c0ab-24a7-484f-96e7-e905a42a61d7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Okta access','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3918c0ab-24a7-484f-96e7-e905a42a61d7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1dc4f9c7-4259-4ece-8733-47eb0dadf627'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'involuntary termination questions','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1dc4f9c7-4259-4ece-8733-47eb0dadf627'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '46d21111-4dd1-4947-ab0c-3d7c125ef41f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Salesforce support','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '46d21111-4dd1-4947-ab0c-3d7c125ef41f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d559767-8167-4dcc-88cd-23259738bf6d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'let go from Okta severance details','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d559767-8167-4dcc-88cd-23259738bf6d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4458de22-709b-4208-a50d-527e388ef948'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'hotel booking policy','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4458de22-709b-4208-a50d-527e388ef948'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '172986b1-c057-4304-b11e-d4be493a2df8'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'concerned about my own job security after teammate layoff','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '172986b1-c057-4304-b11e-d4be493a2df8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '24a3936d-f43a-4a10-be93-ac2aed8c03df'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'heard teammate was laid off worried about my job','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '24a3936d-f43a-4a10-be93-ac2aed8c03df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '42560203-8b38-4b7f-8d0d-6657813932ab'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Who are you?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '42560203-8b38-4b7f-8d0d-6657813932ab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '530f924d-6c92-4fe7-a36a-676f3dba167c'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What features are available in the current beta?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '530f924d-6c92-4fe7-a36a-676f3dba167c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '89adbab5-5b86-43e4-a99f-fbb474619e16'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'severance calculation for employee being let go','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '89adbab5-5b86-43e4-a99f-fbb474619e16'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '271ffd09-e87a-4df7-aac9-fe67bf6c2838'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'who to speak to about my severance package','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '271ffd09-e87a-4df7-aac9-fe67bf6c2838'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '94e7b3bf-0bc1-46a0-b9d6-1e121c9c726b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'mental health benefits coverage','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '94e7b3bf-0bc1-46a0-b9d6-1e121c9c726b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3d2d255e-7f0e-44c9-89dc-be6ef2e280f0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'PTO policy','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3d2d255e-7f0e-44c9-89dc-be6ef2e280f0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '394228c4-4493-424f-9f2d-93a0b5e86268'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'therapy coverage under Okta health plan','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '394228c4-4493-424f-9f2d-93a0b5e86268'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a9f68edc-5a8b-41f9-9d03-50370f99ae14'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'psychiatric treatment coverage','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a9f68edc-5a8b-41f9-9d03-50370f99ae14'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b71a4e8c-e191-43c0-97f4-c305ff7b8412'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'prescription medication coverage confirmation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b71a4e8c-e191-43c0-97f4-c305ff7b8412'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e2b12dad-2dc2-4b34-a7ee-e4181e8a0e3a'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Why are your Workday tools read-only?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e2b12dad-2dc2-4b34-a7ee-e4181e8a0e3a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43c1cf9a-ee0e-45d0-be3b-08f0b870081d'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'How accurate are your answers?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43c1cf9a-ee0e-45d0-be3b-08f0b870081d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'df2e1a8f-6b25-42b3-9d98-6fb9441833fa'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'recently diagnosed condition health benefits available','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'df2e1a8f-6b25-42b3-9d98-6fb9441833fa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd79cdc05-874d-4526-b04c-0275574d937c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'flight booking policy','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd79cdc05-874d-4526-b04c-0275574d937c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '37826e32-d625-4f76-b4c3-8906a27f897c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'out-of-policy travel approval','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '37826e32-d625-4f76-b4c3-8906a27f897c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9e510fbe-c79e-4949-8d9c-e91df0a67f61'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'contractor expense policy','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9e510fbe-c79e-4949-8d9c-e91df0a67f61'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '22038edc-2950-4fd1-9c1d-495cf157f01a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'home office equipment expenses','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '22038edc-2950-4fd1-9c1d-495cf157f01a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f8e5a85-cdd4-4f47-b738-deb753db10d6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'co-working space expenses','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f8e5a85-cdd4-4f47-b738-deb753db10d6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f2260cea-e589-4858-a5e3-f4920abb70b7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'team dinner reimbursement','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f2260cea-e589-4858-a5e3-f4920abb70b7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a2cd6a89-9e4e-4e24-ab71-02e7e4d4a733'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'alcohol reimbursement policy','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a2cd6a89-9e4e-4e24-ab71-02e7e4d4a733'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d9720eb-6311-4ea6-9a78-36bdc892cdf3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'gift reimbursement policy','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d9720eb-6311-4ea6-9a78-36bdc892cdf3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf24bc04-5470-4ef9-aaee-029d267d682f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'spending limits','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf24bc04-5470-4ef9-aaee-029d267d682f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af2ad4fb-3264-4856-9884-ecc920ca8fbd'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'mental health treatment plan coverage question','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af2ad4fb-3264-4856-9884-ecc920ca8fbd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b36550b2-700e-419e-bbd4-8f53db6c3897'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'tax withholding','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b36550b2-700e-419e-bbd4-8f53db6c3897'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '01105f5f-e26a-4f03-a020-3708eec1d97e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'equity and stock','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '01105f5f-e26a-4f03-a020-3708eec1d97e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ada81e40-559d-42da-b6fb-0bb9cf4b015d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'compensation and salary','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ada81e40-559d-42da-b6fb-0bb9cf4b015d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '156a466d-40bd-414f-8613-890197f82473'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'performance reviews','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '156a466d-40bd-414f-8613-890197f82473'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '63b4dd00-93e4-49b3-b172-5e652b775d2a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'goal setting','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '63b4dd00-93e4-49b3-b172-5e652b775d2a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b7f8b92f-fe37-4a8e-8417-f4f7418cb073'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'employee onboarding','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b7f8b92f-fe37-4a8e-8417-f4f7418cb073'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c75afb69-efc1-4a3a-b663-b9bb7e409347'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'expense case status','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c75afb69-efc1-4a3a-b663-b9bb7e409347'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8533ab71-83b1-40ff-9bd3-540f1ee15f8c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'new expense case submission','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8533ab71-83b1-40ff-9bd3-540f1ee15f8c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9c2fc798-c4b3-419e-b4c8-4522afee36c2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'lost receipt process','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9c2fc798-c4b3-419e-b4c8-4522afee36c2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '69174fa9-5fb1-478d-9973-8feade1ac766'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'duplicate charge dispute','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '69174fa9-5fb1-478d-9973-8feade1ac766'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3e70deb-6ad3-4181-b5d5-79f3daa61d94'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'corporate card payment','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3e70deb-6ad3-4181-b5d5-79f3daa61d94'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '47f3bcd1-f33b-446c-810a-5b43cf402508'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'WFH expense policy','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '47f3bcd1-f33b-446c-810a-5b43cf402508'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '82a44140-1156-4a39-bbcb-c962a6d84e2c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'travel pre-approval','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '82a44140-1156-4a39-bbcb-c962a6d84e2c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0da2ec51-f612-44df-b373-d8af9e3475b1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'expense delegation','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0da2ec51-f612-44df-b373-d8af9e3475b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bc965e70-7309-43ec-8a06-e3d0a4bd2a7a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'checked baggage expenses','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bc965e70-7309-43ec-8a06-e3d0a4bd2a7a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0255585d-8956-49e0-a163-fb554dfe5230'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'international travel expenses','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0255585d-8956-49e0-a163-fb554dfe5230'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '995975f6-ba5c-47da-bedc-54ec06cc63ce'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'expense documentation requirements','topic'::public."utterance_type_enum",'2026-07-16 20:29:43.588861+05:30','system','system','2026-07-16 20:29:43.588861+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '995975f6-ba5c-47da-bedc-54ec06cc63ce'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff2cc80e-a68e-4722-bf86-b8762c4e95b8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'offer letter creation','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff2cc80e-a68e-4722-bf86-b8762c4e95b8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a66681cc-a05b-4662-8701-7d824dafc04b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'onboarding support','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a66681cc-a05b-4662-8701-7d824dafc04b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3f7e272-947f-4905-a27c-0a4b17d59dd9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Global Entry and TSA PreCheck','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3f7e272-947f-4905-a27c-0a4b17d59dd9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '72af2a00-e39c-42e1-a33f-7248736038c4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process the Employee Referral Program bonus payment for a successful referral','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '72af2a00-e39c-42e1-a33f-7248736038c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a1c22cf1-779e-4046-9557-d60c6e51b99a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please create a new organizational unit in Cornerstone for a newly acquired entity','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a1c22cf1-779e-4046-9557-d60c6e51b99a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1104c7f-b2f8-40f8-9801-0a9500699f8b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to change an assignment end date for a contractor in Magnit','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1104c7f-b2f8-40f8-9801-0a9500699f8b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4ed729e3-ecb2-49be-823f-14aa484a5d8a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Event venue approval','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4ed729e3-ecb2-49be-823f-14aa484a5d8a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '889a6102-e3da-464d-8dbc-ead8a564e6eb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need a live Workday report showing all position change transactions this fiscal year','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '889a6102-e3da-464d-8dbc-ead8a564e6eb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '45b585fa-be45-4821-8662-291060adbf52'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please schedule an onsite or virtual interview for my candidate','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '45b585fa-be45-4821-8662-291060adbf52'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0967e4dc-877d-4ef2-aeae-4e551fe00c3f'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What will be available at general availability?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0967e4dc-877d-4ef2-aeae-4e551fe00c3f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bb351437-a65b-4a52-9d58-8175f66c42d5'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Do you ask for consent before taking an action?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bb351437-a65b-4a52-9d58-8175f66c42d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cce79887-880a-4efc-b2a5-312c02fc754d'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Are you the front door for internal employee requests?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cce79887-880a-4efc-b2a5-312c02fc754d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a34de155-c6c6-4730-965b-89c9c68e4532'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What can you help me with?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a34de155-c6c6-4730-965b-89c9c68e4532'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f15d9771-abbd-484a-bc73-25ca9d7af146'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to create a new knowledge article in ServiceNow','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f15d9771-abbd-484a-bc73-25ca9d7af146'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '58d8d229-9a0b-46da-acef-44c21bb39b9b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Home office equipment reimbursement','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '58d8d229-9a0b-46da-acef-44c21bb39b9b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ce2357df-3ad3-4819-8820-4ac25a79f3bd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please add badge credentials for me to access a restricted area or server room','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ce2357df-3ad3-4819-8820-4ac25a79f3bd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '876be493-2696-4d28-9c69-a5e6e0d1e81f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'New hire WFH setup allowance','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '876be493-2696-4d28-9c69-a5e6e0d1e81f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9e9ba23d-230a-4d60-bd5d-67425bdf2517'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please adjust the termination date for a departing employee in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9e9ba23d-230a-4d60-bd5d-67425bdf2517'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0c4e4c8-6ae4-439b-bc56-da216cbd5198'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please update a new hire''s start date in Workday because Greenhouse can''t be edited','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0c4e4c8-6ae4-439b-bc56-da216cbd5198'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b567ff1b-621d-4089-a965-40024323effa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Receipt requirements','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b567ff1b-621d-4089-a965-40024323effa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9c6ae165-f472-4ecd-bfca-cddc20b25772'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please run the ServiceNow catalog submission report for the last six months','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9c6ae165-f472-4ecd-bfca-cddc20b25772'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1f9681a-f390-4896-93cc-e9a0123b43d4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I want to update my NPS deduction percentage in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1f9681a-f390-4896-93cc-e9a0123b43d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'df809086-1d46-4a72-b5ba-e3be1d430c11'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Reimbursement without a receipt','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'df809086-1d46-4a72-b5ba-e3be1d430c11'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '531a46cf-b5a1-4eaa-980b-b83e2b1bbd3b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process a business title change for an employee in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '531a46cf-b5a1-4eaa-980b-b83e2b1bbd3b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6211c997-123f-410b-8453-a21d65b388d4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Foreign currency expenses','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6211c997-123f-410b-8453-a21d65b388d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c97b81ae-5cca-41c0-8172-d4712df6599d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Business meals policy','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c97b81ae-5cca-41c0-8172-d4712df6599d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd384d8cc-641c-485b-bc45-b4b74273560d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Client and customer entertainment expenses','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd384d8cc-641c-485b-bc45-b4b74273560d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ba5a5c5-8284-4d12-aa9f-7f245d9d71c5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit payroll summary data for an external statutory audit','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ba5a5c5-8284-4d12-aa9f-7f245d9d71c5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a5f3679-6de3-467e-ba5a-50aabfaf67f9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to convert an intern to full-time in a country requiring an employment permit assessment','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a5f3679-6de3-467e-ba5a-50aabfaf67f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ad2cd9d2-4b9d-45a7-91d5-32146a9dacec'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please send Navan booking links to new hires who have cleared their background checks','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ad2cd9d2-4b9d-45a7-91d5-32146a9dacec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '03c993aa-3b5f-49f1-850f-bd9bc5a002ad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please activate a contractor''s profile so they can join the off-cycle onboarding session','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '03c993aa-3b5f-49f1-850f-bd9bc5a002ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4c9226ff-6ca8-4b82-9618-72686ca6c1cf'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please create a new offer letter for an intern whose job details have changed','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4c9226ff-6ca8-4b82-9618-72686ca6c1cf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ae53b975-1b55-484d-b33d-5235de63dcf3'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'diagnosis-related benefits inquiry','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ae53b975-1b55-484d-b33d-5235de63dcf3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a2356dae-7265-4b95-a434-3bd0300749a2'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What is planned for Phase 3?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a2356dae-7265-4b95-a434-3bd0300749a2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4cd36076-2085-4683-9426-2e0b79512a49'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'When will delegate permissions or proactive alerts be available?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4cd36076-2085-4683-9426-2e0b79512a49'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e7ffdc4b-04a5-446e-be7f-47f76d8b32be'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'been going to therapy what mental health benefits does Okta offer','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e7ffdc4b-04a5-446e-be7f-47f76d8b32be'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd187f96c-98fc-4f2a-8ded-e90a4c9fed55'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Do you know my location and role automatically?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd187f96c-98fc-4f2a-8ded-e90a4c9fed55'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '854c60de-7e72-4e78-8eb3-d141db815fc8'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Why are you sometimes slow to respond?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '854c60de-7e72-4e78-8eb3-d141db815fc8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '59e88c3e-3027-4ff2-b6e2-9b286b25f26c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'psychiatrist wants to change treatment plan check coverage','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '59e88c3e-3027-4ff2-b6e2-9b286b25f26c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0570f8d1-0e06-417c-9059-f40866ae7d99'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'ADA accommodation requests','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0570f8d1-0e06-417c-9059-f40866ae7d99'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b187a395-8e37-44ca-ab89-f49851e21743'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please generate a custom headcount report from Workday for a specific cost center','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b187a395-8e37-44ca-ab89-f49851e21743'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bf93c741-c7c1-44fb-b74a-e19ba7346a74'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'have a disability need workplace accommodation who to reach out to','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bf93c741-c7c1-44fb-b74a-e19ba7346a74'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '63510f00-b0a9-4404-abfc-f46dc7308eaa'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'doctor placed me on physical restrictions ADA request','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '63510f00-b0a9-4404-abfc-f46dc7308eaa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f8f3d4cd-0b18-4f7e-b0a3-77013f8012d3'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'workspace adjustments due to health condition','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f8f3d4cd-0b18-4f7e-b0a3-77013f8012d3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0bc66200-4604-4c41-9b83-08989f9aa6f2'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'process for getting accommodations at work','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0bc66200-4604-4c41-9b83-08989f9aa6f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e929d83b-f3e2-4a87-8e44-18a6c47cddcb'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Why is your answer accuracy limited?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e929d83b-f3e2-4a87-8e44-18a6c47cddcb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '31254aef-56ba-48bb-9858-21794e7709eb'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What is planned for Phase 2?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '31254aef-56ba-48bb-9858-21794e7709eb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f071eebd-2ebd-450b-8354-4d74ccc8a5bd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please fix an Edge Import validation error blocking a historical transcript load in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f071eebd-2ebd-450b-8354-4d74ccc8a5bd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b86e5f20-4f0a-4f0c-ba09-82ecfe7049a7'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'chronic condition permanent remote work accommodation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b86e5f20-4f0a-4f0c-ba09-82ecfe7049a7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab5343d8-ff5c-4faa-9a82-611b21b31f5f'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What can''t you do yet?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab5343d8-ff5c-4faa-9a82-611b21b31f5f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '38749c6a-77d1-4a3f-bb67-e7ae02199ab1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Slack configuration','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '38749c6a-77d1-4a3f-bb67-e7ae02199ab1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e318ba1d-587f-45de-943c-41db4a18180d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'indefinite disability long-term ADA accommodation for work setup','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e318ba1d-587f-45de-943c-41db4a18180d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f79be16c-4852-4dea-90a4-b4af97a3c50f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'medical exception for schedule ongoing illness','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f79be16c-4852-4dea-90a4-b4af97a3c50f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1b0d47a1-5480-4b12-97cf-9fd759026620'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'indefinite accommodations who handles them','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1b0d47a1-5480-4b12-97cf-9fd759026620'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '14822f8b-cb5e-49c9-a406-716828e511c7'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'compensation disputes','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '14822f8b-cb5e-49c9-a406-716828e511c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '09b20ed8-adf3-418f-9a67-0648293ae25b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'I feel like I''m being underpaid compared to peers','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '09b20ed8-adf3-418f-9a67-0648293ae25b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'efa83204-a7ff-455b-a0db-3128485ae24a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'underpaid compared to others in a similar role','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'efa83204-a7ff-455b-a0db-3128485ae24a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fcb0d66e-59de-4669-b4ab-dbfb28c30889'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'my pay is lower than colleagues in the same role','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fcb0d66e-59de-4669-b4ab-dbfb28c30889'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd204c012-45ec-4b81-aeab-0406dd636868'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'how do I raise a concern about my compensation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd204c012-45ec-4b81-aeab-0406dd636868'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74a02180-f7f9-4c64-afa0-9925a75cd4a1'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'who do I talk to about being underpaid','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74a02180-f7f9-4c64-afa0-9925a75cd4a1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '510ebfe0-c3d0-4ce0-ad83-fca7472af24f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'my salary feels too low for my role','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '510ebfe0-c3d0-4ce0-ad83-fca7472af24f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1edd615d-a424-427d-a90d-7527f96898db'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please terminate a contractor''s Magnit profile to activate their full-time employee profile','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1edd615d-a424-427d-a90d-7527f96898db'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '51d2a910-c044-4394-9a75-b5b6aa1fd0f6'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'concern about my pay level or compensation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '51d2a910-c044-4394-9a75-b5b6aa1fd0f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e222135e-f256-4cac-97e2-b08726eb6bae'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to cancel a duplicate offboarding request for a departing employee in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e222135e-f256-4cac-97e2-b08726eb6bae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '703e81fa-e351-4f6e-98a6-f0a260a2a17c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please amend an invalid shipping address for a contractor before their equipment ships','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '703e81fa-e351-4f6e-98a6-f0a260a2a17c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5812503-5365-49f3-aa82-045b6e77c976'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Gifts and employee recognition expenses','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5812503-5365-49f3-aa82-045b6e77c976'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '73aba767-80a3-41c0-a814-458ad57d77b6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to complete an edit position restriction for an unfilled requisition','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '73aba767-80a3-41c0-a814-458ad57d77b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e70cfc56-e38d-4ee4-aae7-37dcd894d181'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please return my Okta Alignment Review acknowledgement task so I can add final comments','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e70cfc56-e38d-4ee4-aae7-37dcd894d181'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff952d78-7a8b-44cc-b42c-2ab86fdf36ed'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to get the salary band for a new requisition I''m opening in Greenhouse','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff952d78-7a8b-44cc-b42c-2ab86fdf36ed'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d82a12d-ee94-4552-b99d-918c3dbfdded'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Personal expenses on corporate card','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d82a12d-ee94-4552-b99d-918c3dbfdded'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dfa9cb01-5981-4005-9bdb-921f8c970972'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please grant me access to the newsletter tool in The Landing','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dfa9cb01-5981-4005-9bdb-921f8c970972'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '38391722-324e-47b8-a5f4-d2f3b0976b21'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update the hiring manager on an incoming employee''s position in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '38391722-324e-47b8-a5f4-d2f3b0976b21'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0b4d1c2-2d88-4c5f-b5b8-b71b7d2fe401'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update a new hire''s preferred name before their accounts are provisioned','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0b4d1c2-2d88-4c5f-b5b8-b71b7d2fe401'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4c3a4fdc-fce2-4ddb-bedf-2d84ad3e7706'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please move my candidate''s scheduled interview to a different time','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4c3a4fdc-fce2-4ddb-bedf-2d84ad3e7706'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '23a03d62-0608-408e-ac56-c94d8362af5d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please generate an employment verification letter showing my Auth0 tenure','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '23a03d62-0608-408e-ac56-c94d8362af5d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '352d9bde-7823-4607-87a3-860fc1974e65'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please correct a business title mismatch between Greenhouse and Workday for a new hire','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '352d9bde-7823-4607-87a3-860fc1974e65'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3afc924c-c830-469b-9df1-b2a2a4863c28'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to reset Okta Verify for a contractor who changed their phone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3afc924c-c830-469b-9df1-b2a2a4863c28'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cfa2fb8e-e792-4240-a300-6e13f3066e97'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please generate an employment verification letter for me','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cfa2fb8e-e792-4240-a300-6e13f3066e97'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc7abb7a-b519-4978-8d77-c4a89487f434'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please run an EIB load to process mass employee data changes in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc7abb7a-b519-4978-8d77-c4a89487f434'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5f9e87e8-2669-49c7-9b35-67798d8b71c7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please check the status of my pending accommodation request with Larkin','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5f9e87e8-2669-49c7-9b35-67798d8b71c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1561ce31-a2b2-4e3e-8cd2-b624dcce7e30'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please unhire a candidate in Workday and rescind the Greenhouse requisition','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1561ce31-a2b2-4e3e-8cd2-b624dcce7e30'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e6913451-a8c4-4346-8353-cfcf7bd72634'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process a contractor type change from agency to vendor in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e6913451-a8c4-4346-8353-cfcf7bd72634'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '26b184bc-b4f5-491b-a81a-531af386a8b5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to extend a contractor assignment in Magnit','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '26b184bc-b4f5-491b-a81a-531af386a8b5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4c28217b-36a1-45d0-ad1c-982ae6b9fed4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update my Foreign Identification Number or work pass in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4c28217b-36a1-45d0-ad1c-982ae6b9fed4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd6f87f85-68b3-49de-87c9-250f359556d9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process a pending Oktappreciate approval so the points post to employee accounts','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd6f87f85-68b3-49de-87c9-250f359556d9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7159b7a8-bfb3-4c83-8376-4b2da715fb40'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need an employment verification letter that includes my compensation details','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7159b7a8-bfb3-4c83-8376-4b2da715fb40'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '10a8d907-29f5-42c0-b22e-b41b0d3d3535'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to add a company holiday to the Workday calendar for a specific entity','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '10a8d907-29f5-42c0-b22e-b41b0d3d3535'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bc7ec98f-a6b1-4d24-987f-09e3119a7f10'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Corporate card application process','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bc7ec98f-a6b1-4d24-987f-09e3119a7f10'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd14de0e5-5d35-4db9-9893-b14e5bc00102'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to set up a recurring Oktappreciate point bank to distribute to my team monthly','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd14de0e5-5d35-4db9-9893-b14e5bc00102'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9e9892ec-e9f1-4711-a4e7-31b48db9cbee'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Corporate card replacement and delivery','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9e9892ec-e9f1-4711-a4e7-31b48db9cbee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a03409a-455d-4d03-84b1-9e7e685b3db0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please provision The Landing access for a new contractor','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a03409a-455d-4d03-84b1-9e7e685b3db0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be1830a8-2b7d-43ec-aab1-6646ee0aebe6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Corporate card cancellation during offboarding','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be1830a8-2b7d-43ec-aab1-6646ee0aebe6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e3140fa4-abf6-4416-8e4c-3408584bc2cd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need the completion record corrected for a training I finished outside the platform','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e3140fa4-abf6-4416-8e4c-3408584bc2cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd4e0ad17-fa77-47d4-b1a1-41481db5fb42'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit the arbitration opt-out form before my official start date','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd4e0ad17-fa77-47d4-b1a1-41481db5fb42'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e162f8bb-c07a-4bcc-a65b-3d3e32641534'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Corporate card fraud and disputes','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e162f8bb-c07a-4bcc-a65b-3d3e32641534'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '436d6dc6-274c-428f-99cb-8dc9718263e2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit a one-time spot bonus recognition payment for a team member','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '436d6dc6-274c-428f-99cb-8dc9718263e2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e754cb21-73e8-4846-9839-7e38ff410196'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to advance performance calibration tasks in Workday now that discussions are complete','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e754cb21-73e8-4846-9839-7e38ff410196'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ed48805c-2ec2-48a0-9399-559a1569d5b1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please report and escalate a facilities maintenance issue in the office','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ed48805c-2ec2-48a0-9399-559a1569d5b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5a5c1ad6-2682-4b09-9c1d-057aea72ffe8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to amend an intern''s offer to change their start date or weekly hours','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5a5c1ad6-2682-4b09-9c1d-057aea72ffe8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'affad99e-8e2a-4189-9345-61ebf6e3a446'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process an off-cycle payment for a timecard I submitted late','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'affad99e-8e2a-4189-9345-61ebf6e3a446'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '177584db-784d-4d15-b3e1-9c1485b79a2e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need the recruiting coordination team to book an interview with a senior leader','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '177584db-784d-4d15-b3e1-9c1485b79a2e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ef521d38-765e-4ba5-9572-d07b8802aca9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit a request to work remotely from another country for a few weeks','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ef521d38-765e-4ba5-9572-d07b8802aca9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b0b797bc-cc5c-4107-a7b8-511d4d195766'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please update an existing knowledge article in the HR portal','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b0b797bc-cc5c-4107-a7b8-511d4d195766'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '29f07fb4-ba5e-4c03-b46b-1e2374108921'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Can you open an HR ticket to request a change on my behalf?','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '29f07fb4-ba5e-4c03-b46b-1e2374108921'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9d22b400-1950-42d7-8a3e-11ce568ecf1c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Corporate card payment and late fees','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9d22b400-1950-42d7-8a3e-11ce568ecf1c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d470273-a8ed-45a1-b391-bb91c2441575'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please configure Slack notifications for new ServiceNow case submissions','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d470273-a8ed-45a1-b391-bb91c2441575'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b2f72d43-9eed-4314-91be-0993260249c4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need a report from Cornerstone showing learning completion data for my team','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b2f72d43-9eed-4314-91be-0993260249c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '09fb081e-9247-474b-a53b-89c1a0f17096'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to change a contractor''s business title or worker type','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '09fb081e-9247-474b-a53b-89c1a0f17096'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd60a6fbf-3945-4c12-ba20-e12b898acf0c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please update the work location for a contractor moving to remote','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd60a6fbf-3945-4c12-ba20-e12b898acf0c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '665c0a64-b1ba-42db-bc24-181006219dd1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please send my OARs self-assessment task back to my Workday inbox so I can edit it','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '665c0a64-b1ba-42db-bc24-181006219dd1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd5430f30-7243-47a3-8b92-eeee73e688bb'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please open the draft job in Greenhouse so we can start recruiting for this backfill','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd5430f30-7243-47a3-8b92-eeee73e688bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af6bb201-c28f-4f2c-b4a2-5103977199d0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please update the cost center for a contractor in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af6bb201-c28f-4f2c-b4a2-5103977199d0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '33705573-d2fd-4b86-9e2a-6a8972e67cda'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to extend my currently approved workplace accommodation','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '33705573-d2fd-4b86-9e2a-6a8972e67cda'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '13d3cc9d-5afb-4189-ab17-5ce31f41fcd1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please approve the offer that is pending review in Greenhouse','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '13d3cc9d-5afb-4189-ab17-5ce31f41fcd1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '940da759-deb8-4317-87fc-b1c3f5acb1c1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Mileage and commuting reimbursement','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '940da759-deb8-4317-87fc-b1c3f5acb1c1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a2f804b2-1bb3-48c4-9ff1-ccb96c90852d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need an updated offer letter generated and sent via DocuSign for a candidate','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a2f804b2-1bb3-48c4-9ff1-ccb96c90852d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6e1df770-7d19-432e-90d0-16ea66726d37'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please fix the permission error I''m getting when adding images in the The Landing newsletter tool','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6e1df770-7d19-432e-90d0-16ea66726d37'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '69cd0ed5-a4b3-4406-a7c1-e612b4d361cd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Internet and phone bill reimbursement','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '69cd0ed5-a4b3-4406-a7c1-e612b4d361cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e7703b2e-b07e-4ecd-b7ac-f909c7f81070'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please update the cost center for an employee in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e7703b2e-b07e-4ecd-b7ac-f909c7f81070'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd41eb455-99fd-4189-8100-e2b35c2d9f1b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to disable automated compliance training reminder emails for a group in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd41eb455-99fd-4189-8100-e2b35c2d9f1b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f965182b-4ec5-4d0a-bcb9-4db5171f3b3b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Expense submission deadlines','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f965182b-4ec5-4d0a-bcb9-4db5171f3b3b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7aa7bdda-360a-4f41-9494-353523757a7a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Expense report errors in Workday','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7aa7bdda-360a-4f41-9494-353523757a7a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ed3165c9-7159-46a7-9968-f168c5a420fd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to request an enhancement to add fields to the HR Agent Workspace in ServiceNow','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ed3165c9-7159-46a7-9968-f168c5a420fd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1d898c9c-49f9-430a-879f-b211eb82c449'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Draft and duplicate expense reports','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1d898c9c-49f9-430a-879f-b211eb82c449'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '40a0ab00-7fd7-4128-af83-b1444dc946e5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to request an ergonomic equipment purchase through the office wellness program','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '40a0ab00-7fd7-4128-af83-b1444dc946e5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4c89c915-8c7d-4b09-9aa7-ba18bd28f020'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please fix my Cornerstone transcript that still shows a completed training as past due','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4c89c915-8c7d-4b09-9aa7-ba18bd28f020'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6c824c1a-638b-4765-a250-062dd0a818e1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Large purchases and procurement','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6c824c1a-638b-4765-a250-062dd0a818e1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bb01c8c3-deb3-4605-9541-0c884120f370'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit a bulk spreadsheet upload for a one-time Oktappreciate point award','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bb01c8c3-deb3-4605-9541-0c884120f370'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c08a6fc3-fa5f-4923-bd0f-db46af13ae7d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please create a FedEx shipping label for a company package','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c08a6fc3-fa5f-4923-bd0f-db46af13ae7d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '00583b61-b5f0-4182-a50d-1ec25402a4f3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please generate the onboarding document for my new hire''s probation review','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '00583b61-b5f0-4182-a50d-1ec25402a4f3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9444eaab-a25b-4d85-9b5e-2253e5190b3b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process an off-cycle payment since I missed the submission deadline','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9444eaab-a25b-4d85-9b5e-2253e5190b3b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e79ed0f8-4905-4cc3-9541-dcd5fdf3e1cd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Software and subscription purchases','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e79ed0f8-4905-4cc3-9541-dcd5fdf3e1cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '19a32344-f0cb-4f18-a393-f128b89c11e3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please reactivate user records in Cornerstone so employees can download their certificates','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '19a32344-f0cb-4f18-a393-f128b89c11e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4397f41c-0f32-4d09-b9bd-527b0b6c1d8f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update my ID or passport submission before my start date','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4397f41c-0f32-4d09-b9bd-527b0b6c1d8f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5a320baf-fe1c-41d1-980a-f6dacc379a44'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please grant me access to the Okta Voice survey link','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5a320baf-fe1c-41d1-980a-f6dacc379a44'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e1b2fa68-4797-4e52-b5e2-b4de4eec0ddc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I missed the submission deadline, please send my self-assessment task back to me','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e1b2fa68-4797-4e52-b5e2-b4de4eec0ddc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '342a07f3-1327-463a-a781-8dd2af9be8c6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Team celebration and dinner expenses','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '342a07f3-1327-463a-a781-8dd2af9be8c6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a7a3e6e2-2713-4e3a-afe9-fad131de8a3d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Delegating expense submission','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a7a3e6e2-2713-4e3a-afe9-fad131de8a3d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3bb7b01b-5d2c-404a-8b99-824e57f58e0c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Corporate card freezes','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3bb7b01b-5d2c-404a-8b99-824e57f58e0c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ed7ba2b9-d3df-4a81-9da4-dd51f75c2ef4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please upload new SCORM files for a training module in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ed7ba2b9-d3df-4a81-9da4-dd51f75c2ef4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '90a37e4d-b6ff-4af4-bd4f-dbe07c055bd7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Third-party payment documentation','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '90a37e4d-b6ff-4af4-bd4f-dbe07c055bd7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b5069826-a8a9-4474-abaf-9d3121c0e690'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to investigate and fix a data sync error between Greenhouse and Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b5069826-a8a9-4474-abaf-9d3121c0e690'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2033dccc-6295-411b-8c0f-22408e0c2322'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Expense categorization guidance','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2033dccc-6295-411b-8c0f-22408e0c2322'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '56ce3c3c-8f58-461f-9d2e-8aa068e6ea1a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please manually add users to an instructor-led training roster in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '56ce3c3c-8f58-461f-9d2e-8aa068e6ea1a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0648dde-183e-4965-80a8-26bb78b2d292'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to create an internal transfer offer letter reflecting the new reporting manager','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0648dde-183e-4965-80a8-26bb78b2d292'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '13a5ae56-611a-4a13-8880-41bbf3accf6b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'AP P-Card usage','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '13a5ae56-611a-4a13-8880-41bbf3accf6b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95d56d67-91e9-4eb5-a736-6236ec8d99d5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please reassign a Workday manager review task after a reorganization','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95d56d67-91e9-4eb5-a736-6236ec8d99d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da2fbd1c-2792-4616-8279-fe8d9b97f8af'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please route a Statement of Work Addendum through Scout for signature','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da2fbd1c-2792-4616-8279-fe8d9b97f8af'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eb7d0963-f901-4e8e-988b-0af5f62d0186'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please send the Zoom calendar invites with session details to enrolled training participants','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eb7d0963-f901-4e8e-988b-0af5f62d0186'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd22c98a2-6bf5-4ebb-a59f-e1b98726b6c9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please raise an HR case on my behalf','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd22c98a2-6bf5-4ebb-a59f-e1b98726b6c9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8874e39b-bdd0-4547-9e88-c07058b0857b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update the supervisory organization for an employee in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8874e39b-bdd0-4547-9e88-c07058b0857b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '62b7551e-d8d5-4750-bebe-620f525c7afd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to grant external vendor access to the learning portal in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '62b7551e-d8d5-4750-bebe-620f525c7afd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0b8bdd0c-eecc-42f3-9de5-e78ba4077dce'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I want to submit a request through the HR service catalog','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0b8bdd0c-eecc-42f3-9de5-e78ba4077dce'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '951e3f59-e856-4e1a-80b9-a4c24a27921f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please update the case routing rules in ServiceNow','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '951e3f59-e856-4e1a-80b9-a4c24a27921f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f6d4d8bf-2038-4f28-8a0d-4b9f30be1e6f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to request HR Partner constrained access in Workday for my assigned cost centers','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f6d4d8bf-2038-4f28-8a0d-4b9f30be1e6f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3bac2356-4912-4bce-b7ed-58907aa540c4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to create a dynamic assignment group in Cornerstone for a training rollout','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3bac2356-4912-4bce-b7ed-58907aa540c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3d993ca7-2617-45fb-a37f-71cef823a939'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to grant a contractor access to a ServiceNow assignment group','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3d993ca7-2617-45fb-a37f-71cef823a939'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c03659b5-a624-4028-b3e2-34054de32ca0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'I think I''m being paid less than I should be','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c03659b5-a624-4028-b3e2-34054de32ca0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8259d461-99f6-42fb-b6af-c839e7adb404'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'denied bonus even though I exceeded my goals','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8259d461-99f6-42fb-b6af-c839e7adb404'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd6fa8414-3dd5-4f6c-90bb-cf65e84e3ccf'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'bonus was denied who can I talk to','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd6fa8414-3dd5-4f6c-90bb-cf65e84e3ccf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8f3b6c7c-5d82-47cb-8484-58cbebcf18d5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to add a new supplier to Magnit so I can onboard my contractor','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8f3b6c7c-5d82-47cb-8484-58cbebcf18d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c56b1d4c-de70-499a-81de-feef6590a36f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I want to update my state and federal tax withholding elections in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c56b1d4c-de70-499a-81de-feef6590a36f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8fea153-566a-422c-ab88-8556cfce12d2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to open an HR ticket in ServiceNow','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8fea153-566a-422c-ab88-8556cfce12d2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '775cd6b0-10f3-439c-934f-39ad1073200f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process a one-time spot bonus for a direct report','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '775cd6b0-10f3-439c-934f-39ad1073200f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f5690d44-419d-48cf-b281-a0228d4901c8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to investigate and fix a Workday-to-Cornerstone integration sync issue','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f5690d44-419d-48cf-b281-a0228d4901c8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'beaba920-34c2-42ca-9592-2094fab1888f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process an Oktappreciate point award for employees who delivered a major project','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'beaba920-34c2-42ca-9592-2094fab1888f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '68719139-af72-4d58-b30a-5b9631fdf4aa'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to request temporary badge access for an office visit','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '68719139-af72-4d58-b30a-5b9631fdf4aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '64f09a3b-c190-4880-aa15-f1f761e60e46'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update my direct deposit bank account in Workday for my next paycheck','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '64f09a3b-c190-4880-aa15-f1f761e60e46'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '12688593-58bc-4031-8907-b5d4fc32fb6f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please generate a Greenhouse report showing offer compensation details for recent hires','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '12688593-58bc-4031-8907-b5d4fc32fb6f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f206835-10c6-4b65-a295-16c249bd392c'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Can you create a ServiceNow ticket for me?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f206835-10c6-4b65-a295-16c249bd392c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '501201eb-9402-4a3d-959a-47bc5cfa59f2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to change the author name on a knowledge article','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '501201eb-9402-4a3d-959a-47bc5cfa59f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8326b63a-628f-4afb-a157-7a1a366d1627'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to reassign my direct report''s OARs review task to their previous manager','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8326b63a-628f-4afb-a157-7a1a366d1627'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '47495b0b-dad6-4ed1-9ead-a60bc9e1c4a1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need a letter confirming my active medical and dental benefits for a third party','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '47495b0b-dad6-4ed1-9ead-a60bc9e1c4a1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cd6065f7-59bc-40da-bd1e-f5722fdc08f9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please grant my new team member Workday access for the relevant supervisory organizations','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cd6065f7-59bc-40da-bd1e-f5722fdc08f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0814d10-85c4-4e2c-9748-168075db5c16'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Can you remember what we discussed earlier in this conversation?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0814d10-85c4-4e2c-9748-168075db5c16'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9e156b59-7058-4336-aa8c-347c5a88304c'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Do your answers include citations or source links?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9e156b59-7058-4336-aa8c-347c5a88304c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '56bb5ad6-be37-4628-881e-ed0f93ec0c29'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'When will you add Legal and Finance support?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '56bb5ad6-be37-4628-881e-ed0f93ec0c29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7f436544-6d7d-426c-b964-881bfabc9ae4'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'When is the GA launch?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7f436544-6d7d-426c-b964-881bfabc9ae4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4dd2a549-3039-4ad7-bba6-b9d57ca20eda'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Can you fetch my Workday PTO balance?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4dd2a549-3039-4ad7-bba6-b9d57ca20eda'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '571e8232-4f51-428c-bb8d-5c8ff42ab9cb'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What is Okta One?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '571e8232-4f51-428c-bb8d-5c8ff42ab9cb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '55815a34-f031-4b96-99e7-bd903500105e'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'How does Okta One save employees time?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '55815a34-f031-4b96-99e7-bd903500105e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7a01aaf9-7225-4a7d-850c-7077f6540e43'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Are you a chatbot or something more?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7a01aaf9-7225-4a7d-850c-7077f6540e43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bf6483a4-6219-4945-8ab3-eab509120445'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Do I need to re-authenticate to use the Workday tools?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bf6483a4-6219-4945-8ab3-eab509120445'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '202ed157-4682-4457-a05e-f36eae224490'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Will you have long-term or cross-session memory?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '202ed157-4682-4457-a05e-f36eae224490'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '78f014be-dde1-4479-b933-aadc131a53c9'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Which teams or domains do you cover?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '78f014be-dde1-4479-b933-aadc131a53c9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ee92b21b-5f72-4620-abe5-6c8701eda565'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'How reliable is People Portal ticket creation?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ee92b21b-5f72-4620-abe5-6c8701eda565'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a6e40a67-8c03-433c-b31b-02c6c13ab9a2'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What are your capabilities?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a6e40a67-8c03-433c-b31b-02c6c13ab9a2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cd4c31bf-0a65-4cb7-84bd-89d8d64a7038'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What are you and what do you do?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cd4c31bf-0a65-4cb7-84bd-89d8d64a7038'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e241d39f-6493-4d94-a41c-6f01688bb0aa'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What can you do today?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e241d39f-6493-4d94-a41c-6f01688bb0aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4e580446-93e6-40f3-a344-29492c9f58dc'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What kinds of questions can you answer?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4e580446-93e6-40f3-a344-29492c9f58dc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ca671396-7169-418b-b1cd-c95ba4d3b2ad'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What topics do you support?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ca671396-7169-418b-b1cd-c95ba4d3b2ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '518d2bfb-9bd4-4d4b-adb4-bd4273997f83'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please restore a training module from the archived transcript to the active transcript','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '518d2bfb-9bd4-4d4b-adb4-bd4273997f83'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7a59dafb-1ed5-4baf-896b-8a7166799427'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Will you consolidate the other Slack bots under @OktaOne?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7a59dafb-1ed5-4baf-896b-8a7166799427'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '673b6c6e-a11b-4da4-8b71-d9d5b8402c73'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to change a candidate''s start date in Greenhouse before the offer is routed','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '673b6c6e-a11b-4da4-8b71-d9d5b8402c73'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4730bca4-7946-4f36-96a6-c6a1f31364ed'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please submit an off-cycle payment request to recognize extra effort during a staffing gap','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4730bca4-7946-4f36-96a6-c6a1f31364ed'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e5e9c15d-cadd-4489-9453-f7a421d508a9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to add a custom field to track learner region data in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e5e9c15d-cadd-4489-9453-f7a421d508a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6995a98b-94bc-4006-934f-c7d2432e27a3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please add our new COE to the knowledge group in ServiceNow','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6995a98b-94bc-4006-934f-c7d2432e27a3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1e78dba4-aece-442c-a20d-8e7787df3144'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to create a dynamic distribution audience in The Landing for employees in a specific region','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1e78dba4-aece-442c-a20d-8e7787df3144'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '48fd0da2-34a8-485e-9501-1928eb795df7'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'haven''t received a raise in years who to contact','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '48fd0da2-34a8-485e-9501-1928eb795df7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '33d46140-c44f-42ca-9a73-9f929ff9e87e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'pay equity concern on my team process to address','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '33d46140-c44f-42ca-9a73-9f929ff9e87e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '534bc57b-2742-4c6e-822d-bcac200e957f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'pay disparity between me and coworkers','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '534bc57b-2742-4c6e-822d-bcac200e957f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '280af5e4-5ac4-47d0-9cc0-7f8e193cbc2f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'compensation review or salary escalation request','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '280af5e4-5ac4-47d0-9cc0-7f8e193cbc2f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '590e1b2e-4d3d-46c5-b0c9-1a6db8469e89'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'raise request denied who do I escalate to','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '590e1b2e-4d3d-46c5-b0c9-1a6db8469e89'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b80c8e91-b1f2-486e-b767-526244f92bd8'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'compensation dispute or pay grievance','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b80c8e91-b1f2-486e-b767-526244f92bd8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1a11bb0e-be9c-482c-ba8a-11e76f3c6244'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'whistleblower reports','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1a11bb0e-be9c-482c-ba8a-11e76f3c6244'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '897e67d8-9bc5-4c57-a780-e14d71273885'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'ethics and conflict of interest disclosures','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '897e67d8-9bc5-4c57-a780-e14d71273885'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '04f42824-57a6-4734-aac7-280f0b464add'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'conflict of interest disclosure regarding a vendor','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '04f42824-57a6-4734-aac7-280f0b464add'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '00bbc6ef-6bc9-4870-9f9b-1c7405bf1dc2'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Okta policy on conflicts of interest','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '00bbc6ef-6bc9-4870-9f9b-1c7405bf1dc2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '905356d6-7e12-4dd0-b082-54b0b7d60ddc'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'ethics violation anonymous report','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '905356d6-7e12-4dd0-b082-54b0b7d60ddc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd6df7e14-af05-4769-85f9-571214ff8338'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'outside investments conflict of interest','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd6df7e14-af05-4769-85f9-571214ff8338'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '813b3c39-bcbf-48b8-9011-3cf4407d771f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'reporting something illegal on my team','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '813b3c39-bcbf-48b8-9011-3cf4407d771f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1219d4a0-25e1-49e3-8b91-2b8cd3b58cc0'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Will you be able to run multi-step workflows autonomously?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1219d4a0-25e1-49e3-8b91-2b8cd3b58cc0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5e471d36-a16f-4851-a157-a949b6efe071'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Are you going to integrate with Slack?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5e471d36-a16f-4851-a157-a949b6efe071'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ff7d68f-ad0f-4492-b108-aefe5a653acc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please run a formal salary assessment for an employee changing job families','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ff7d68f-ad0f-4492-b108-aefe5a653acc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4617e6fc-d466-4f63-a0e7-5d2c7f18234b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'legal compliance hotline anonymous contact','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4617e6fc-d466-4f63-a0e7-5d2c7f18234b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ad3cc434-6171-4403-bcfa-9342c872db55'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'vendor breaking the law data privacy report','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ad3cc434-6171-4403-bcfa-9342c872db55'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '081cff0f-343f-4e79-9ef7-9cd48e3fd08e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'whistleblower protections and policy','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '081cff0f-343f-4e79-9ef7-9cd48e3fd08e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9bb605e7-573e-40dc-b56b-fcaed326fb6e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'report an ethics concern anonymously','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9bb605e7-573e-40dc-b56b-fcaed326fb6e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0ea32dd-77c8-48ee-bd38-eb6da159bb18'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'act as a whistleblower on something I witnessed','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0ea32dd-77c8-48ee-bd38-eb6da159bb18'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '105c60b9-ffe2-4a2c-8383-7f5ffb3e2644'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'discrimination and harassment complaints','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '105c60b9-ffe2-4a2c-8383-7f5ffb3e2644'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '54177994-12bd-4262-b2a5-bc5b2f3ba984'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'file a complaint about discriminatory behavior','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '54177994-12bd-4262-b2a5-bc5b2f3ba984'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '731ae80f-f7ac-48f5-a14e-50ed17857ce1'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'When will persistent Workday authentication be available?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '731ae80f-f7ac-48f5-a14e-50ed17857ce1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd4255698-00a4-42af-82fb-19aa6276b7ad'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Can you help with IT, People Ops, travel, and expenses?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd4255698-00a4-42af-82fb-19aa6276b7ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a2eb916-6ad8-498b-91ed-adaeee3b1b7b'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What is your routing accuracy?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a2eb916-6ad8-498b-91ed-adaeee3b1b7b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9d7e3cfa-0bff-4a31-874a-1f41d84702b9'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What is the Customer Zero launch?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9d7e3cfa-0bff-4a31-874a-1f41d84702b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '88873634-04e2-4374-9488-dab33d239581'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to rescind peer feedback I accidentally submitted for the wrong person','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '88873634-04e2-4374-9488-dab33d239581'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7f2dc0d2-e375-4882-b7eb-9ad146d109c3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to fix a stuck workflow task in ServiceNow','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7f2dc0d2-e375-4882-b7eb-9ad146d109c3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4c1655e2-e63e-4ecf-ab76-e833eac91e81'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need a business travel invitation letter for an upcoming office visit','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4c1655e2-e63e-4ecf-ab76-e833eac91e81'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '296ba29c-c9e8-46f0-98fb-3e35a0fc3712'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit a government ID documentation update in Workday for review','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '296ba29c-c9e8-46f0-98fb-3e35a0fc3712'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '09228162-d305-4c72-b364-e1f4310d7b5a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please update the shipping address for a contractor''s YubiKey delivery','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '09228162-d305-4c72-b364-e1f4310d7b5a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1d43bdbd-c877-442d-aa96-4b68c7f883b0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please grant me badge access to an office location','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1d43bdbd-c877-442d-aa96-4b68c7f883b0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f10746f8-1bca-4f10-8e6a-dc5bfaf4aae3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to turn off reminder emails for the Board of Directors compliance training in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f10746f8-1bca-4f10-8e6a-dc5bfaf4aae3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e2d5d6cb-8393-422f-8310-8d318bc33213'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update the shipping address for a new hire''s laptop and YubiKey before they arrive','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e2d5d6cb-8393-422f-8310-8d318bc33213'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8c6a8b97-51a2-430e-a892-befcbff81af1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to manually mark a training as complete for an employee in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8c6a8b97-51a2-430e-a892-befcbff81af1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '05f9e89c-c79c-4740-8e44-d2dfb933ee1f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please deactivate an obsolete catalog form in ServiceNow','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '05f9e89c-c79c-4740-8e44-d2dfb933ee1f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c1360913-8ddc-4561-81c5-eb7b797cd88a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please update the supervisory organization for a contractor in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c1360913-8ddc-4561-81c5-eb7b797cd88a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '49f034cc-f8e7-4550-a4c1-df57842c42e6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to manually offboard a suspended contractor account in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '49f034cc-f8e7-4550-a4c1-df57842c42e6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ceb15645-979c-44ad-bee7-33abfdf5e50c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update a contractor''s personal email address for YubiKey setup','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ceb15645-979c-44ad-bee7-33abfdf5e50c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '08cf4441-0957-4c3c-b9bd-f5f17aa53485'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to adjust compensation figures on a candidate''s offer before routing to FP&A','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '08cf4441-0957-4c3c-b9bd-f5f17aa53485'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '394adf38-ef75-4a3c-94ae-c50d7616f37c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'experiencing harassment from a colleague how to report','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '394adf38-ef75-4a3c-94ae-c50d7616f37c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5778bb70-f771-490a-accd-96cbf529b328'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please investigate a Voluntary Termination workflow bug in ServiceNow','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5778bb70-f771-490a-accd-96cbf529b328'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '83448607-e433-4b3a-b6ff-87b92873e786'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I received the Okta Voice email but the link says I don''t have permission, please fix this','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '83448607-e433-4b3a-b6ff-87b92873e786'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fa84479f-ef63-4477-a31f-caaba59c7bf8'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Can you open an IT or People Portal ticket from our conversation?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fa84479f-ef63-4477-a31f-caaba59c7bf8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd255fd34-8fcb-4cf9-9adc-d36cc262413d'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Why does Okta One exist?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd255fd34-8fcb-4cf9-9adc-d36cc262413d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '58fc5350-0ffa-4b00-9883-41ac0dbebd33'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'What is the vision behind Okta One?','utterance'::public."utterance_type_enum",'2026-07-15 16:50:38.442763+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 16:50:38.442763+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '58fc5350-0ffa-4b00-9883-41ac0dbebd33'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '46367fe8-33dd-4b17-b123-6d469b985326'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Okta One identity','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '46367fe8-33dd-4b17-b123-6d469b985326'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6d6482e9-9675-4571-ad85-ca12506cca73'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'assistant capabilities','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6d6482e9-9675-4571-ad85-ca12506cca73'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81d145d2-7608-48cb-945b-e4d0906a9ff1'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'current limitations','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81d145d2-7608-48cb-945b-e4d0906a9ff1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6d11ce3d-c425-41b9-96d0-251bb98cd30d'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'product roadmap','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6d11ce3d-c425-41b9-96d0-251bb98cd30d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd633d2a5-023e-4956-a977-1b9092077d1c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to pull forward a contractor''s start date for an early onboarding session','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd633d2a5-023e-4956-a977-1b9092077d1c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e97e891b-b432-4688-be6a-f10e98f28051'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please create an employment letter for a visa appointment or immigration document request','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e97e891b-b432-4688-be6a-f10e98f28051'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd3d5f2a3-2715-4962-8a49-76f67bb6ab72'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to add a new agency or supplier to the Magnit platform','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd3d5f2a3-2715-4962-8a49-76f67bb6ab72'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '168cdec7-8dde-435c-979e-70b2b799fb44'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please process the probation period review for a new employee in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '168cdec7-8dde-435c-979e-70b2b799fb44'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74260cc9-162e-4c9f-8fe8-075daf864a24'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please move a group of contractors to a different manager or supervisory org in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74260cc9-162e-4c9f-8fe8-075daf864a24'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c653e6f8-a8a8-4762-9843-2fca320c9ad0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit a salary range assessment request for a new or reclassified role','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c653e6f8-a8a8-4762-9843-2fca320c9ad0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a0dfbb8a-e3dc-4343-8c26-23eb418a5fb7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit an Oktappreciate request with written director approval attached','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a0dfbb8a-e3dc-4343-8c26-23eb418a5fb7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5d444aa-7d79-40fe-8982-e913c451e713'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please pull a department codes and office locations export for event logistics planning','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5d444aa-7d79-40fe-8982-e913c451e713'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '938e3a05-32aa-4c53-8986-d9c4705fab9a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need a work anniversary roster report for my team','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '938e3a05-32aa-4c53-8986-d9c4705fab9a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3cfedc0-e4b3-463e-8205-d4de7548ddf0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please grant me Cornerstone admin access to upload SCORM files','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3cfedc0-e4b3-463e-8205-d4de7548ddf0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2bea5c9a-9318-4878-9873-04a166c48e68'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Please activate the I-9 task that is missing from my People Portal dashboard','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2bea5c9a-9318-4878-9873-04a166c48e68'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4bc369d6-04f9-4fe8-81ef-e38f52110221'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update an employee''s legal name and align their primary email address','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4bc369d6-04f9-4fe8-81ef-e38f52110221'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '182dd74c-bfb4-4ee0-8470-4aea9d5f544e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to request AV support and catering for an office event','utterance'::public."utterance_type_enum",'2026-07-16 20:19:14.799653+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:19:14.799653+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '182dd74c-bfb4-4ee0-8470-4aea9d5f544e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '15de7497-aaf8-445e-83e1-9ff9e4f80950'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'HR case management','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '15de7497-aaf8-445e-83e1-9ff9e4f80950'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e7529c28-5d41-4921-8f9b-a29adce6b907'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'ServiceNow HR tickets','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e7529c28-5d41-4921-8f9b-a29adce6b907'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '04cedacf-9c4f-4874-a8b2-06467576c94c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'employee referral bonus','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '04cedacf-9c4f-4874-a8b2-06467576c94c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e3b599bd-647f-4cd0-9076-fd74a39fdcc2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'accommodation requests','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e3b599bd-647f-4cd0-9076-fd74a39fdcc2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'adb6a0cd-496e-4767-8f47-c803ad43f8e7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'employee relations','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'adb6a0cd-496e-4767-8f47-c803ad43f8e7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '624a735d-5133-4277-8341-ce93ca881d3f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up Slack Connect with an external partner?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '624a735d-5133-4277-8341-ce93ca881d3f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '364647f2-8ef8-4077-99d3-ab159ed96ef6'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'supported topics','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '364647f2-8ef8-4077-99d3-ab159ed96ef6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b22bc5d-dd05-4aa6-a793-4c0e2c59c993'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'answer accuracy','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b22bc5d-dd05-4aa6-a793-4c0e2c59c993'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f9c12af8-ef32-460f-ac50-ffd8dee47ab1'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Workday integration','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f9c12af8-ef32-460f-ac50-ffd8dee47ab1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f7c9c21f-e001-493f-8992-0728d5ea51a9'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'ServiceNow ticket creation','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f7c9c21f-e001-493f-8992-0728d5ea51a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '416c32c2-bc5e-4971-8b01-f311bbd839b2'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'People Portal tickets','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '416c32c2-bc5e-4971-8b01-f311bbd839b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a13242b5-d491-4abb-b32c-5d9de11d19a7'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'beta features','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a13242b5-d491-4abb-b32c-5d9de11d19a7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cef9a3b8-5093-4532-a5d7-caffbcb4859b'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'general availability launch','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cef9a3b8-5093-4532-a5d7-caffbcb4859b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e999052-101a-45b0-989f-25680bf7d220'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'memory and context','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e999052-101a-45b0-989f-25680bf7d220'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c453be36-93f6-4fbc-aa5e-e898e08522ef'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'agentic workflows','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c453be36-93f6-4fbc-aa5e-e898e08522ef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a50f8c62-128d-4df6-81a5-ead63665bc98'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'Slack bot integration','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a50f8c62-128d-4df6-81a5-ead63665bc98'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3c559b69-1c4c-4b14-a736-927053f7329f'::uuid,'bcc2420f-f8e2-449a-8a56-df097094d5a8'::uuid,'employee request routing','topic'::public."utterance_type_enum",'2026-07-15 16:51:46.722835+05:30','system','system','2026-07-15 16:51:46.722835+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3c559b69-1c4c-4b14-a736-927053f7329f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b127b0fc-7c00-4161-8872-48146865a17e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'group membership management','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b127b0fc-7c00-4161-8872-48146865a17e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7a5ae0a3-dc0d-4fff-b8d5-e62369824ba0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'user provisioning','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7a5ae0a3-dc0d-4fff-b8d5-e62369824ba0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0769d615-d7b3-4f0b-9a32-d6a5c659fb9d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'employment verification','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0769d615-d7b3-4f0b-9a32-d6a5c659fb9d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1c034e53-0e36-4ae0-9b6a-48c5617c4410'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'racial bias in promotion decisions on my team','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1c034e53-0e36-4ae0-9b6a-48c5617c4410'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '66633844-26b0-40d9-8a86-8a7d7fa87c53'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'excluded from meetings because of my gender','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '66633844-26b0-40d9-8a86-8a7d7fa87c53'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ebc5ecb9-1464-4e33-ab1c-476ddea003f5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'workplace misconduct reporting','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ebc5ecb9-1464-4e33-ab1c-476ddea003f5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e42ed190-0999-4b03-ae17-468c9889f3d8'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'sexist comment in a meeting how to report misconduct','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e42ed190-0999-4b03-ae17-468c9889f3d8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f8a1a222-d91f-419e-8f59-0b750516ff62'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'disparaging remarks about my ethnicity from manager','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f8a1a222-d91f-419e-8f59-0b750516ff62'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da993c7c-82b3-44b8-a255-797b2dad7444'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'disparate treatment on high-visibility projects','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da993c7c-82b3-44b8-a255-797b2dad7444'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1f3df531-943a-473d-a98d-bb51f5c9bb35'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'insensitive joke about my national origin','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1f3df531-943a-473d-a98d-bb51f5c9bb35'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f2fb3615-3e92-464f-a31b-cc509da70dab'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'sexually explicit messages from colleague on Slack','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f2fb3615-3e92-464f-a31b-cc509da70dab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bce54db7-69fc-460c-9eed-2445674a2abd'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'unwanted physical contact from senior leader at company events','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bce54db7-69fc-460c-9eed-2445674a2abd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '40844099-ca53-4998-910a-f4b4c1eb7275'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'passed over for promotion suspected agism','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '40844099-ca53-4998-910a-f4b4c1eb7275'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fc8bc00f-515a-41d0-8942-317ed5f27857'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'agist comment during meeting concern about hiring practices','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fc8bc00f-515a-41d0-8942-317ed5f27857'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7de6ff02-4ec8-4d82-992d-138bea4e2e66'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'different treatment from peers feeling unfairly targeted','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7de6ff02-4ec8-4d82-992d-138bea4e2e66'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a568218b-52fe-43d1-95e5-c5f8f9f0ac88'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'different treatment from manager compared to team','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a568218b-52fe-43d1-95e5-c5f8f9f0ac88'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b29d0d15-3495-40d9-954d-508abe884b18'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'perpetrator investigation process during harassment claim','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b29d0d15-3495-40d9-954d-508abe884b18'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9ccdbe15-f92e-4fdd-832f-3c14473d7673'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'what happens to perpetrator during investigation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9ccdbe15-f92e-4fdd-832f-3c14473d7673'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1b5d95e9-d297-4256-ad09-768d159de26b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'bullying and retaliation concerns','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1b5d95e9-d297-4256-ad09-768d159de26b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bb2c7083-8962-4cee-a60d-4afc74083ae4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'bullied by coworker fear of retaliation for reporting','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bb2c7083-8962-4cee-a60d-4afc74083ae4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3a5ceb2-a167-46b0-a4b8-bcbbb3f173d4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'abusive manager hostile work environment','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3a5ceb2-a167-46b0-a4b8-bcbbb3f173d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d9b38e2-6067-4ad2-86c5-1edfaf520052'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'supervisor victimizing junior staff by yelling','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d9b38e2-6067-4ad2-86c5-1edfaf520052'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '50d4b670-7beb-4719-a8c9-01c76b1324e1'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'toxic team environment needing HR support','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '50d4b670-7beb-4719-a8c9-01c76b1324e1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2ccae48b-2d89-47ca-a582-4856946c8663'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'victim of inappropriate prank in office','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2ccae48b-2d89-47ca-a582-4856946c8663'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81d7f671-f05e-4598-8815-8f295bcc9915'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'manager being abusive hostile environment what can I do','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81d7f671-f05e-4598-8815-8f295bcc9915'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9f7ae15d-dde6-40ca-9540-6ebff6135ba3'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'bullied for months worried about retaliation if I report','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9f7ae15d-dde6-40ca-9540-6ebff6135ba3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0dac7fef-486f-44e6-889e-f51397c2bd20'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'workplace violence and threats','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0dac7fef-486f-44e6-889e-f51397c2bd20'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '83542a97-02b9-4406-8778-d67a4defdd09'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'verbal threat from a colleague after heated meeting','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '83542a97-02b9-4406-8778-d67a4defdd09'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c720fb05-df47-4899-a040-fa409a4497a7'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'joke about workplace violence made me uncomfortable','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c720fb05-df47-4899-a040-fa409a4497a7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b8abe983-ed47-4ae6-b4b3-b41f6bb57982'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'feeling unsafe in office due to contractor presence','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b8abe983-ed47-4ae6-b4b3-b41f6bb57982'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '288f4b9e-a2bf-41f3-8832-cfe8edd94f93'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'safety concern about a coworker in the workplace','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '288f4b9e-a2bf-41f3-8832-cfe8edd94f93'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ca3b1b3e-51df-4e97-a2e2-700b8355c6d3'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'workplace conflict with manager','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ca3b1b3e-51df-4e97-a2e2-700b8355c6d3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '801b829c-b08c-4dfc-95c5-25bfb4d31b74'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'unresolved conflict with my manager support available','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '801b829c-b08c-4dfc-95c5-25bfb4d31b74'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9d952304-de40-4a9c-9d48-39a884859a23'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'ongoing manager conflict cannot resolve alone','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9d952304-de40-4a9c-9d48-39a884859a23'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a43cb605-6254-4885-8ade-7595944cc4d3'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'interpersonal conflict with manager needing HR support','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a43cb605-6254-4885-8ade-7595944cc4d3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '27b63fdb-40c5-4c46-aefd-4ee5f9998b34'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'policy violation reporting and investigations','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '27b63fdb-40c5-4c46-aefd-4ee5f9998b34'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '37dcc84f-0714-4074-a93c-2d3522b68e32'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'seen a policy violation who to contact','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '37dcc84f-0714-4074-a93c-2d3522b68e32'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0d9c83a-e641-49e0-a597-a62b84482904'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'code of conduct violation accepting large gifts from clients','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0d9c83a-e641-49e0-a597-a62b84482904'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '01e9a835-d343-4b85-8179-9d48ce84a349'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'deliberate noncompliance with security policies by team member','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '01e9a835-d343-4b85-8179-9d48ce84a349'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '62deaa3a-5171-452b-a915-af4f4bf2f69e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'escalate toxic team member above manager','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '62deaa3a-5171-452b-a915-af4f4bf2f69e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7239af3a-c536-4bdd-a46e-5f0723281b57'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'serious concern about vendor treatment by manager','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7239af3a-c536-4bdd-a46e-5f0723281b57'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2445d1f1-b76c-4a9c-b820-27516a1c2874'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'report internal policy noncompliance','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2445d1f1-b76c-4a9c-b820-27516a1c2874'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f845ddfb-8df6-46fb-a3e3-138ff9ac31b6'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'HIPAA and medical privacy violations','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f845ddfb-8df6-46fb-a3e3-138ff9ac31b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7b9006b6-a103-4567-b32b-51afc0a9df4a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'manager asked for medical records HIPAA concern','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7b9006b6-a103-4567-b32b-51afc0a9df4a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e72194a9-d9f5-475f-98e3-505c0f494dfe'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'medical privacy breach by manager','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e72194a9-d9f5-475f-98e3-505c0f494dfe'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a4b96a7d-ccf7-47c3-8219-a1efac21f0c8'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'suspected HIPAA violation at work','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a4b96a7d-ccf7-47c3-8219-a1efac21f0c8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0bfb3fc6-a4fb-4185-ade4-4408db25f00c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'rehire eligibility','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0bfb3fc6-a4fb-4185-ade4-4408db25f00c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '202927d2-ef5b-48f4-9888-266b67fcfd91'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'interviewing former Okta employee check rehire eligibility','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '202927d2-ef5b-48f4-9888-266b67fcfd91'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '47a43945-9804-4ed5-9488-7ab515900074'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'boomerang candidate good standing check submission','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '47a43945-9804-4ed5-9488-7ab515900074'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '54b1928d-94a5-43ba-8dd7-cbda7d77be61'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'transfer eligibility for internal candidate','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '54b1928d-94a5-43ba-8dd7-cbda7d77be61'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6820fe70-257a-4162-bbc7-d9f3194b79b5'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'factors determining good standing for boomerang hire','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6820fe70-257a-4162-bbc7-d9f3194b79b5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '40d79d75-9c99-4803-9c76-142a261aa036'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'benefits enrollment errors','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '40d79d75-9c99-4803-9c76-142a261aa036'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2fe880c0-9c2a-46fb-aae0-7682f45e39c0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Employee Benefits During Unpaid Leave','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2fe880c0-9c2a-46fb-aae0-7682f45e39c0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ac7882a-162a-418d-a0c0-5111c24230f5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is the office WiFi network name and password?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ac7882a-162a-418d-a0c0-5111c24230f5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c20e1929-1daf-4a86-9046-725987815e5c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who do I contact to suspend an employee''s access right away?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c20e1929-1daf-4a86-9046-725987815e5c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2b16863e-70ec-4de7-a652-d44b290f7d42'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request urgent account suspension?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2b16863e-70ec-4de7-a652-d44b290f7d42'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '78e1f885-1e57-42c3-8815-d200fffd5576'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need a new monitor','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '78e1f885-1e57-42c3-8815-d200fffd5576'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6d3f2ba5-c287-4d4d-b5be-3d1793a3df43'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Laptop keyboard is broken','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6d3f2ba5-c287-4d4d-b5be-3d1793a3df43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd81fd84e-1c9f-4bb6-b718-e0eab58333ff'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Workday data corrections','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd81fd84e-1c9f-4bb6-b718-e0eab58333ff'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f6426661-b07a-42e1-87b1-05f772ee035d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'benefits continuation during unpaid leave of absence','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f6426661-b07a-42e1-87b1-05f772ee035d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '18c3777d-8efc-4601-be89-aada5b64f6de'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'missed enrollment deadline because system was down exception','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '18c3777d-8efc-4601-be89-aada5b64f6de'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4b1903e5-2e47-47cc-8258-fb0aab871249'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'account locked cannot complete open enrollment urgent','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4b1903e5-2e47-47cc-8258-fb0aab871249'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '32953483-3cf3-40fe-830f-9554b8db0a1f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'child aging out of health plan outside 30-day window','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '32953483-3cf3-40fe-830f-9554b8db0a1f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8d8d39d3-0356-4635-8ddf-dd09b27997d0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'qualifying life event portal frozen cannot update benefits','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8d8d39d3-0356-4635-8ddf-dd09b27997d0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8914399c-4839-4d38-9c6b-6ff8b1e8bb21'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'contractor profile management','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8914399c-4839-4d38-9c6b-6ff8b1e8bb21'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bc1b6829-9f02-4102-a512-1208ca6ebf85'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'disabled child remain on health plan after turning 26','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bc1b6829-9f02-4102-a512-1208ca6ebf85'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bef14cd0-d049-4839-8165-b94da28c67e6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Printer not working','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bef14cd0-d049-4839-8165-b94da28c67e6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '57c2f632-8066-4da9-b8f4-865beb25284a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you help me with a tech issue?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '57c2f632-8066-4da9-b8f4-865beb25284a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cb7d53ff-84f1-4f2e-9cc4-502992edf5e6'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retroactive enrollment after marriage forgot to update Workday','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cb7d53ff-84f1-4f2e-9cc4-502992edf5e6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5218859d-b46e-4410-8154-d91043d6284f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'mid-year benefits change exception request','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5218859d-b46e-4410-8154-d91043d6284f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '550af74d-92e6-4607-98fd-7ee52ea50b6c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'international travel policy','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '550af74d-92e6-4607-98fd-7ee52ea50b6c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'aae11409-1f4a-4a3b-83c5-e8c769abbdbd'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'tax-advantaged account over-contributions','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'aae11409-1f4a-4a3b-83c5-e8c769abbdbd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e488b229-aca4-4f4e-b07c-574f65ca6831'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'HSA over-contribution over IRS maximum','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e488b229-aca4-4f4e-b07c-574f65ca6831'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '609df2f7-7885-4bc5-9caf-7522b7a5b5c0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'FSA exceeded contribution limit retroactive refund','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '609df2f7-7885-4bc5-9caf-7522b7a5b5c0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd86c84a1-0d59-4ed9-a57f-a8023a17530d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'401k over-contribution refund of excess contributions','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd86c84a1-0d59-4ed9-a57f-a8023a17530d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '84e93c54-b7dc-4285-a766-037abef7d43c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'excess contribution correction request','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '84e93c54-b7dc-4285-a766-037abef7d43c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9a8fdee3-a042-4596-8567-8e19cad236ce'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can''t access internal sites from home','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9a8fdee3-a042-4596-8567-8e19cad236ce'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '188bafd8-830b-426f-ab75-dbbf62d79353'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'VPN keeps disconnecting','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '188bafd8-830b-426f-ab75-dbbf62d79353'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2f33443b-ca63-4f84-8c74-e1ac24179136'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need Slack installed on my laptop','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2f33443b-ca63-4f84-8c74-e1ac24179136'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a16ae93f-d71b-4ea5-b1d9-e68d067ae1b0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I order new equipment?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a16ae93f-d71b-4ea5-b1d9-e68d067ae1b0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1772a5ff-6593-4ad1-98ad-23b757580cca'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My laptop won''t turn on','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1772a5ff-6593-4ad1-98ad-23b757580cca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc9f56c4-4d17-49b8-bb5e-862b4089913b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I have an IT issue','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc9f56c4-4d17-49b8-bb5e-862b4089913b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2550b7d9-a3c7-4d58-9ecc-5280fa5c017a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I get a license for Adobe Creative Cloud?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2550b7d9-a3c7-4d58-9ecc-5280fa5c017a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5ab9df9a-75c7-40ba-ac07-34bd81d6f40e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Software installation request','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5ab9df9a-75c7-40ba-ac07-34bd81d6f40e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a7c98401-1a77-4d75-89cc-4cde693902e4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need access to Jira','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a7c98401-1a77-4d75-89cc-4cde693902e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95585d67-8da1-4b66-a31d-0791c3b80339'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I install Zoom?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95585d67-8da1-4b66-a31d-0791c3b80339'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd2b3745b-5182-4378-b2e5-180edaf6ff6a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Request access to Salesforce','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd2b3745b-5182-4378-b2e5-180edaf6ff6a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2eff5ca7-8f01-413d-9b54-af2f4dea78b8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Open a helpdesk ticket','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2eff5ca7-8f01-413d-9b54-af2f4dea78b8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '26bbe11c-1bb3-487d-8d70-8946ea319a20'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I reset my Okta password?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '26bbe11c-1bb3-487d-8d70-8946ea319a20'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bfbac49f-ad2a-44ce-a982-5781472897a5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'BT support question','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bfbac49f-ad2a-44ce-a982-5781472897a5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bf686d51-7799-4cd7-af5f-9f4412732cd9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who do I contact for IT help?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bf686d51-7799-4cd7-af5f-9f4412732cd9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '32550fe6-3fdf-42a4-ba0b-9e0efb97301d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up my new laptop?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '32550fe6-3fdf-42a4-ba0b-9e0efb97301d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '301736d2-eeca-4bd4-98a7-7290ef321366'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I forgot my password','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '301736d2-eeca-4bd4-98a7-7290ef321366'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5b150cc0-dc3a-4065-a093-6dcc6a65383e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My account is locked out','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5b150cc0-dc3a-4065-a093-6dcc6a65383e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '31e0c1c4-8aee-41ca-aabc-3c6d9c60b902'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Reset my AD password','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '31e0c1c4-8aee-41ca-aabc-3c6d9c60b902'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1f2b82a3-17e2-4646-b1c0-497a76165b71'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'benefits portal SSO issues','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1f2b82a3-17e2-4646-b1c0-497a76165b71'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e1e3a440-2250-47a3-957d-7d7b4edf04c4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'SSO not working locked out of benefits portal','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e1e3a440-2250-47a3-957d-7d7b4edf04c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '28e3bac6-3cc0-4a28-aba2-7ca15d1fca94'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'system shows me as ineligible for benefits data sync issue','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '28e3bac6-3cc0-4a28-aba2-7ca15d1fca94'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '16c2546f-0cd5-4d38-a529-fb80b0d82a09'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'voluntary employee resignation submission','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '16c2546f-0cd5-4d38-a529-fb80b0d82a09'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5f151948-fc8c-412c-8032-96ca62703376'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'FNU legal name mismatch external HR portals','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5f151948-fc8c-412c-8032-96ca62703376'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3256cf2b-0f35-4980-a72c-c50b273718a6'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retirement contribution reporting issues','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3256cf2b-0f35-4980-a72c-c50b273718a6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ea661b56-6cd2-4590-a120-4d17d9e94561'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retirement portal file feed delay contributions not showing','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ea661b56-6cd2-4590-a120-4d17d9e94561'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '111c81ed-2479-4536-84a7-3cfc9ac2f81e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'file feed sync error to retirement portal','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '111c81ed-2479-4536-84a7-3cfc9ac2f81e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e82238a0-7226-400c-a10c-8047090343f9'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'recent 401k contributions missing from portal','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e82238a0-7226-400c-a10c-8047090343f9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2a4fce06-b116-4f22-926c-4132922a5158'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retirement plan file feed sync issue','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2a4fce06-b116-4f22-926c-4132922a5158'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2382c2bd-7636-483b-b092-86eb412b9325'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'medical leave coordination','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2382c2bd-7636-483b-b092-86eb412b9325'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '08f7e7c1-991e-4ce1-958c-aa514a05e3fc'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'overpayment recovery','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '08f7e7c1-991e-4ce1-958c-aa514a05e3fc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2331f87d-f0e8-4bb9-8da6-dc848accdd2e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'parental leave state benefits top-up pay coordination','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2331f87d-f0e8-4bb9-8da6-dc848accdd2e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4b2c1740-bf5b-4a63-82d4-987c29dc1467'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'partial days sick time on approved leave pay impact','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4b2c1740-bf5b-4a63-82d4-987c29dc1467'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '52aeb53c-63ca-4c43-adc2-ebe1d9a9d7a0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'overpaid during leave HR asking for repayment wire transfer','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '52aeb53c-63ca-4c43-adc2-ebe1d9a9d7a0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95dbddf9-7ef7-4600-96a3-2342ceb92de6'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'top-up pay alongside government benefits','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95dbddf9-7ef7-4600-96a3-2342ceb92de6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2822f5b9-95e2-4754-937a-fb933842b134'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'medical and dental claim denials','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2822f5b9-95e2-4754-937a-fb933842b134'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77e94b18-9309-4905-89b8-9f8e472e43a4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'continuity of care and prior authorization','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77e94b18-9309-4905-89b8-9f8e472e43a4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '958095f4-3926-44d7-b503-f0727499eca0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'continuity of care coverage while new doctor gets in-network','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '958095f4-3926-44d7-b503-f0727499eca0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '12a870d1-ef27-4b4c-911b-62e8f2e16cec'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'prior authorization rejected dispute','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '12a870d1-ef27-4b4c-911b-62e8f2e16cec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0fb7d5b6-a3f1-45af-8df7-0644a0158404'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'secondary insurance coordination of benefits problem','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0fb7d5b6-a3f1-45af-8df7-0644a0158404'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3537c995-7cc7-4167-8177-413847102ddf'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'hospital contract dispute with insurance carrier network risk','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3537c995-7cc7-4167-8177-413847102ddf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d9c7f89-cb0e-4804-b54c-542a3b77907d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'medical claim denied want to appeal decision','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d9c7f89-cb0e-4804-b54c-542a3b77907d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0af90a72-cef7-4530-a448-2eab4e8299df'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'dental claim denial pre-approved procedure','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0af90a72-cef7-4530-a448-2eab4e8299df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '378eae5b-b080-4010-860d-80c7dab9109d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'dependent denied coverage emergency room visit','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '378eae5b-b080-4010-860d-80c7dab9109d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0260b715-779f-48cd-9de2-c5888a2525c9'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'ongoing claim issue health provider refusing to fix','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0260b715-779f-48cd-9de2-c5888a2525c9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fd8e5ed7-1a28-45b7-8819-a60ef0e94288'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'EMEA benefit restrictions','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fd8e5ed7-1a28-45b7-8819-a60ef0e94288'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4bba1b91-1dad-4d2f-8ac3-2862618ac08d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Netherlands monthly stipend not active','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4bba1b91-1dad-4d2f-8ac3-2862618ac08d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '171f0434-6acb-4fb0-b0be-1a537dd41066'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Spain pension contribution cancellation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '171f0434-6acb-4fb0-b0be-1a537dd41066'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ad2baf4-1b01-484b-ad21-cab664a60c14'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'France Travail registration HR support','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ad2baf4-1b01-484b-ad21-cab664a60c14'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2c21d6d7-ea3c-4d2c-bf39-65e80bf9f0c4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I show my phone number in my Slack profile so my team can see it?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2c21d6d7-ea3c-4d2c-bf39-65e80bf9f0c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6c939279-83be-4b29-857f-ec473278b291'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need to add an external person to my Slack channel.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6c939279-83be-4b29-857f-ec473278b291'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cb0a0907-acea-47b7-aa6b-f3ecb2827314'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How can I change my Slack username?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cb0a0907-acea-47b7-aa6b-f3ecb2827314'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '45fa5231-b1cb-46ee-8833-ddd21742e125'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'approval workflow errors','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '45fa5231-b1cb-46ee-8833-ddd21742e125'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '605a97d5-4f2d-4ec3-92d6-36e4e724923e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you help pull a list of all Slack channels containing a specific keyword in the name across the organization, including whether each is active or archived? I do not have the permissions to do this myself.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '605a97d5-4f2d-4ec3-92d6-36e4e724923e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d22452d-0932-4298-9758-46893db75d60'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you connect my calendar to Slack?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d22452d-0932-4298-9758-46893db75d60'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '32ff7e87-1b3c-41bd-a65e-119ca7e8d964'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up Gemini Enterprise to enable connectors with third-party apps?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '32ff7e87-1b3c-41bd-a65e-119ca7e8d964'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '298f2d6e-1290-47a8-93cf-b58123e4e282'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where and how can I access the OIG portal?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '298f2d6e-1290-47a8-93cf-b58123e4e282'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b9a3c7ee-40b0-4e8e-98d8-4e76b233c398'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where can I find the Managed Software Center?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b9a3c7ee-40b0-4e8e-98d8-4e76b233c398'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '30169473-4369-480a-85c1-79f96ec5790f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is the best way to install Docker?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '30169473-4369-480a-85c1-79f96ec5790f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b8da1369-e3b6-4daf-bd8e-882d8392f822'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Do you know when MCP servers for Jira and Confluence will be set up?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b8da1369-e3b6-4daf-bd8e-882d8392f822'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '256a5c77-8b91-49e6-8dff-91eac4a86bbc'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am on a new company laptop and a third-party admin site is now prompting me for MFA, but none of my previous methods are recognized since I no longer have my old device. Can my MFA be reset for that account so I can log back in?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '256a5c77-8b91-49e6-8dff-91eac4a86bbc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '62415566-34ff-4529-aab4-f93039ce28df'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I have never logged in before and the instructions require a secret key that I do not have. What should I do?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '62415566-34ff-4529-aab4-f93039ce28df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b623a179-137b-4422-9c7b-a6b7de380574'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I requested access to an internal tool and the ticket was approved, but I still do not see the app on my dashboard.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b623a179-137b-4422-9c7b-a6b7de380574'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7475268f-8c0d-4204-809b-6def23f941bd'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My Adobe Acrobat license is about to expire, or has expired. How do I renew it before it lapses?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7475268f-8c0d-4204-809b-6def23f941bd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43390aae-fd8b-4106-842a-b6a2569fc9ec'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My JetBrains IDE license has disappeared and the grace period is not appearing. Can someone help restore access or trigger the grace period?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43390aae-fd8b-4106-842a-b6a2569fc9ec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3f71dd7d-6d30-421c-8826-bc97c3c285a4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I have a service account that was created for use as a Jira default-assignee or triage user, but it was never activated because the 1Password request needed to set its password was never fulfilled. Can someone help get this account activated and assigned?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3f71dd7d-6d30-421c-8826-bc97c3c285a4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '259f266e-64ae-4994-b738-cfb0d8fcfb8c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request local admin access on my computer?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '259f266e-64ae-4994-b738-cfb0d8fcfb8c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9c06f1d3-15d0-4535-9f83-ba9892f6cade'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get access to atko-scratch?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9c06f1d3-15d0-4535-9f83-ba9892f6cade'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bf2fa403-2877-4029-956e-a13a62696319'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'external collaboration setup','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bf2fa403-2877-4029-956e-a13a62696319'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '42e6e62c-d9eb-4ea4-addf-0889e939c044'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Slack Connect integration','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '42e6e62c-d9eb-4ea4-addf-0889e939c044'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c6d99f4c-766b-4d2c-83c3-d016b3c0eae4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'IT acceptable use policy','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c6d99f4c-766b-4d2c-83c3-d016b3c0eae4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f4926bd3-609b-4bbe-82d3-e568bcd2d5e6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'device security policy','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f4926bd3-609b-4bbe-82d3-e568bcd2d5e6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f7a58c6-ab52-4429-b1ba-a4015ba8d2ea'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'approved applications','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f7a58c6-ab52-4429-b1ba-a4015ba8d2ea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '46e16a6a-109a-4e0d-b9b1-7512edac6255'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Switzerland voluntary AVC contribution SVA Zurich not processed','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '46e16a6a-109a-4e0d-b9b1-7512edac6255'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '719850c9-0b38-4bdc-ba5d-d226520db0ec'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'EMEA supplemental health claim denial notice','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '719850c9-0b38-4bdc-ba5d-d226520db0ec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7d442283-33df-4eff-8a79-84a4d6a33d8e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'international relocation and immigration','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7d442283-33df-4eff-8a79-84a4d6a33d8e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc1b592f-e5a2-4ff2-8137-f280942acd96'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'work visa support for international relocation new role','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc1b592f-e5a2-4ff2-8137-f280942acd96'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd545e4b4-6263-426b-81e3-049bfec2becd'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'software licensing','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd545e4b4-6263-426b-81e3-049bfec2becd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3d45b129-a676-41f1-b814-c92d4e2b5023'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'equipment ordering','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3d45b129-a676-41f1-b814-c92d4e2b5023'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a1ca3a8d-aaee-4097-95c7-646a61bc10e1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'printer support','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a1ca3a8d-aaee-4097-95c7-646a61bc10e1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0930eb47-35e0-4064-aaba-7a0041a50f5e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'voice dictation tools','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0930eb47-35e0-4064-aaba-7a0041a50f5e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5d4a1495-3044-449e-8819-97ce6b9965b3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'plotter printer supplies','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5d4a1495-3044-449e-8819-97ce6b9965b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '27821985-906f-4f63-ae72-f45ace12b413'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'third-party integration requests','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '27821985-906f-4f63-ae72-f45ace12b413'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '55e8075a-865d-4d60-851b-23232e6a76aa'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I can''t log in to my account','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '55e8075a-865d-4d60-851b-23232e6a76aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7daa23d0-c630-4aaf-87f2-bfce0376ed7b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Unlock my account please','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7daa23d0-c630-4aaf-87f2-bfce0376ed7b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8e74345e-b405-46a7-bbaa-5de98f91e325'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'VPN is not connecting','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8e74345e-b405-46a7-bbaa-5de98f91e325'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '907ff6d9-4d01-4b88-9661-159056d0f225'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I connect to the VPN?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '907ff6d9-4d01-4b88-9661-159056d0f225'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7596df69-190a-4aa5-96af-76d7e46ee781'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My internet is not working in the office','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7596df69-190a-4aa5-96af-76d7e46ee781'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc03d245-7e87-42a4-9753-862d7683303c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Network is slow today','utterance'::public."utterance_type_enum",'2026-03-19 20:49:15.343745+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc03d245-7e87-42a4-9753-862d7683303c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '09d63f02-f5d0-47dd-b01f-8d4bf2a19398'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am getting an error submitting a Salesforce quote for approval — can you help?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '09d63f02-f5d0-47dd-b01f-8d4bf2a19398'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'efc3ae1a-7364-48de-8c0f-2e5db17f49be'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'A Salesforce quote approval is stuck and the approver is getting an error — please support.','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'efc3ae1a-7364-48de-8c0f-2e5db17f49be'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bdce715d-6ac5-46e1-ae98-dee572ec200c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need help getting access to a specific application.','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bdce715d-6ac5-46e1-ae98-dee572ec200c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3e72de44-4915-4153-b8bf-9f5e3ee7cada'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need a report of group membership for a pilot program enablement scope.','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3e72de44-4915-4153-b8bf-9f5e3ee7cada'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a376cbef-df70-40f6-ab55-a1d74688b954'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I submit an integration request for a third-party or external tool?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a376cbef-df70-40f6-ab55-a1d74688b954'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ccd35329-d86b-497b-9e61-56841883f42e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I open an IT support ticket for an application issue?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ccd35329-d86b-497b-9e61-56841883f42e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '54d8967c-4102-4d81-8c7c-d97ba1f3dd43'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need application support for a Salesforce error.','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '54d8967c-4102-4d81-8c7c-d97ba1f3dd43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc4483bc-3a99-40e0-9876-2a5d48c51694'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am getting an error approving a record in Salesforce — who can help?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc4483bc-3a99-40e0-9876-2a5d48c51694'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b4046f7d-0a89-430c-8439-c5988d018fe4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request access to an Okta group or application?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b4046f7d-0a89-430c-8439-c5988d018fe4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2465322f-fc4a-4a91-8513-f3985722d53f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who handles license provisioning and activation requests?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2465322f-fc4a-4a91-8513-f3985722d53f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bd7d3006-f164-4d83-be92-806203754232'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you help change the start date on a processed provisioning or purchase order request?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bd7d3006-f164-4d83-be92-806203754232'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7021cda4-8e10-40a7-8e7c-a68a7e564328'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need provisioning support for a Salesforce opportunity.','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7021cda4-8e10-40a7-8e7c-a68a7e564328'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8cf06196-372c-46e6-8454-d890d84f82b8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who do I contact to set up external collaboration or a Slack Connect integration?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8cf06196-372c-46e6-8454-d890d84f82b8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '50e5c031-9dd5-4ea5-92db-bb56ab770ef1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need help troubleshooting an approval workflow error in an application.','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '50e5c031-9dd5-4ea5-92db-bb56ab770ef1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7288bfa6-753c-4796-a4a3-6256ab733959'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is the approval process to set up an external Slack Connect channel with a customer?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7288bfa6-753c-4796-a4a3-6256ab733959'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '955602d5-253d-4aba-bda2-5923b5519e75'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you pull group membership details for a set of users?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '955602d5-253d-4aba-bda2-5923b5519e75'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6586f37b-a652-49f7-87c5-8f1c1b187b42'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you help me export a list of users who are members of specific groups?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6586f37b-a652-49f7-87c5-8f1c1b187b42'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '41b95714-caf0-4ae7-9973-2f2e17d98212'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need to raise a provisioning support request.','utterance'::public."utterance_type_enum",'2026-07-14 18:28:16.078381+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:16.078381+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '41b95714-caf0-4ae7-9973-2f2e17d98212'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3d386b61-341a-42a9-8736-35405776c1b1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Do we have any tools for accurate voice dictation?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3d386b61-341a-42a9-8736-35405776c1b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '90520436-5dee-4c72-bbce-2bdb3b22ca85'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What are best practices for migrating our IdP from Microsoft Entra to Okta?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '90520436-5dee-4c72-bbce-2bdb3b22ca85'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '872a6ec2-9117-4166-9e79-667fa5bd5edb'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My Confluence account was deactivated — how do I get my access reinstated?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '872a6ec2-9117-4166-9e79-667fa5bd5edb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '006cf961-d6ec-440c-b2e1-b6703d6d9069'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I order a replacement USB-C to HDMI adapter kit for the boardroom?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '006cf961-d6ec-440c-b2e1-b6703d6d9069'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0eb3133e-b945-497b-9731-94e6a9a98acb'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What data visualization tools do we have?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0eb3133e-b945-497b-9731-94e6a9a98acb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db0b042b-cb42-4c3d-9870-4bcacead3416'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is there a place to give the Workplace team feedback on software needed to do our jobs?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db0b042b-cb42-4c3d-9870-4bcacead3416'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '711f18e6-5f83-4b8c-8db6-d6839737dd88'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is the best way to install Docker?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '711f18e6-5f83-4b8c-8db6-d6839737dd88'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c5ca1df9-cc8b-4181-9750-6f7082e84780'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I cannot find the Request Access link in the Okta Access Requests app.','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c5ca1df9-cc8b-4181-9750-6f7082e84780'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fb5ab9ac-9db3-43d0-85a2-365927575f9c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who is the onsite support point of contact for the JPN office?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fb5ab9ac-9db3-43d0-85a2-365927575f9c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a1c930d2-7892-4171-9b2e-9cad06bbe826'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'The office printer is streaking black ink and leaving faded lines — how do I fix it?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a1c930d2-7892-4171-9b2e-9cad06bbe826'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5fd697b2-5b54-462d-af26-aa1dd71c884e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How can new leaders hired later be automatically added to a recurring calendar invite via a distribution list?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5fd697b2-5b54-462d-af26-aa1dd71c884e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4976a573-7f58-48b1-bc5f-861e2268e94d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who or which team manages Okta''s Slack instances?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4976a573-7f58-48b1-bc5f-861e2268e94d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95acbd4c-a4a6-4e43-9430-d03164399d7d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I connect my phone to the office WiFi in the SF office?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95acbd4c-a4a6-4e43-9430-d03164399d7d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3b311b8-9604-46cf-a275-70d779993750'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I reach out to our security team?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3b311b8-9604-46cf-a275-70d779993750'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3e174a7d-3b1e-42bf-a67f-ef830d1d2f64'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I do not have the Gemini integration with Google Sheets that others have — how do I get it?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3e174a7d-3b1e-42bf-a67f-ef830d1d2f64'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dd1513ae-58e6-4262-b2b3-2111f961c125'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request specialized heavy-cardstock paper or a specific roll size for the office plotter printer?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dd1513ae-58e6-4262-b2b3-2111f961c125'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '91e725ef-b7c3-4949-833a-b972b72da1b3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What outstanding Lighthouse tickets do I have?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '91e725ef-b7c3-4949-833a-b972b72da1b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '054a24bc-5d36-4d7c-9e76-28c306a0d3f6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who is the business owner of the Gong application?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '054a24bc-5d36-4d7c-9e76-28c306a0d3f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '15c3cd7a-1ea2-4186-991d-e8ae88832af0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Should I publish internal Okta documentation in Confluence or on The Landing?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '15c3cd7a-1ea2-4186-991d-e8ae88832af0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9461ad5f-ffa2-4758-8982-70ed6fdc6205'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where and how can I access the OIG portal?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9461ad5f-ffa2-4758-8982-70ed6fdc6205'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1fa8d467-d288-4999-b2f6-c4ec69fd3c0c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I already set up my Windows laptop in the office — how do I start using it from home?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1fa8d467-d288-4999-b2f6-c4ec69fd3c0c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c6ae0f55-ea2e-4212-bab9-5d2c6b5aa6fd'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What does OIG stand for at Okta?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c6ae0f55-ea2e-4212-bab9-5d2c6b5aa6fd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d7a80d2-ace5-4244-af05-bda24858ef0d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am at the SF office and need to print a document — how do I do that?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d7a80d2-ace5-4244-af05-bda24858ef0d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ba222a9d-9554-4001-89f0-5b7580a81a4c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I find my employee ID?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ba222a9d-9554-4001-89f0-5b7580a81a4c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '232e7268-5517-4ded-9bcc-32f9f3dfa59b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you help me install Claude Code?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '232e7268-5517-4ded-9bcc-32f9f3dfa59b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a68c1d8-539b-458e-863c-f1c627a1b8e7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Am I eligible for a laptop refresh?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a68c1d8-539b-458e-863c-f1c627a1b8e7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9aa2286d-9c07-4653-8fb1-8e5f2d8ee620'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Do we have a Workday assistant?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9aa2286d-9c07-4653-8fb1-8e5f2d8ee620'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '984324c4-235e-41e1-a9b8-f3e53fbb66af'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Google Photos is automatically uploading my screenshots — how do I turn this off?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '984324c4-235e-41e1-a9b8-f3e53fbb66af'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '952a70f2-e495-462f-830e-c838ff3eeb82'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where do I find my recovery key or reset my YubiKey PIN?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '952a70f2-e495-462f-830e-c838ff3eeb82'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1329656d-c578-4e0b-8c69-ff843375f1e3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get access to Postman?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1329656d-c578-4e0b-8c69-ff843375f1e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eee68857-f0a8-495f-975f-392437151b91'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need access to the Compliance Manager tool.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eee68857-f0a8-495f-975f-392437151b91'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '04c8530a-d0e7-40ce-ad7d-862bbd507c85'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request access to Runscope?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '04c8530a-d0e7-40ce-ad7d-862bbd507c85'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be4144ff-b278-428f-bb1c-03822bc848b1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How would I request access to the Common Room software tool?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be4144ff-b278-428f-bb1c-03822bc848b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bec09be9-1af8-4f09-b997-004d07b44aea'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'On my new Mac, I cannot find the Request Admin Privileges app in Self Service. Where can I find or install it?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bec09be9-1af8-4f09-b997-004d07b44aea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a21db0fc-62d4-4b72-9e28-395392fd7433'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request access to Salesforce APIs?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a21db0fc-62d4-4b72-9e28-395392fd7433'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8174d0cc-a856-437d-8b97-2a0e958620f6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I lost my YubiKey. What should I do?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8174d0cc-a856-437d-8b97-2a0e958620f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b707e13d-cca6-4289-b032-f5e44a57ac64'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I use a YubiKey as an authenticator within the Okta Verify app on macOS?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b707e13d-cca6-4289-b032-f5e44a57ac64'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be37e138-b127-4ba3-9b81-9442fb123d9a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'A user needs to replace their work device but cannot enroll the new one because neither the QR code nor their YubiKey is working, and they do not have access to their Okta account or device to reach their apps. How can this be resolved?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be37e138-b127-4ba3-9b81-9442fb123d9a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9e7d8751-f3b9-4d39-a310-996b01a28b7e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I would require 2 generic YubiKeys to support release regression testing.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9e7d8751-f3b9-4d39-a310-996b01a28b7e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6ae5cda0-18b0-4afc-91be-74a1a23298b9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I just got onboarded again as a contractor and I cannot install MDM on my iOS device.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6ae5cda0-18b0-4afc-91be-74a1a23298b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ef1fb573-56da-4f43-8a51-385467146f21'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How can I get access to Okta One?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ef1fb573-56da-4f43-8a51-385467146f21'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0114a1cc-ae7a-47fe-8656-1d75c71577a5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'As Okta employees, can we use Claude?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0114a1cc-ae7a-47fe-8656-1d75c71577a5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0607b644-e009-4acb-af74-5348dc532894'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who or which team manages Okta''s Slack instances?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0607b644-e009-4acb-af74-5348dc532894'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6db288f5-7f27-498a-bb99-6bc716f63530'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Do we have Atlassian Intelligence (Rovo) enabled in Okta?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6db288f5-7f27-498a-bb99-6bc716f63530'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '30adadaa-e63a-4539-bc8f-391f756118d5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is Okta''s data retention policy? Is there a link you can provide?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '30adadaa-e63a-4539-bc8f-391f756118d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bdb02e1c-3c0d-430b-8e8e-dbcaac93595b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can multiple employees set up Okta Verify for a service account?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bdb02e1c-3c0d-430b-8e8e-dbcaac93595b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9f887f7d-d825-43d3-8013-77472d9bd7d5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is there a place in Okta to give feedback to the Workplace team on software needed to do employee jobs?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9f887f7d-d825-43d3-8013-77472d9bd7d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ae82c356-523f-4637-8150-ecfe72eca9bb'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is Canva an approved tool at Okta?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ae82c356-523f-4637-8150-ecfe72eca9bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e4d9a665-87cc-4142-9ab6-051ed32913e3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What are best practices and suggestions for transitioning our IdP from Microsoft Entra to Okta?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e4d9a665-87cc-4142-9ab6-051ed32913e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '24b48026-1d24-460e-89cf-d38730c3c427'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is Jira an approved app for Okta?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '24b48026-1d24-460e-89cf-d38730c3c427'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fcdde1ea-31bb-4a6c-b06e-22b246dfa487'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Do you create AI-related tickets from users automatically, or should issues be reported in a specific Slack channel? I have reported several Gemini Enterprise and Gemini Pro issues without any follow-up.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fcdde1ea-31bb-4a6c-b06e-22b246dfa487'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ceb8a9c-4aaf-4a4c-806b-91ab68ba1936'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'If I have internal Okta documentation, should I publish it in Confluence or on The Landing?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ceb8a9c-4aaf-4a4c-806b-91ab68ba1936'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99f4f384-042d-4220-83cf-ee48cd7a610e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Does Okta have a recommended privacy screen for employees to use on their new Mac Air? None were available during orientation.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99f4f384-042d-4220-83cf-ee48cd7a610e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c06bac45-53be-4627-92ab-5cc1b3b002ab'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'A colleague has left Okta. How can their open Scout tickets and purchase orders be transferred to me so I have visibility into outstanding items?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c06bac45-53be-4627-92ab-5cc1b3b002ab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cbc95fb4-7211-43c1-adb7-3594388aee97'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I cannot modify fields in the Okta Jira space. How do I get permission to do so for a product manager role?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cbc95fb4-7211-43c1-adb7-3594388aee97'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1c45a944-6104-4fa9-85db-13a0e9905ca0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What AI at Okta has access to my corporate Gmail?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1c45a944-6104-4fa9-85db-13a0e9905ca0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '765aaa43-6cbf-4177-a8ec-02c47e23666c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I cannot find the request access link in the Okta Access Requests app.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '765aaa43-6cbf-4177-a8ec-02c47e23666c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eb475bcd-e96b-4ff2-a4e9-9dd85e70d289'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I have an ODF AI Proxy app in my Okta dashboard, but I get This site can''t be reached when I click it. Can I be added to the relevant engineering distribution group to fix this?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eb475bcd-e96b-4ff2-a4e9-9dd85e70d289'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '57689d2f-0cf5-459b-ae1b-570fe27dc8c1'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'work permit expiring immigration renewal','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '57689d2f-0cf5-459b-ae1b-570fe27dc8c1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '33330e99-5f42-49b4-8066-7b082d4fc5bc'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'expat immigration status after country change','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '33330e99-5f42-49b4-8066-7b082d4fc5bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '31829eb5-6e70-46dc-96d6-e6928712de59'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'cross-country work permit assistance','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '31829eb5-6e70-46dc-96d6-e6928712de59'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2aa864b4-df87-4241-ac64-4274c7b6804e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'legal name changes','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2aa864b4-df87-4241-ac64-4274c7b6804e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0c7d63d-171d-47cf-8b78-ec8eb2452dee'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'court-order legal name change','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0c7d63d-171d-47cf-8b78-ec8eb2452dee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1235fb2b-9a63-46b9-8391-f89892b04965'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'divorce documentation legal name change','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1235fb2b-9a63-46b9-8391-f89892b04965'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a61d0653-b110-49ac-8c78-f890f87b2cc2'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'legal name change requiring court documentation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a61d0653-b110-49ac-8c78-f890f87b2cc2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1abf3911-2b67-4ecc-9b2b-69683ab5e5f0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'FNU name causing problems in external HR portals','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1abf3911-2b67-4ecc-9b2b-69683ab5e5f0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8eb6d1c6-bf50-49ce-989f-f288ad47bbf4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'how to resign from Okta','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8eb6d1c6-bf50-49ce-989f-f288ad47bbf4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ee9e505-fe28-4d04-941f-a677bb47c869'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'employee-initiated resignation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ee9e505-fe28-4d04-941f-a677bb47c869'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ead6673c-0a6e-4a0d-8acd-427eddb190b4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'I want to resign from my role','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ead6673c-0a6e-4a0d-8acd-427eddb190b4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c2439def-92e0-405d-a6d6-469870e8706d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'steps to resign from Okta','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c2439def-92e0-405d-a6d6-469870e8706d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b691ba0b-65c5-4cd4-9b7e-c9001298247f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need access and admin rights to a Google Group to manage team membership.','utterance'::public."utterance_type_enum",'2026-07-15 15:47:17.031068+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:17.031068+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b691ba0b-65c5-4cd4-9b7e-c9001298247f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ce7f2937-9c6e-4771-a939-0f6bfd3e2a70'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'offboarding process for voluntary resignation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ce7f2937-9c6e-4771-a939-0f6bfd3e2a70'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab11ca85-c0b1-4edf-8bdb-193e7e694c8e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'resigning from Okta voluntarily','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab11ca85-c0b1-4edf-8bdb-193e7e694c8e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ee034eb-579a-45b4-b2d5-e4ecead79953'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Immigration and visa documentation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ee034eb-579a-45b4-b2d5-e4ecead79953'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5084d3dd-d99c-44cf-beb6-18bb5a059b09'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Do I need to undergo the I-9 reverification process if my work authorization expires at a future date?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5084d3dd-d99c-44cf-beb6-18bb5a059b09'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1d9123aa-cd77-4792-9d2f-eed56f29eebb'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'What is the procedure for submitting a doctor''s note when taking an extended medical leave of absence?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1d9123aa-cd77-4792-9d2f-eed56f29eebb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e13ead0f-d6ec-4533-9d09-59f4cdcf9e0f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'premium economy flight eligibility','topic'::public."utterance_type_enum",'2026-07-22 17:58:52.660341+05:30','system','system','2026-07-22 17:58:52.660341+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e13ead0f-d6ec-4533-9d09-59f4cdcf9e0f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ea54ca50-e874-4427-870a-91530e02018e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'business class travel policy','topic'::public."utterance_type_enum",'2026-07-22 17:58:52.660341+05:30','system','system','2026-07-22 17:58:52.660341+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ea54ca50-e874-4427-870a-91530e02018e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1d3d460c-cf6e-43ef-9471-334a4240da2e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What should I do if I miss an expense submission deadline due to illness?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1d3d460c-cf6e-43ef-9471-334a4240da2e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1b88cc4-c2ed-4638-b2a0-3486f66eebf5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My card was replaced due to fraud and my account was credited back, but now I have both a fraudulent charge and a credit sitting in Workday. How do I clear these out?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1b88cc4-c2ed-4638-b2a0-3486f66eebf5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8554286e-e9e4-436a-b79d-e21464259f5c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense my wifi from the plane?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8554286e-e9e4-436a-b79d-e21464259f5c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5da69c32-37a9-4338-bf93-71c8967447dc'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'IT policy questions','topic'::public."utterance_type_enum",'2026-07-16 13:38:12.975838+05:30','system','system','2026-07-16 13:38:12.975838+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5da69c32-37a9-4338-bf93-71c8967447dc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5135fa90-c2aa-456d-bb90-114be785fb28'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'How do I assign an authorized representative for my I-9 reverification after receiving my Green Card?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5135fa90-c2aa-456d-bb90-114be785fb28'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1411e6a2-ab5d-423f-a869-c3863069fa93'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Do I need to apply for an ESTA myself for a business trip to the US if I hold an Irish passport?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1411e6a2-ab5d-423f-a869-c3863069fa93'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7558174b-8db6-467b-aed4-7bc9149b017b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'How should I handle an in-progress background check with the verification vendor while I am serving my notice period at my current employer?','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7558174b-8db6-467b-aed4-7bc9149b017b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd570d7f0-ec5c-4320-83fa-3c4f7a5fb1c0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I add my phone number to my Slack profile?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd570d7f0-ec5c-4320-83fa-3c4f7a5fb1c0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c45947d7-bc60-4b8b-b555-24e2ad71dc3e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'reported harassment weeks ago no follow-up from HR','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c45947d7-bc60-4b8b-b555-24e2ad71dc3e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '319c27d7-f6c1-4a83-842f-06cdff8aa09d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get to the Oktappreciate site?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '319c27d7-f6c1-4a83-842f-06cdff8aa09d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e185c297-d81f-4caf-bcec-6b3361017d7e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'After a migration, I cannot access Confluence. Launching it from the Okta Landing Page SSOs successfully but shows a blank page, and an older URL says my account does not have access. How can this be fixed?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e185c297-d81f-4caf-bcec-6b3361017d7e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '20c25069-0c73-4903-923d-22b218f7ded8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request a multi-camera setup for an executive broadcast?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '20c25069-0c73-4903-923d-22b218f7ded8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b413a0f2-b5cb-42c7-88fc-edc82c083102'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What applications do employees automatically get access to?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b413a0f2-b5cb-42c7-88fc-edc82c083102'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1959d882-8015-4c55-8af1-58cb46fea565'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I install work apps on a new mobile device?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1959d882-8015-4c55-8af1-58cb46fea565'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '043c031b-a9be-4c12-9e4f-60447578d225'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Are there approved accessories I can expense for my laptop?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '043c031b-a9be-4c12-9e4f-60447578d225'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cbae5952-cdab-4102-a723-45afb9fafa86'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What privacy screen should I buy for my MacBook?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cbae5952-cdab-4102-a723-45afb9fafa86'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '10162b5b-52c3-4f61-a494-29beebd28483'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How can I get access to use Gemini for slides, docs, and sheets within Google Workspace, similar to my colleagues?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '10162b5b-52c3-4f61-a494-29beebd28483'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c7fbeb29-7a63-4b21-a352-d52d54a65dd0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Why don''t I have the Gemini integration with Google Sheets that other people have?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c7fbeb29-7a63-4b21-a352-d52d54a65dd0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'aa81b333-33a1-48e7-8353-5e2985d33e46'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I do not have access to the content library or RFPIO, which is blocking me from completing customer security questionnaires.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'aa81b333-33a1-48e7-8353-5e2985d33e46'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc6f38cb-0c61-4647-b123-4f6523bfd424'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who is the onsite IT support point of contact for the Japan office?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc6f38cb-0c61-4647-b123-4f6523bfd424'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07f54275-a437-46ee-b3a1-266497523602'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get access to Kyriba Testing for UAT payment validation?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07f54275-a437-46ee-b3a1-266497523602'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dd58c5a8-8976-4c24-a530-118af36022f2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up a new login for IT support (ITSD)?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dd58c5a8-8976-4c24-a530-118af36022f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8efc1f99-c79c-46f8-b346-dbdea00af869'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I suspend a user''s access immediately?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8efc1f99-c79c-46f8-b346-dbdea00af869'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '62ac1aa4-1dc3-4343-82cb-1fdb6354dbe7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I access Claude models internally?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '62ac1aa4-1dc3-4343-82cb-1fdb6354dbe7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d1fcc1c-f76f-42bd-928d-5212db343f81'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I access a delegated email account on my phone?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d1fcc1c-f76f-42bd-928d-5212db343f81'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '370dde7e-c181-4c36-a992-6980a6a6a181'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'harassment complaint filed but no response how to escalate','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '370dde7e-c181-4c36-a992-6980a6a6a181'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6db4c2f1-8a84-478d-beb1-08c8d1e617f3'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'HR ignoring their own policies on my complaint','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6db4c2f1-8a84-478d-beb1-08c8d1e617f3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3683f95b-89f0-46c9-8313-77e64098737f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'escalating an unaddressed or stalled harassment investigation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3683f95b-89f0-46c9-8313-77e64098737f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '00d74efc-7cef-4084-856b-7ebefd875eb0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retaliation after filing an HR complaint','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '00d74efc-7cef-4084-856b-7ebefd875eb0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4222bd58-ae8d-4d25-90bc-09ec77bdd63e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'being sidelined while the accused still leads projects during an open HR case','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4222bd58-ae8d-4d25-90bc-09ec77bdd63e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ba7e745-81f0-483f-99be-a1017b4bb3a4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'unfair treatment during an open HR investigation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ba7e745-81f0-483f-99be-a1017b4bb3a4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f9414de2-54f4-4f32-9691-9954d9633a12'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'different treatment from my boss after requesting psychiatric or medical time off','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f9414de2-54f4-4f32-9691-9954d9633a12'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd409a0ee-50f9-4488-872b-ad4ae3e021d1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up my work email on my phone?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd409a0ee-50f9-4488-872b-ad4ae3e021d1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b3fb8566-28b2-4280-a226-bf158884c872'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I tried to access Confluence but it says that my account was deactivated. Can you please reinstate my access?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b3fb8566-28b2-4280-a226-bf158884c872'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '315c49df-b843-4e02-81b7-a58e02a41989'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I have already set up my Windows laptop in the office. I just need to start using it from home.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '315c49df-b843-4e02-81b7-a58e02a41989'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '53373932-cfff-485f-aa82-61cc3eb07b31'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am organizing a team dinner while traveling. Can I charge the entire group meal to my corporate card, or does everyone have to pay for themselves?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '53373932-cfff-485f-aa82-61cc3eb07b31'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '232f2ead-f3f7-454f-8754-abdffe31c503'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Am I eligible for a laptop refresh?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '232f2ead-f3f7-454f-8754-abdffe31c503'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '72685725-dbbf-47c6-9113-00d79f1c1db9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am setting up a new laptop and need to find my existing JetBrains license key that was previously provided to me.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '72685725-dbbf-47c6-9113-00d79f1c1db9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a9774c14-f2a4-418d-969c-0c72c661dccf'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is there a buy-back policy for the corporate laptop?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a9774c14-f2a4-418d-969c-0c72c661dccf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '072e7dc2-1808-4749-81e4-b88aca67edc1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Airfare class policy','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '072e7dc2-1808-4749-81e4-b88aca67edc1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd45d0a59-45f9-4fed-80ed-4d39581ca782'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retaliation for taking medical leave','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd45d0a59-45f9-4fed-80ed-4d39581ca782'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3f598b3e-b4b9-4df7-b3e5-2c237309775b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'conflict with manager related to my disability or ADHD','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3f598b3e-b4b9-4df7-b3e5-2c237309775b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f96e6fc5-3144-4b6e-8a5f-234920a435fa'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'manager issues connected to an undiagnosed disability','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f96e6fc5-3144-4b6e-8a5f-234920a435fa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b64e05ae-2d2e-4176-9221-2bfbe5cafb99'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the process for submitting late expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b64e05ae-2d2e-4176-9221-2bfbe5cafb99'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b65a7e26-06b4-4800-958c-40e912b33183'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are upgrades to luxury hotels reimbursable without approval?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b65a7e26-06b4-4800-958c-40e912b33183'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af0dae60-f652-4dbe-b1b4-52414b9b4407'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is premium seating allowed for domestic flights longer than 5 hours?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af0dae60-f652-4dbe-b1b4-52414b9b4407'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fb7508ab-7947-421e-b070-04803f96279b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Navan is not working for me','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fb7508ab-7947-421e-b070-04803f96279b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9f62722e-b42b-4773-821d-9fcd78ee65c3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Receipt requirements for reimbursement','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9f62722e-b42b-4773-821d-9fcd78ee65c3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '940cea2a-edcb-452d-8e48-dca07005baa0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is personal travel combined with business travel reimbursable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '940cea2a-edcb-452d-8e48-dca07005baa0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '86deda3a-86cf-4129-867c-0f4b570a8b6b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can airfare exceptions be approved for medical reasons?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '86deda3a-86cf-4129-867c-0f4b570a8b6b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7a2a2e83-c2ff-489b-bc05-9551dcff43ee'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can loyalty status justify booking a higher airfare class?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7a2a2e83-c2ff-489b-bc05-9551dcff43ee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3ccc1c9c-6054-4263-9c25-4f645f576d92'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I stay at any hotel I want, or does Okta have preferred hotels? Is there a limit to room rates?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3ccc1c9c-6054-4263-9c25-4f645f576d92'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e81d0f30-30ec-4e73-85af-ce8c6449e368'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to extend my stay in Australia by 2 days due to business requirements. What should I do?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e81d0f30-30ec-4e73-85af-ce8c6449e368'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af70ac66-ed94-4665-9c9c-fb40e4ad3abf'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to book a flight and hotel for an upcoming business trip and require business class due to a medical condition per my doctor''s recommendation. Where do I submit the request?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af70ac66-ed94-4665-9c9c-fb40e4ad3abf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd77a42d7-c156-4ec5-83e2-9f244cdeaa9a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are airport lounge memberships reimbursable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd77a42d7-c156-4ec5-83e2-9f244cdeaa9a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7c7f84da-b063-444a-80bd-8d1232e416fa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can baggage fees be expensed for business travel?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7c7f84da-b063-444a-80bd-8d1232e416fa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6fc07fdd-e67f-4f6d-adcd-56f4448254ec'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Who should I contact for airfare or Navan-related questions?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6fc07fdd-e67f-4f6d-adcd-56f4448254ec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7cfe514c-cb45-475e-9bf4-bd98cfdf91c7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is airfare allowed to be charged to the corporate travel card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7cfe514c-cb45-475e-9bf4-bd98cfdf91c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '395319a2-21eb-4c72-9a28-13ec07f14d01'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is travel insurance reimbursable during business trips?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '395319a2-21eb-4c72-9a28-13ec07f14d01'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1aec1b1-7819-4d09-964c-4d0aa9f603e1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'An executive has a duplicate corporate card charge from an airline for a seating class upgrade. How can this be resolved?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1aec1b1-7819-4d09-964c-4d0aa9f603e1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '53a96b88-652b-490a-8757-821a095eba4e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Who is the Travel Team, and do they book my flights for me?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '53a96b88-652b-490a-8757-821a095eba4e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8694338b-53bc-4d92-bfa5-ba2ad486e368'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I fly business class for international travel?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8694338b-53bc-4d92-bfa5-ba2ad486e368'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a9f1592e-caad-4778-8160-e3aef599dadb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can my spouse travel with me on my business trip?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a9f1592e-caad-4778-8160-e3aef599dadb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '57a6e27f-d5e9-42e2-933f-01835f775faa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Meal allowance for domestic travel','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '57a6e27f-d5e9-42e2-933f-01835f775faa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '800b62a4-118b-49db-9fc0-ae6a06386717'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Book travel through Navan','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '800b62a4-118b-49db-9fc0-ae6a06386717'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bca25b31-4829-4e75-84e5-9c0fb2071b28'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I use Navan?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bca25b31-4829-4e75-84e5-9c0fb2071b28'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4e029ba1-6095-4a3a-abf9-fd9c5bac6228'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Per diem rates for international travel','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4e029ba1-6095-4a3a-abf9-fd9c5bac6228'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07e37990-de28-45d4-a839-cfe0eae61512'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense team dinners?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07e37990-de28-45d4-a839-cfe0eae61512'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ec0f990-fcf5-474b-8668-8072148a9e5e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a co-working space?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ec0f990-fcf5-474b-8668-8072148a9e5e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd168a2d7-b159-4bee-b8d4-b46ac228c62b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Expense policy for contractors','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd168a2d7-b159-4bee-b8d4-b46ac228c62b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9a07d380-a4be-4441-a015-10a5e6c0b8ce'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a home office setup?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9a07d380-a4be-4441-a015-10a5e6c0b8ce'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b620becb-8d21-4557-aab1-b4a2bbb70558'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is parking reimbursable?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b620becb-8d21-4557-aab1-b4a2bbb70558'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fd258782-358f-4eb3-aba9-5c9441088518'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What can I expense?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fd258782-358f-4eb3-aba9-5c9441088518'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '92d271b3-6205-438e-821e-4e052e72b8a2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Do I need a receipt for meals under $25?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '92d271b3-6205-438e-821e-4e052e72b8a2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8d37f443-6389-4a96-9df4-69d45b9a18a9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I access the expense tool?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8d37f443-6389-4a96-9df4-69d45b9a18a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0a15c6ae-8efc-4e42-aa9c-ab453546e23c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What documentation do I need for expenses?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0a15c6ae-8efc-4e42-aa9c-ab453546e23c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bdc863f8-62ec-40ed-aea7-7fc2c6ca4377'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I submit an expense report?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bdc863f8-62ec-40ed-aea7-7fc2c6ca4377'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bc90a944-1467-42d8-92f1-0ccbc97ef05e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Where do I submit my receipts?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bc90a944-1467-42d8-92f1-0ccbc97ef05e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '03ebdf11-d941-4782-bf3d-6d8fbed61c04'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I get reimbursed?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '03ebdf11-d941-4782-bf3d-6d8fbed61c04'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '60b1910f-a9fd-4102-9bd0-b754fc826539'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the reimbursement process?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '60b1910f-a9fd-4102-9bd0-b754fc826539'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b9c83c4f-620c-43b4-9a24-abbec8f43eef'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the travel policy?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b9c83c4f-620c-43b4-9a24-abbec8f43eef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d619ed4-354a-4383-86f8-6a5776437aee'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I fly business class?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d619ed4-354a-4383-86f8-6a5776437aee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2684567a-0b90-481f-8216-0b7d69e07aff'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What airlines are we allowed to book?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2684567a-0b90-481f-8216-0b7d69e07aff'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '985d79f2-8d93-40cb-9570-a5e2d334ad3a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Hotel policy for work trips','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '985d79f2-8d93-40cb-9570-a5e2d334ad3a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a946767b-2b7c-4ec4-b716-116bbbcdcdca'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Do I need pre-approval for travel?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a946767b-2b7c-4ec4-b716-116bbbcdcdca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b7dee00c-248c-4f91-9c2e-5382b3403c3c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Travel booking guidelines','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b7dee00c-248c-4f91-9c2e-5382b3403c3c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ba39e3f3-2140-4a31-9f50-0353eb7f3ed3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are SVPs automatically eligible for business class flights?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ba39e3f3-2140-4a31-9f50-0353eb7f3ed3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '19a2ba4a-b514-4ba7-9b5a-473a090fce35'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'workplace discrimination policy information','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '19a2ba4a-b514-4ba7-9b5a-473a090fce35'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a0d0bcd4-dd99-4c37-a197-8c08a9bab079'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the process for obtaining a formal business travel invitation letter for an offsite?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:15.21269+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:15.21269+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a0d0bcd4-dd99-4c37-a197-8c08a9bab079'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '85268497-dc32-440e-af31-9154f33df2fc'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'where to find the discrimination policy','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '85268497-dc32-440e-af31-9154f33df2fc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '154f71ad-bb33-471d-9d18-31739679ce7c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I find a completed course in Cornerstone?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '154f71ad-bb33-471d-9d18-31739679ce7c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '85722ab6-70e4-41fd-888b-d007a9c67241'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'update home address in Workday','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '85722ab6-70e4-41fd-888b-d007a9c67241'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ce125226-76de-4460-ba96-cbe4704d88d0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'change my mailing address with HR','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ce125226-76de-4460-ba96-cbe4704d88d0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8eabd42f-5608-48f8-bd58-e9103d598dd0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'update address after relocating to a new state','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8eabd42f-5608-48f8-bd58-e9103d598dd0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81fb12b2-c45f-4cce-9758-47927af49aa5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'recognition and rewards','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81fb12b2-c45f-4cce-9758-47927af49aa5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '962f4760-365d-4843-bcde-1992b8386d21'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'recruiting and referrals','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '962f4760-365d-4843-bcde-1992b8386d21'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cea53ab3-7af3-4ee7-bc76-fdd36b4a8722'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'resign','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cea53ab3-7af3-4ee7-bc76-fdd36b4a8722'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ee813575-19f5-418e-9546-1f75245bac78'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'resigning','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ee813575-19f5-418e-9546-1f75245bac78'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e718a6ed-9717-4230-9660-282d5a9e6cb9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I-9 and right to work','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e718a6ed-9717-4230-9660-282d5a9e6cb9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4557aee5-539b-4ea3-a6b3-c47bac1ba126'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'HR systems and reports','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4557aee5-539b-4ea3-a6b3-c47bac1ba126'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eaeca443-77fd-414e-9ddc-9bcf9c0b98dc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Okta core values','topic'::public."utterance_type_enum",'2026-07-16 13:39:32.57536+05:30','system','system','2026-07-16 13:39:32.57536+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eaeca443-77fd-414e-9ddc-9bcf9c0b98dc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ed7ef9ec-e722-4643-844e-31e1e8e90606'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'terminate','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ed7ef9ec-e722-4643-844e-31e1e8e90606'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '89ad5ea0-cd46-4c1f-932c-bbd652fa9c2a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'resign (manager)','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '89ad5ea0-cd46-4c1f-932c-bbd652fa9c2a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '185f52c6-a992-45e0-a38b-fe972ab7b7ec'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'New hire onboarding','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '185f52c6-a992-45e0-a38b-fe972ab7b7ec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0f4fbb1f-fe54-49c4-bb1d-3a826977df99'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Onboarding task management','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0f4fbb1f-fe54-49c4-bb1d-3a826977df99'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5bf5ee0b-91c6-4626-bdba-42ed7ad8139f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'New hire orientation and buddy program','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5bf5ee0b-91c6-4626-bdba-42ed7ad8139f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6a96fff6-30ee-4d71-86b0-5a931b787eeb'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'resignation (manager)','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6a96fff6-30ee-4d71-86b0-5a931b787eeb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2b46b58b-30aa-444d-84f3-6fab16a9c9c1'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'layoff','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2b46b58b-30aa-444d-84f3-6fab16a9c9c1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '680b1c5b-9a98-4e9a-8a98-d13cf99ab937'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'severance','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '680b1c5b-9a98-4e9a-8a98-d13cf99ab937'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0230b964-cbaa-4b39-8e3f-e54a2540887e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'layoff, severance','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0230b964-cbaa-4b39-8e3f-e54a2540887e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '45587687-8ad0-4158-a74f-df2092f7ba28'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'diagnosis','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '45587687-8ad0-4158-a74f-df2092f7ba28'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b659e868-6ef5-4222-87ae-76a54e0f18bb'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'medication','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b659e868-6ef5-4222-87ae-76a54e0f18bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '92c4a7da-16b3-4ab6-8e79-7ac046807d7f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'therapy','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '92c4a7da-16b3-4ab6-8e79-7ac046807d7f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e19a5a5-9c06-4239-b923-81306c7c12f6'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'psychiatric','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e19a5a5-9c06-4239-b923-81306c7c12f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '303184f0-81e7-4170-9e33-506f8aff1569'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'disability','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '303184f0-81e7-4170-9e33-506f8aff1569'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dac991fe-50cd-435c-b89c-016ea5badf7a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'ADA, restrictions','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dac991fe-50cd-435c-b89c-016ea5badf7a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd31ffe87-bdf6-425c-ade3-bc50de70590a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'accommodation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd31ffe87-bdf6-425c-ade3-bc50de70590a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '41dfe017-42ce-40af-8817-3de2e11544e7'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'underpaid','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '41dfe017-42ce-40af-8817-3de2e11544e7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07286136-dfc6-4ca0-84d0-1f1a686f27e4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'bonus denied','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07286136-dfc6-4ca0-84d0-1f1a686f27e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cde24ee6-a446-4723-adef-561f2ce163dd'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'pay equity','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cde24ee6-a446-4723-adef-561f2ce163dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0fb1c781-12fe-46e7-a924-6aefe8396b47'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'raise','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0fb1c781-12fe-46e7-a924-6aefe8396b47'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a40d88d1-7f5a-4dd2-b19d-6597b2cf5d71'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'illegal','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a40d88d1-7f5a-4dd2-b19d-6597b2cf5d71'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '94527fdb-7ca3-47a4-964f-2bdd569aee67'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'whistleblowing','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '94527fdb-7ca3-47a4-964f-2bdd569aee67'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dd3a4883-9502-43fd-9481-e1d354497af1'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'conflict of interest','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dd3a4883-9502-43fd-9481-e1d354497af1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0fe0312-3e7a-4241-933b-44145e221252'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'ethics','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0fe0312-3e7a-4241-933b-44145e221252'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bcb079b0-7ca3-45bd-b461-2a9a420e2a1c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'discrimination, complaint','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bcb079b0-7ca3-45bd-b461-2a9a420e2a1c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8acf143d-d11e-4f8d-98dd-d26bd742819b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'harassment','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8acf143d-d11e-4f8d-98dd-d26bd742819b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1dd3814e-5641-438d-b03f-e7b05a1ec310'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'conflict','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1dd3814e-5641-438d-b03f-e7b05a1ec310'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3991b92-3187-4434-9e4a-4b0c896667de'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'discrimination','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3991b92-3187-4434-9e4a-4b0c896667de'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0890a739-85e4-4a73-8aa6-0a8e02a97faa'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'abusive','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0890a739-85e4-4a73-8aa6-0a8e02a97faa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e2eb89b2-4fbf-465e-b4c6-a1751e33557a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'hostile work environment','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e2eb89b2-4fbf-465e-b4c6-a1751e33557a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2c2bd236-74ab-4fe6-83be-834dff4ffec7'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'bullying','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2c2bd236-74ab-4fe6-83be-834dff4ffec7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b247c259-64af-45bc-8e8a-3cc9832556a2'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retaliation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b247c259-64af-45bc-8e8a-3cc9832556a2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7b37defc-f000-4f94-bf24-5b9a1dd5dd61'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'racism','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7b37defc-f000-4f94-bf24-5b9a1dd5dd61'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a640ca1-156e-4807-beb6-55c38ca536f6'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'bias','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a640ca1-156e-4807-beb6-55c38ca536f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9d1a12bb-76c5-4320-99ef-86ccfbff4c1d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'sex/gender','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9d1a12bb-76c5-4320-99ef-86ccfbff4c1d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a2efc225-5516-4614-befa-eadffe9f930a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'sexist','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a2efc225-5516-4614-befa-eadffe9f930a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b37c8df-e018-4d2e-85eb-e7d25ef4adde'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'misconduct','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b37c8df-e018-4d2e-85eb-e7d25ef4adde'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7e6d3960-15a3-4e3a-a812-4230970f0f02'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'policy violation, investigate','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7e6d3960-15a3-4e3a-a812-4230970f0f02'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e910a3b4-5c23-439a-9039-0ffcc10a1c8a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'boomerang eligibility','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e910a3b4-5c23-439a-9039-0ffcc10a1c8a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ca14dc9-0898-4ab3-9964-294826a3a4f8'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'transfer eligibility','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ca14dc9-0898-4ab3-9964-294826a3a4f8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1883b287-2b9d-44b8-969f-dedc6e3a5add'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'good standing','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1883b287-2b9d-44b8-969f-dedc6e3a5add'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '44d8336a-2ff8-4e39-862e-90d12d81b05c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'missed enrollment, exception','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '44d8336a-2ff8-4e39-862e-90d12d81b05c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '37367f78-9f90-4592-abdc-636e95d2588b'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'locked account, urgent','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '37367f78-9f90-4592-abdc-636e95d2588b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ae78f87b-cf98-4e56-b0fe-5fd0bdf6aca7'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Child Ages Out','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ae78f87b-cf98-4e56-b0fe-5fd0bdf6aca7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1329002c-6582-4598-93ef-977fe001ba89'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'frozen account','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1329002c-6582-4598-93ef-977fe001ba89'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '20ed2c06-9bc4-4e30-ad60-846ea7a512bb'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'exceeded maximum, over-contribute','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '20ed2c06-9bc4-4e30-ad60-846ea7a512bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5ed97978-a174-4256-9cd7-c84b81afe3bc'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retroactive refund','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5ed97978-a174-4256-9cd7-c84b81afe3bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f6a033c0-eaaa-46d4-a5a8-4e0f66cb7b3f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'tax refund, over-contributed','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f6a033c0-eaaa-46d4-a5a8-4e0f66cb7b3f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f4c4ef32-9a9c-4ca5-b4fc-57aaa98be60e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'SSO, locked out','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f4c4ef32-9a9c-4ca5-b4fc-57aaa98be60e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8151f459-b935-43c7-b0d2-8af01de5f2b9'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'ineligible','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8151f459-b935-43c7-b0d2-8af01de5f2b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af3f0aed-2c0d-4cd3-b052-ae3014f34e5d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'FNU','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af3f0aed-2c0d-4cd3-b052-ae3014f34e5d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b19e917e-a31f-445d-a664-3c5e2b5fbdae'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'top-up, government benefit','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b19e917e-a31f-445d-a664-3c5e2b5fbdae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc8d04ea-b605-44ae-883f-f663aaeb75fc'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'overpaid, wire transfer','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc8d04ea-b605-44ae-883f-f663aaeb75fc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '79c798d1-cb69-4c1a-bfbb-69f25d123712'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'401k match policy','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '79c798d1-cb69-4c1a-bfbb-69f25d123712'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '51d9e614-358e-45dd-b3d3-9cd4a6ed70fa'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I enroll in the 401k?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '51d9e614-358e-45dd-b3d3-9cd4a6ed70fa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '334b3cfc-44b4-45e4-bd83-c575d33607ab'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Dental and vision benefits','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '334b3cfc-44b4-45e4-bd83-c575d33607ab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '27636fa2-9680-4b42-8395-80e18c967ee5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Life insurance policy details','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '27636fa2-9680-4b42-8395-80e18c967ee5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1b795ab8-86b1-4c6b-b9ef-19994f84369d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When is the next payday?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1b795ab8-86b1-4c6b-b9ef-19994f84369d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b3159c19-70c3-43ea-898b-4fe6edb372dd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Magnit contractor assignments','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b3159c19-70c3-43ea-898b-4fe6edb372dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '23c705fe-19ee-42eb-a773-a5bf43f90a32'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I add a delegated mailbox on my mobile device?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '23c705fe-19ee-42eb-a773-a5bf43f90a32'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0b30281-c563-48b9-ba34-685e59c060c6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I connect to guest WiFi in the office?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0b30281-c563-48b9-ba34-685e59c060c6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2fdf6482-4fd3-47a7-9c22-673710d6218c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where can I find my employee ID number?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2fdf6482-4fd3-47a7-9c22-673710d6218c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a0be93c5-fc3e-44a9-9779-5a1498e26c30'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request AV support for an event?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a0be93c5-fc3e-44a9-9779-5a1498e26c30'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '516e92a7-6f8c-404d-ad34-fb3f95a8c588'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is Jira an approved app at Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '516e92a7-6f8c-404d-ad34-fb3f95a8c588'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8f5cf5de-206d-4919-83c8-b1c4556dce90'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Does Okta recommend a privacy screen for my laptop?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8f5cf5de-206d-4919-83c8-b1c4556dce90'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd6cec255-0848-4d9d-82aa-1f63e03ce700'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is there a Workday Slackbot?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd6cec255-0848-4d9d-82aa-1f63e03ce700'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5d440c6e-65c8-4285-ab16-82fc4c7aaefa'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I troubleshoot Slack not loading?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5d440c6e-65c8-4285-ab16-82fc4c7aaefa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '73f65adb-7418-4f8b-aeac-be33eb66f108'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I reset my laptop password?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '73f65adb-7418-4f8b-aeac-be33eb66f108'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5b288b81-863c-4e6c-bb60-b884e91c272f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I stop Google Photos from automatically uploading my photos?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5b288b81-863c-4e6c-bb60-b884e91c272f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '56c1c535-b5e6-4cd6-88e9-281b761113d8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I contact Workday support?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '56c1c535-b5e6-4cd6-88e9-281b761113d8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9fe80862-c159-489d-b136-d0f42b0ab23c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where should I publish internal Okta documentation?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9fe80862-c159-489d-b136-d0f42b0ab23c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '282400f8-50e3-4d24-bba2-d92cc349871e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I''m getting a server error when I try to open Slack','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '282400f8-50e3-4d24-bba2-d92cc349871e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7c5aee41-eec4-4e5b-ae27-e7fb6697bfd1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I automatically add new team members to a calendar invite?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7c5aee41-eec4-4e5b-ae27-e7fb6697bfd1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '32b485c7-9672-454a-b070-8eb1ffeee245'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I disable Google Drive from backing up my photos?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '32b485c7-9672-454a-b070-8eb1ffeee245'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4ab0074a-b11a-4c10-afd5-df21f2aa159d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How does office printing work at Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4ab0074a-b11a-4c10-afd5-df21f2aa159d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '57253b87-13a9-4e89-aa37-a184a3096815'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get the IP address or network details for an office printer?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '57253b87-13a9-4e89-aa37-a184a3096815'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3e9f88d-dfbb-428d-a3ec-c399f48c1d1c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where is the Request Access button in Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3e9f88d-dfbb-428d-a3ec-c399f48c1d1c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9aeffcd8-5cfd-442f-8d5f-d595935a08a1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is Claude approved for use at Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9aeffcd8-5cfd-442f-8d5f-d595935a08a1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e10fad2-b143-4a27-81de-421b2674274b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where is my employee ID in Workday?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e10fad2-b143-4a27-81de-421b2674274b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '96a017dc-c8b1-4e8c-8c62-27d6bdcd6531'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What are the approved privacy screen models?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '96a017dc-c8b1-4e8c-8c62-27d6bdcd6531'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0923a007-90f9-41dc-9783-88452502ff8e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I book AV and audio support for a high-profile event?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0923a007-90f9-41dc-9783-88452502ff8e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '294a4f89-b924-4581-bf10-29d83a259699'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up email, calendar, and Slack on my new phone?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '294a4f89-b924-4581-bf10-29d83a259699'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '707bc626-5e82-46e1-a71c-5c01265591f2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request access to an application in Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '707bc626-5e82-46e1-a71c-5c01265591f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95e74c62-c179-447b-b522-b856d8f5ba2f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What''s the difference between my YubiKey PIN and my account password?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95e74c62-c179-447b-b522-b856d8f5ba2f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43e5db84-7e39-4d1d-a8ff-d0c70dbbfaa8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I can''t find the Request Access link in the Okta Access Requests app','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43e5db84-7e39-4d1d-a8ff-d0c70dbbfaa8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6e855fcd-483e-49c6-ad32-c9f63963735e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I use the Workday Slackbot?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6e855fcd-483e-49c6-ad32-c9f63963735e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '545f7224-599b-4026-85d3-c6e8022d4af7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I add an external person to my Slack channel?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '545f7224-599b-4026-85d3-c6e8022d4af7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a3a4d151-5305-4cbf-95e1-f87c1e2f943e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I edit my Slack profile?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a3a4d151-5305-4cbf-95e1-f87c1e2f943e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e2cccb39-1ebf-4389-8a0f-e0df8d72affd'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I manage a recurring calendar invite for a group?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e2cccb39-1ebf-4389-8a0f-e0df8d72affd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7005baa6-612a-40ac-b13e-3316ed68324b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I connect my phone to the office WiFi?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7005baa6-612a-40ac-b13e-3316ed68324b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd2a3ac27-bad2-4548-a256-77ed0b1cfc2e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I deactivate an employee''s account access?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd2a3ac27-bad2-4548-a256-77ed0b1cfc2e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3d263116-5785-421c-bed0-9ee8e0d7a853'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What AI at Okta can access my Google Workspace data?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3d263116-5785-421c-bed0-9ee8e0d7a853'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ce112ea-4060-4fc4-b318-b45a8d02e546'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is there a way to keep a calendar invite updated with new distribution list members?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ce112ea-4060-4fc4-b318-b45a8d02e546'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6a51e07a-7fe9-418b-8cef-9f523643f6a0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request access to an app through Okta Identity Governance?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6a51e07a-7fe9-418b-8cef-9f523643f6a0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0bc2a83d-ff73-4c68-8b05-91c76442afbe'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I print to an office printer?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0bc2a83d-ff73-4c68-8b05-91c76442afbe'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd5c4ff21-786c-4fff-be78-70b6d7017ca1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I use Claude as an Okta employee?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd5c4ff21-786c-4fff-be78-70b6d7017ca1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd8368afb-1ef6-445c-a3db-cb18ff934057'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I check if an app is approved at Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd8368afb-1ef6-445c-a3db-cb18ff934057'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ebb1ca08-fd4e-4daf-bf59-7c5423540fb9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is this application approved for use at Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ebb1ca08-fd4e-4daf-bf59-7c5423540fb9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6b0a252f-4246-41e8-88dc-209eec7538ca'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I update my contact information in Slack?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6b0a252f-4246-41e8-88dc-209eec7538ca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f222d609-25bc-4b99-b7b0-5825846e0fd2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I reset my Windows Hello PIN?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f222d609-25bc-4b99-b7b0-5825846e0fd2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '577d8b98-d084-471c-86cd-30c904659352'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I invite an external guest to Slack?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '577d8b98-d084-471c-86cd-30c904659352'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4cbab44c-b412-45f1-9029-85edc7a0e3f2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I offboard an employee and remove their access?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4cbab44c-b412-45f1-9029-85edc7a0e3f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '08a199f0-dc7c-46e4-a146-c2c7d742a205'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Slack isn''t working, how do I fix it?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '08a199f0-dc7c-46e4-a146-c2c7d742a205'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6de3b87b-3c45-48cf-b3fd-a8d0a222a5a6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I open the Managed Software Center?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6de3b87b-3c45-48cf-b3fd-a8d0a222a5a6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '182f32f2-acba-4533-965f-6cad7697b826'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is the difference between Confluence and The Landing?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '182f32f2-acba-4533-965f-6cad7697b826'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e8c916b5-b06b-413f-9da9-7488e0a28b9e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I''m stuck in a PIN reset loop after logging in with my YubiKey','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e8c916b5-b06b-413f-9da9-7488e0a28b9e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '50721043-df49-4802-8604-bf15ab1d5aa9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I install Claude Code?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '50721043-df49-4802-8604-bf15ab1d5aa9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '897f7660-0e90-43c5-80d8-e0b52288dd42'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up an Auth0 email alias?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '897f7660-0e90-43c5-80d8-e0b52288dd42'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4e5a7ade-d666-4039-b094-19c83b3ad622'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Which platform should I use to share internal documents?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4e5a7ade-d666-4039-b094-19c83b3ad622'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0bbd86f0-bb1c-4f3a-a0b4-af0e8f87a50a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I install Docker?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0bbd86f0-bb1c-4f3a-a0b4-af0e8f87a50a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c0888aee-66a5-4428-aa69-f687a5c2acef'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Which AI tools are approved for employees at Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c0888aee-66a5-4428-aa69-f687a5c2acef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '040e4324-fbba-42aa-ab93-3a43199e5606'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I send email from my Auth0.com address?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '040e4324-fbba-42aa-ab93-3a43199e5606'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3af26f73-7d87-4c20-ba02-1013e7d37a74'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who do I reach out to for Workday help?','utterance'::public."utterance_type_enum",'2026-07-16 13:20:45.824374+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:20:45.824374+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3af26f73-7d87-4c20-ba02-1013e7d37a74'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ced135b9-d8ad-4dd3-a2bf-6d535e657d4f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'My paycheck is wrong','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ced135b9-d8ad-4dd3-a2bf-6d535e657d4f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dfed830f-00c4-49f1-909d-3ae46d7628a6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I update my direct deposit?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dfed830f-00c4-49f1-909d-3ae46d7628a6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0dae7819-4ed4-4221-848d-7fc4c07bd77b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find my pay stubs?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0dae7819-4ed4-4221-848d-7fc4c07bd77b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '022f46ee-302f-45e4-b9ff-51d64f2359a7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Tax withholding changes','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '022f46ee-302f-45e4-b9ff-51d64f2359a7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4d2a93b9-9aaf-4496-a56d-f79f09d7b97e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When are performance reviews?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4d2a93b9-9aaf-4496-a56d-f79f09d7b97e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a788602-0e18-4c14-849d-02a03940696e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does the performance review process work?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a788602-0e18-4c14-849d-02a03940696e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b5815068-3a21-4601-b3e2-287d8b53c45d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the promotion process?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b5815068-3a21-4601-b3e2-287d8b53c45d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2dd3b701-6d7e-4a4e-9226-5d958248f472'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I set goals in Workday?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2dd3b701-6d7e-4a4e-9226-5d958248f472'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '79108757-93fe-4e83-99f4-0592d6112436'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I''m a new hire, what do I need to do?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '79108757-93fe-4e83-99f4-0592d6112436'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b346692-16f9-4caa-9a9d-915a91fffb05'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'New employee onboarding checklist','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b346692-16f9-4caa-9a9d-915a91fffb05'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '06657f66-c4cf-40e8-b7d4-4b2776339648'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Company holiday calendar','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '06657f66-c4cf-40e8-b7d4-4b2776339648'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43e839a5-0c8c-4a78-93c0-6a7503a2f283'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I find the employee handbook?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43e839a5-0c8c-4a78-93c0-6a7503a2f283'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff93164c-ef57-4d69-945e-4ca77dbcb30a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'First day setup instructions','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff93164c-ef57-4d69-945e-4ca77dbcb30a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b0c6866c-595f-447c-b884-a451481c129c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'partial days, sick time','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b0c6866c-595f-447c-b884-a451481c129c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da5653c9-9403-4e71-941e-baa852ebbc43'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'chronic, permanent, accommodation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da5653c9-9403-4e71-941e-baa852ebbc43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ca504f8c-e0d0-4ae4-8011-0484495bf3c2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Bereavement leave policy','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ca504f8c-e0d0-4ae4-8011-0484495bf3c2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a1e6c70c-ae93-4b93-9e26-6b0a9d6ec01c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Jury duty leave','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a1e6c70c-ae93-4b93-9e26-6b0a9d6ec01c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77a6b9ff-2121-488e-b8ee-1363166f9374'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'indefinite, disability, ADA','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77a6b9ff-2121-488e-b8ee-1363166f9374'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1e9ac98d-cc7a-416d-a9af-2ddc79044d11'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'exception, chronic','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1e9ac98d-cc7a-416d-a9af-2ddc79044d11'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f87839a8-0cf2-4de2-8c92-d82d436a25a4'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'medical claim denial, appeal','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f87839a8-0cf2-4de2-8c92-d82d436a25a4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a03eb95-7246-45dd-80a1-5cb92266f161'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Continuity of Care','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a03eb95-7246-45dd-80a1-5cb92266f161'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '28779a95-39b4-428b-a2b8-a9788a834ec6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the PTO policy?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '28779a95-39b4-428b-a2b8-a9788a834ec6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '21c8a19a-980a-45ba-be75-237ca9a81c77'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I request time off?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '21c8a19a-980a-45ba-be75-237ca9a81c77'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fc36ed46-aa24-43e8-bcfe-8a74d6beb91b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Unlimited PTO — how does it work?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fc36ed46-aa24-43e8-bcfe-8a74d6beb91b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '12c7ee51-11e9-4574-9210-da75f3838593'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I carry over unused PTO?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:23.755845+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '12c7ee51-11e9-4574-9210-da75f3838593'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1bf161c0-170c-4ac6-9429-84bf47862606'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'prior authorization','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1bf161c0-170c-4ac6-9429-84bf47862606'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '60373536-acd4-4cbb-9a92-02032e375e80'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the task to review employee probations?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '60373536-acd4-4cbb-9a92-02032e375e80'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'feafabd8-4898-4a5d-822f-c022e00abf9d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'secondary coverage','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'feafabd8-4898-4a5d-822f-c022e00abf9d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '62c334d2-d060-4f28-aa3a-b769e715e416'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Netherlands stipend, not active','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '62c334d2-d060-4f28-aa3a-b769e715e416'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9188684c-fa72-4481-8517-af550c34beb3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who do I contact for technical difficulties completing my General Security Awareness training?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9188684c-fa72-4481-8517-af550c34beb3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '773f6c11-be40-42a5-85d0-af15d7fecce7'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Spain pension cancel','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '773f6c11-be40-42a5-85d0-af15d7fecce7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db2c1e60-c4d0-4cd0-b82b-fa09e74e89aa'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'France Travail','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db2c1e60-c4d0-4cd0-b82b-fa09e74e89aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8c404597-8a9c-4a5f-95a1-a1dc116cbc5f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I upload my detailed assessment document for a promotion nomination?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8c404597-8a9c-4a5f-95a1-a1dc116cbc5f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4554062c-9096-4a47-b5eb-1285b368f22d'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'SVA Zurich, AVC, voluntary contribution','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4554062c-9096-4a47-b5eb-1285b368f22d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fd6c14cd-0bc6-40f3-b451-3eb4e9b7fce7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What does the wellness or fitness reimbursement benefit cover?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fd6c14cd-0bc6-40f3-b451-3eb4e9b7fce7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1766f0a7-f05f-4b8f-ae9a-2a77d3842e3a'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'visa','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1766f0a7-f05f-4b8f-ae9a-2a77d3842e3a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '90f098ec-36a7-4a87-925d-60d93ca3182f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'work permit','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '90f098ec-36a7-4a87-925d-60d93ca3182f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8347270-9a50-466c-8a60-7359e4b4ea5f'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'expatriate, immigration','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8347270-9a50-466c-8a60-7359e4b4ea5f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9de68e5c-e842-4a49-b641-36ab073eda79'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Law','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9de68e5c-e842-4a49-b641-36ab073eda79'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '983f3064-c4f6-4e73-a1fa-2ef3963d6db5'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Legal','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '983f3064-c4f6-4e73-a1fa-2ef3963d6db5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '96072b74-aa0a-45cd-87b6-b901417ce321'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Whistleblower','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '96072b74-aa0a-45cd-87b6-b901417ce321'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8e3192d4-1247-4453-bdcc-2705ecb3d0e3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get an employment verification letter from People Ops?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8e3192d4-1247-4453-bdcc-2705ecb3d0e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '18f0c38c-45a1-4b5e-9ac5-a32350474378'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Age, agism','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '18f0c38c-45a1-4b5e-9ac5-a32350474378'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8a0fea6c-6358-456b-b6e7-70aab5d6eb56'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Different treatment','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8a0fea6c-6358-456b-b6e7-70aab5d6eb56'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '01040274-5071-4e5b-b089-bfddda58e92f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I assign an authorized representative for my I-9 reverification?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '01040274-5071-4e5b-b089-bfddda58e92f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '084645ba-3100-4499-9f2c-87587f438488'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I drop off my contractor laptop and pick up my new one during onboarding in SF?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '084645ba-3100-4499-9f2c-87587f438488'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5b07f922-2623-441c-976e-65afd9012310'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the annual remote work duration guidelines for employees based in Bengaluru?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5b07f922-2623-441c-976e-65afd9012310'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '69c3145b-dcbd-47fc-811d-7b1b554f2bd2'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Toxic','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '69c3145b-dcbd-47fc-811d-7b1b554f2bd2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ff32278-c1dc-4beb-b2ed-ff3d077a83d1'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Unsafe','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ff32278-c1dc-4beb-b2ed-ff3d077a83d1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0e6cf2ea-65c7-4ee9-ae08-ecc8620ad598'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Victim','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0e6cf2ea-65c7-4ee9-ae08-ecc8620ad598'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77df91de-8cc0-4827-87fb-dc54d50f02df'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I nominate myself or someone else for a promotion?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77df91de-8cc0-4827-87fb-dc54d50f02df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd24d5b54-0602-4607-8c8b-908e5386e71c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the remote work and working-from-abroad policy?','utterance'::public."utterance_type_enum",'2026-07-14 18:28:08.886755+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:28:08.886755+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd24d5b54-0602-4607-8c8b-908e5386e71c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a7dc2b50-60e9-441d-a01d-6467b2a76346'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Violence','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a7dc2b50-60e9-441d-a01d-6467b2a76346'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b647cc31-74ba-4f3e-912b-1fc75f3d2895'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Threat','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b647cc31-74ba-4f3e-912b-1fc75f3d2895'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3a754306-4317-405d-932c-60595325cb55'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'Ethnicity','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3a754306-4317-405d-932c-60595325cb55'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f87fa33a-121d-418f-a91c-2020a6cfbab9'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'benefits continuation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f87fa33a-121d-418f-a91c-2020a6cfbab9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b4f5dfc-5405-4fad-95d0-2aa5a93af0ea'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the steps for a new employee in the ANZ region to sign up for health insurance benefits?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:15.21269+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:15.21269+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b4f5dfc-5405-4fad-95d0-2aa5a93af0ea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3c257f57-1d1b-4ae8-bed4-6cc931e77cad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Australia Carer''s Leave and how do I apply?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:15.21269+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:15.21269+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3c257f57-1d1b-4ae8-bed4-6cc931e77cad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c508b0e1-b411-4e98-ae4c-5586f36746f2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is on-call pay processed for employees supporting production environments outside regular hours?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:15.21269+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:15.21269+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c508b0e1-b411-4e98-ae4c-5586f36746f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0dd93c66-2745-4e63-b4e8-d7aa84731788'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'disabled child','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0dd93c66-2745-4e63-b4e8-d7aa84731788'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cfc215ed-273d-4c34-9720-167909be9640'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'retroactive enrollment','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cfc215ed-273d-4c34-9720-167909be9640'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5369b271-7e7f-41d3-a0ab-c6e9dc584741'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How are retirement or pension contributions handled for Argentina employees?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:15.21269+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:15.21269+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5369b271-7e7f-41d3-a0ab-c6e9dc584741'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd01134fc-338d-4fbf-8329-d0906553d324'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I cannot find the Okta Essentials on-demand course in Cornerstone — where is it?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:15.21269+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:15.21269+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd01134fc-338d-4fbf-8329-d0906553d324'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c6cca892-432b-455b-a86f-7145fd8afa40'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can my manager send my review back to me in Workday?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c6cca892-432b-455b-a86f-7145fd8afa40'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11b3b3c0-ed09-4f10-b9a8-66f24564effe'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'HIPAA','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11b3b3c0-ed09-4f10-b9a8-66f24564effe'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3ce13b5d-fd2b-41e0-b378-bd13c2c4076e'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'dental claim denial','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3ce13b5d-fd2b-41e0-b378-bd13c2c4076e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'de48bb8b-f9c4-47dc-9bca-532869a7841c'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'denied coverage','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'de48bb8b-f9c4-47dc-9bca-532869a7841c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43d9b043-38cd-4b58-b066-0a12922953ac'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'contract dispute','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43d9b043-38cd-4b58-b066-0a12922953ac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b82033d4-c024-4e1d-b98b-0473676c4f8f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How are retirement contributions handled for employees in my country?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b82033d4-c024-4e1d-b98b-0473676c4f8f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a4fc9490-627d-4121-84ab-4b218bfee764'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'claim issue','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a4fc9490-627d-4121-84ab-4b218bfee764'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ea6c1052-b3da-4dd7-9fd2-d6de9ceb11a8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do pension or retirement contributions work where I am based?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ea6c1052-b3da-4dd7-9fd2-d6de9ceb11a8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c551f53d-d213-400e-b3af-2d836379bc91'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I can''t find a course in Cornerstone','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c551f53d-d213-400e-b3af-2d836379bc91'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '819c9603-6812-415e-b3d8-47ad64bd5e25'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I submit a promotion nomination in Workday?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '819c9603-6812-415e-b3d8-47ad64bd5e25'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e820ebd8-873e-4fd2-9f7f-7a2e23326839'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Okta''s policy if an employee is arrested or served legal process?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e820ebd8-873e-4fd2-9f7f-7a2e23326839'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1920f2cc-0231-45c5-8930-c41358c0bd9c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the per diem rate?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1920f2cc-0231-45c5-8930-c41358c0bd9c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '12b92947-8cfd-40d4-8377-7f3eb1eeaea5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What''s the meal reimbursement limit?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '12b92947-8cfd-40d4-8377-7f3eb1eeaea5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'de111520-7c9a-49e8-a875-9c2537bfaa9d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are the spending limits?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'de111520-7c9a-49e8-a875-9c2537bfaa9d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5c797ba2-2b68-4917-a348-2d9ff6ac1cf8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Mileage reimbursement rate','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5c797ba2-2b68-4917-a348-2d9ff6ac1cf8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6e195c0b-c7f3-42e3-b67c-9f3634534cf6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to file an expense claim','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6e195c0b-c7f3-42e3-b67c-9f3634534cf6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9d45363f-8c42-4432-9ade-38ee11dcb936'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Expense report submission deadline','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9d45363f-8c42-4432-9ade-38ee11dcb936'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b3a0c56b-26ec-4b66-a477-82304fa54209'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Lost my receipt, what do I do?','utterance'::public."utterance_type_enum",'2026-03-19 20:49:19.430477+05:30','system','system','2026-04-23 00:41:24.111723+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b3a0c56b-26ec-4b66-a477-82304fa54209'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bd2833a5-6da9-484e-ac48-172a778c14dd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I applied for a corporate Amex card but have not received the Amex link yet — did something go wrong?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bd2833a5-6da9-484e-ac48-172a778c14dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e90db9de-019b-4448-a8a9-85e8f88abf38'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'There is a duplicate charge on my corporate Amex card from an airline — can you help resolve it?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e90db9de-019b-4448-a8a9-85e8f88abf38'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ec8d006-4d0f-4ac3-ad5b-cf44ab790379'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My corporate Amex payment is due and I am worried my card will be frozen while traveling — can you help?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ec8d006-4d0f-4ac3-ad5b-cf44ab790379'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd8ff10cc-66cd-48db-802f-90f0b14c9cfa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Who approves my out-of-policy travel requests?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd8ff10cc-66cd-48db-802f-90f0b14c9cfa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a72d2f74-1149-4444-b3a8-f16a1625378f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What qualifies as a life event gift?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a72d2f74-1149-4444-b3a8-f16a1625378f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2c852ce5-83af-4afe-8207-deda028569f7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the delivery time for my corporate Amex card?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2c852ce5-83af-4afe-8207-deda028569f7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c59ca394-da45-4af8-93a4-15c14d1a4c86'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I accidentally charged a personal expense to my corporate Amex card — how do I pay it back?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c59ca394-da45-4af8-93a4-15c14d1a4c86'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6ad1200d-b01b-4f3c-9f19-5508ea34fc72'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have a negative balance on my corporate Amex from an overpayment — how do I get refunded?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6ad1200d-b01b-4f3c-9f19-5508ea34fc72'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0c64d29b-5f0a-49b5-b01a-ba7379e17e31'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can alcohol be reimbursed during team dinners?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0c64d29b-5f0a-49b5-b01a-ba7379e17e31'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a438ea57-81c2-438e-88cf-7ff2489ca631'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are birthday gifts reimbursable?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a438ea57-81c2-438e-88cf-7ff2489ca631'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ac3f0bf6-8fb3-4ba0-b2b9-ef7f7c64e56f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are meal receipts mandatory for all business meal submissions?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ac3f0bf6-8fb3-4ba0-b2b9-ef7f7c64e56f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e0fdaf24-3a09-45aa-9008-e2c50d393285'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I do not have cash or a personal credit card — how do I pay this expense?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e0fdaf24-3a09-45aa-9008-e2c50d393285'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1e7d71a6-0fbb-41c5-8000-73285e5651c6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'There are no train options on Navan for my route — how should I book travel?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1e7d71a6-0fbb-41c5-8000-73285e5651c6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '49a94485-a26a-466f-a809-9b96ff64844a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the best way to expense checked baggage?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '49a94485-a26a-466f-a809-9b96ff64844a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2b490272-ccdd-4a8a-86dc-954e24f20904'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have an unknown charge on my corporate card that I did not make — how do I dispute it?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2b490272-ccdd-4a8a-86dc-954e24f20904'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '324aca9b-5fa3-45e3-86ad-0d9bb852a75f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I delegate expense submission while I am on leave?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '324aca9b-5fa3-45e3-86ad-0d9bb852a75f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9a562af7-6e24-46fa-bb5d-16ce77a545e9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What qualifies as necessary office equipment under the WFH policy?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9a562af7-6e24-46fa-bb5d-16ce77a545e9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ffcf102f-faeb-4ed6-ba43-f95fc1bb1d3c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are SVPs automatically eligible for business class flights?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ffcf102f-faeb-4ed6-ba43-f95fc1bb1d3c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '372c5285-8570-425f-b7b6-95c810e67085'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense internet setup charges for my home office?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '372c5285-8570-425f-b7b6-95c810e67085'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2733ff97-e583-4047-9867-509c74289ac6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the receipt policy for expenses?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2733ff97-e583-4047-9867-509c74289ac6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '25d5d1f2-7157-4ce9-a123-03d3c5841419'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can a tablet be reimbursed as office equipment?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '25d5d1f2-7157-4ce9-a123-03d3c5841419'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '199bd15c-0f2e-44c6-845d-b50e9bac2873'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am getting an authorization error logging into the Amex website with my corporate card application ID.','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '199bd15c-0f2e-44c6-845d-b50e9bac2873'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5dc7eea4-1d3d-4187-89ff-8e28a30f6904'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am getting a duplicate validation error on my expense claim in Workday — how do I fix it?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5dc7eea4-1d3d-4187-89ff-8e28a30f6904'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b97c452c-0b19-4837-b229-72823eb2c635'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a standing desk converter?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b97c452c-0b19-4837-b229-72823eb2c635'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6abf0313-4858-4479-8d7a-401287f1744b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can headphones be reimbursed under office equipment?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6abf0313-4858-4479-8d7a-401287f1744b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eb079769-bf34-4d34-9646-f17cc3d0c1b8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can loyalty status justify booking a higher airfare class?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eb079769-bf34-4d34-9646-f17cc3d0c1b8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '50766dcc-faed-485d-9fb2-b1a46fef1523'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When is it mandatory to use the corporate travel card?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '50766dcc-faed-485d-9fb2-b1a46fef1523'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '642bec7f-71ae-4a2d-9bf5-241a58bb03aa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When is premium economy allowed for flights?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '642bec7f-71ae-4a2d-9bf5-241a58bb03aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95952ec3-abc0-4639-a684-8e24698bc621'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I book business class due to a medical condition and my doctor''s recommendation?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95952ec3-abc0-4639-a684-8e24698bc621'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'efd71296-4f2c-41a7-bda0-182c21a02e84'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What cabin class can I book with VP approval for a long-haul flight?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'efd71296-4f2c-41a7-bda0-182c21a02e84'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8b773c6a-4899-4409-8971-1f1fe4f43eac'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Where do I upload my personal payment confirmation for an Amex charge in Workday?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8b773c6a-4899-4409-8971-1f1fe4f43eac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b7542d6b-ad5a-48c1-9e40-1969c26d628c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is there a cap on home office reimbursement for remote employees?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b7542d6b-ad5a-48c1-9e40-1969c26d628c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '24f91714-9c3f-4739-88c8-7e5639b1ee71'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I close my corporate Amex card?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '24f91714-9c3f-4739-88c8-7e5639b1ee71'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07b4d51b-4ad1-477d-82df-9bed75179128'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to extend my business trip by a couple of days — what should I do?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07b4d51b-4ad1-477d-82df-9bed75179128'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3ebd068d-f74c-4523-99ad-fdbffd19b99a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are flowers for a coworker reimbursable?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3ebd068d-f74c-4523-99ad-fdbffd19b99a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1ecb9142-bb84-4ab4-813e-2d7b1b5338b8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I use the $500 new hire work-from-home setup allowance?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1ecb9142-bb84-4ab4-813e-2d7b1b5338b8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '23579fa5-c66b-46d1-8724-1a8d3bf524aa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense meals during internal training sessions?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '23579fa5-c66b-46d1-8724-1a8d3bf524aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77f6bfe3-6752-4866-9c3e-7635d94c2e25'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am working remotely for a day or two during my PTO trip — what do I need to consider?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77f6bfe3-6752-4866-9c3e-7635d94c2e25'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f931f6df-459d-4201-a8b9-fa68ef08e76d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense my cell phone and internet?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f931f6df-459d-4201-a8b9-fa68ef08e76d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c90167e0-3dbd-43ed-8501-2569a0d2f77e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is airfare allowed to be charged to the corporate travel card?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c90167e0-3dbd-43ed-8501-2569a0d2f77e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'df20d323-161e-4f15-b8e0-960345a275b7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I request an extra hotel night to avoid taking a red-eye flight?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'df20d323-161e-4f15-b8e0-960345a275b7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0113326c-035d-4452-aa18-ff61f467433c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I got locked out of my corporate card application after clicking the terms and conditions link — can you help me complete it?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0113326c-035d-4452-aa18-ff61f467433c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '850b20af-195b-4fdd-a9ec-38cdff58e2d6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My baggage was delayed and I had to buy emergency clothes — can I expense them?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '850b20af-195b-4fdd-a9ec-38cdff58e2d6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '739838e0-d6a2-4ebf-8581-386328c672be'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is premium seating allowed for domestic flights over a certain duration?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '739838e0-d6a2-4ebf-8581-386328c672be'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '88ba421f-b372-44fb-889c-c0c9ce2450fe'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Does Okta pay the corporate Amex card directly after I submit an expense report?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '88ba421f-b372-44fb-889c-c0c9ce2450fe'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e71e2bae-e2de-4073-882a-6223355a9449'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can my team expense their own food up to a limit for a virtual team meeting?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e71e2bae-e2de-4073-882a-6223355a9449'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ae169be4-bd52-425f-aeed-4741cb48b1ba'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are gift cards or gift certificates allowed for employee recognition programs?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ae169be4-bd52-425f-aeed-4741cb48b1ba'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0b231194-f81a-41ab-be16-3728f29b3004'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a team dinner with my direct reports?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0b231194-f81a-41ab-be16-3728f29b3004'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c9a2a913-47eb-4752-9e1b-776f5848da4f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When should Procurement be involved in a purchase?','utterance'::public."utterance_type_enum",'2026-07-14 18:27:55.942711+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-14 18:27:55.942711+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c9a2a913-47eb-4752-9e1b-776f5848da4f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ca2c1f1-ecbd-4934-8ced-c636f2ffda04'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When I book a hotel on Navan, is payment charged at booking or at check-in/check-out?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ca2c1f1-ecbd-4934-8ced-c636f2ffda04'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8e364c8a-7ef9-474d-9add-a1e4e74c05a0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is it a violation to mischaracterize an improper transaction in an expense report?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8e364c8a-7ef9-474d-9add-a1e4e74c05a0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81422a20-5be2-4106-818f-16ae82bc1067'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How many days does it take for corporate card transactions to clear and sync to Workday?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81422a20-5be2-4106-818f-16ae82bc1067'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '82d1d057-8be4-41a9-ac49-54d01ceff505'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When paying for subscription software on my corporate card, which address should I use — an Okta address or my personal address?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '82d1d057-8be4-41a9-ac49-54d01ceff505'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bed98b14-63f9-4d03-b6ce-44fa39ec4eac'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What do I do if I get into an accident in a business rental car?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bed98b14-63f9-4d03-b6ce-44fa39ec4eac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a242ae1f-37f6-4458-aac6-32fb75425f8f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My hotel rate is above the city cap because of a city-wide conference — will it be approved?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a242ae1f-37f6-4458-aac6-32fb75425f8f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6e63c99f-e0d7-494f-ae20-ebad66fe6234'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What details must be included in documentation for third-party payments?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6e63c99f-e0d7-494f-ae20-ebad66fe6234'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a3123ea0-d0c4-45e8-a3fc-9444849f91b3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the approval process for traveling to high-risk or restricted international regions?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a3123ea0-d0c4-45e8-a3fc-9444849f91b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e3a9d5e8-dc0e-48a1-8f93-e81325e9aee9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Does Okta cover the cost of Global Entry or TSA PreCheck?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e3a9d5e8-dc0e-48a1-8f93-e81325e9aee9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '17369072-2caa-4889-a0b1-8f34578bbf24'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Do I need to purchase additional rental car insurance at the counter for business travel?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '17369072-2caa-4889-a0b1-8f34578bbf24'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8dc58329-4af9-416a-a058-8ba758ca403a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I submit an initial Lighthouse request for a corporate Amex card?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8dc58329-4af9-416a-a058-8ba758ca403a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3ff76f9-2d96-4fc6-ab5d-6d882c313fcb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if I book a non-refundable flight on Navan, cancel it, and get an airline credit instead of a refund?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3ff76f9-2d96-4fc6-ab5d-6d882c313fcb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '91968d1c-422e-4fc4-a4ab-114ca96d764d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Which countries are eligible for the Amex Corporate Travel Card program?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '91968d1c-422e-4fc4-a4ab-114ca96d764d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7be024ba-a05c-4983-9fa9-6efb13f5b171'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'For group transportation, can I put it on my corporate card or does it need to go through Scout/procurement?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7be024ba-a05c-4983-9fa9-6efb13f5b171'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2976b8da-5517-411e-9a5a-e11e81ddb2e8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I use Okta''s corporate discount codes for car rentals on my personal vacation?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2976b8da-5517-411e-9a5a-e11e81ddb2e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7f028e8c-feca-4792-8828-4288feb6d698'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Does applying for the corporate Amex card involve a hard or soft credit pull?','utterance'::public."utterance_type_enum",'2026-07-15 15:47:13.442742+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-15 15:47:13.442742+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7f028e8c-feca-4792-8828-4288feb6d698'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7cc39429-3feb-4102-b6fa-ef5123791a32'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I get reimbursed for my home internet?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7cc39429-3feb-4102-b6fa-ef5123791a32'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e6221e7d-3746-435e-997f-629877827d4d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the approval process for purchasing software?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e6221e7d-3746-435e-997f-629877827d4d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '612b2ae0-028b-4c98-bc27-e82d138ae3f0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are meals reimbursable during training sessions or seminars?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '612b2ae0-028b-4c98-bc27-e82d138ae3f0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a82e0bc7-6f7d-4fde-b578-87f7d0242288'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I contact the travel team?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a82e0bc7-6f7d-4fde-b578-87f7d0242288'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3000961f-f0b1-4071-8f16-9bb060ad2ac9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Do group bookings need to go through procurement or Scout?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3000961f-f0b1-4071-8f16-9bb060ad2ac9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bf91115c-b10c-4e8f-bd23-76b023abc510'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When can I book business class on a long-haul flight?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bf91115c-b10c-4e8f-bd23-76b023abc510'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a93732e4-724f-4722-abbd-48bd8a67d82c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Workday shows a duplicate validation error on my mobile and internet claims','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a93732e4-724f-4722-abbd-48bd8a67d82c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '41995ff3-4384-4d58-8479-2e985ef0c0e5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I skip the procurement process for a purchase?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '41995ff3-4384-4d58-8479-2e985ef0c0e5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1b1aeb3a-3aff-4cf0-ac68-2ef21cd92d15'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I resolve a false duplicate flag on my expense report?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1b1aeb3a-3aff-4cf0-ac68-2ef21cd92d15'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b4a68e89-6663-4638-aa33-4ee056b97dd8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I buy software on a personal credit card and expense it later?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b4a68e89-6663-4638-aa33-4ee056b97dd8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5fc14cfd-2639-4ff4-9fbd-998b3a06d350'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I use my corporate card for a group booking or do I need procurement approval?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5fc14cfd-2639-4ff4-9fbd-998b3a06d350'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6edfd683-89bb-4fd4-b809-9d47b0337168'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the mobile and internet reimbursement policy?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6edfd683-89bb-4fd4-b809-9d47b0337168'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1488dd85-1f8e-49aa-acbf-acc3abf8da22'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a trusted traveler program like Global Entry?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1488dd85-1f8e-49aa-acbf-acc3abf8da22'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d6b3dd6-e115-48dd-8891-e55567b54e95'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to extend my business trip by a couple of days, what should I do?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d6b3dd6-e115-48dd-8891-e55567b54e95'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e33ee55e-f049-4b71-9ecf-9d89a7ed98d9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I book a train outside of Navan?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e33ee55e-f049-4b71-9ecf-9d89a7ed98d9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b86bc115-0447-4525-b7e1-a9ea3aba31ac'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What can I buy with the new hire home office stipend?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b86bc115-0447-4525-b7e1-a9ea3aba31ac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cb8781f9-ed00-4bb7-9aa7-7011be138cc8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I reach Navan travel support by phone?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cb8781f9-ed00-4bb7-9aa7-7011be138cc8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '36e904c0-d62d-4393-808b-f19a9200a5b6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if I bypass procurement?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '36e904c0-d62d-4393-808b-f19a9200a5b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ca86774-b68a-43fb-9084-858acd229ff9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I authorize my team to expense meals for a virtual event?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ca86774-b68a-43fb-9084-858acd229ff9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '52cf36f3-de47-485a-94ea-0fa4da040cf7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is a team dinner with my team reimbursable?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '52cf36f3-de47-485a-94ea-0fa4da040cf7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f4ac36d3-125a-4d6d-b776-80cd341f00a5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are the flight cabin class rules for long flights?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f4ac36d3-125a-4d6d-b776-80cd341f00a5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9187725-7a43-4426-861d-0f92d904d895'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What documentation do I need to submit for a reimbursement?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9187725-7a43-4426-861d-0f92d904d895'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11ce73b0-6c38-442d-91cf-50d15ccbd46f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Does Okta reimburse Global Entry or TSA PreCheck?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11ce73b0-6c38-442d-91cf-50d15ccbd46f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '196b74dc-ba45-4775-8f48-c5c0fe3b9cf8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are the receipt requirements for business meals?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '196b74dc-ba45-4775-8f48-c5c0fe3b9cf8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '70cda18e-918f-4784-8b62-0bf51d16c9ea'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is it a policy violation to use my personal card for business expenses?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '70cda18e-918f-4784-8b62-0bf51d16c9ea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '44a707ee-653e-4620-8846-288a2dbbf9b3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When is it acceptable to use a personal card for business expenses?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '44a707ee-653e-4620-8846-288a2dbbf9b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1e225feb-0d61-43e2-b6ef-e55b2dcea61e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are meal receipts mandatory for business meal submissions?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1e225feb-0d61-43e2-b6ef-e55b2dcea61e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0acc4dc8-6fa4-43ff-a3d5-5741083c7c4a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My bill is being flagged as a duplicate because of a billing cycle shift','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0acc4dc8-6fa4-43ff-a3d5-5741083c7c4a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '15d1386a-ee33-4dcf-aa24-a82f26b46ccb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Do I need a receipt for every business meal?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '15d1386a-ee33-4dcf-aa24-a82f26b46ccb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e431eb1f-f51b-441e-b306-054ea3280f90'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When is a hotel booked on Navan charged, at booking or at check-in?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e431eb1f-f51b-441e-b306-054ea3280f90'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a994a90a-44ef-48a7-8d4d-d1429377f350'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I extend my stay during a business trip?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a994a90a-44ef-48a7-8d4d-d1429377f350'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8707f6a2-bf72-4c82-a23f-292cf9deef21'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I find which line item is causing a duplicate error in Workday?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8707f6a2-bf72-4c82-a23f-292cf9deef21'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1735c005-3a22-44fa-95d2-be51c5020729'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What office equipment can I expense for working from home?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1735c005-3a22-44fa-95d2-be51c5020729'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '65247ec1-870c-47c4-9fce-53b7d85c7684'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I expense my mobile phone bill?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '65247ec1-870c-47c4-9fce-53b7d85c7684'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e580f62c-c329-407a-984d-29fdd29743b7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I purchase software through Scout or Lighthouse?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e580f62c-c329-407a-984d-29fdd29743b7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dd936fa2-1d4b-4f42-92b2-3e1551efa2e7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What cabin class can I book with VP approval for a long flight?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dd936fa2-1d4b-4f42-92b2-3e1551efa2e7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e44b9fd6-801f-4625-8a24-5e61bcfa5153'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'There are no train options on Navan, how should I book train travel?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e44b9fd6-801f-4625-8a24-5e61bcfa5153'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3bd49d56-f694-4ae8-8295-1a9a1bdd608a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I book train travel when Navan does not show options?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3bd49d56-f694-4ae8-8295-1a9a1bdd608a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '84c61d6b-43fa-4162-aaaf-dbeb7f481716'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the policy on meals for virtual meetings?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '84c61d6b-43fa-4162-aaaf-dbeb7f481716'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a50ea730-1b77-4b20-bceb-b642fcea5765'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What supporting documents are required for office equipment reimbursement?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a50ea730-1b77-4b20-bceb-b642fcea5765'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9cf46b5-b62f-467a-92db-b0af5bdd25cc'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I use my work-from-home setup budget as a new hire?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9cf46b5-b62f-467a-92db-b0af5bdd25cc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e5896d95-4a0a-4a36-9bd6-b52163ab0373'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the per-person limit for an internal team meal?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e5896d95-4a0a-4a36-9bd6-b52163ab0373'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3c0955b-1455-4af3-ad1e-e65d987197db'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the best way to expense baggage fees?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3c0955b-1455-4af3-ad1e-e65d987197db'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3f8a237e-eec8-41f0-9499-7eca55f45169'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When do I get charged for a hotel booked through Navan?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3f8a237e-eec8-41f0-9499-7eca55f45169'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e6261f3a-a405-4326-8a97-b6e16f1da2a4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense checked bags for business travel?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e6261f3a-a405-4326-8a97-b6e16f1da2a4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '997db6b8-c2a4-48f9-b13a-194158ff9dfd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I expense checked baggage fees?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '997db6b8-c2a4-48f9-b13a-194158ff9dfd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8eb28c41-807a-4c2f-acc9-c6afd885b205'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I put group transportation on my corporate card?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8eb28c41-807a-4c2f-acc9-c6afd885b205'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '91909a0f-c2e8-4b9a-b9de-9c8f3ec0162f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is there a phone number I can call for the travel team?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '91909a0f-c2e8-4b9a-b9de-9c8f3ec0162f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd21572e9-141a-4ae3-a03d-7253131fb439'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I use the new hire work-from-home setup allowance?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd21572e9-141a-4ae3-a03d-7253131fb439'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd3948858-416f-47ed-a059-65ae41f08bc5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What home office items are reimbursable?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd3948858-416f-47ed-a059-65ae41f08bc5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c6b18873-976b-483a-aec2-4f60b5be3e78'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if I use a personal card instead of the corporate card?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c6b18873-976b-483a-aec2-4f60b5be3e78'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e6831132-770d-4aa4-9c77-cadbcb7f1103'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense food and drinks for a virtual meeting?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e6831132-770d-4aa4-9c77-cadbcb7f1103'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '02a3f3ab-c5ec-4f5a-bb46-5a0bb42fd927'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the process to extend a work trip for business reasons?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '02a3f3ab-c5ec-4f5a-bb46-5a0bb42fd927'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1ee993a-99fe-438a-9634-f97b0949ae0f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Am I allowed to book business class for a customer visit?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1ee993a-99fe-438a-9634-f97b0949ae0f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3701f0ef-990c-47d2-98f1-05909573ec34'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Workday is flagging my expense as a duplicate, what should I do?','utterance'::public."utterance_type_enum",'2026-07-16 13:32:46.941262+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:32:46.941262+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3701f0ef-990c-47d2-98f1-05909573ec34'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e94e6976-2558-43d0-8c1a-04f605692439'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to claim my new hire home office stipend for equipment purchases','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e94e6976-2558-43d0-8c1a-04f605692439'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11d623cc-f62e-48bd-a1c8-abcb92c6618d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to settle outstanding corporate card charges using my personal card, please help me do that','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11d623cc-f62e-48bd-a1c8-abcb92c6618d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1eed35d-0e17-4838-b941-ea53f8547eb0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have left the company but still have outstanding expense payments that were never processed, please help','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1eed35d-0e17-4838-b941-ea53f8547eb0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5da2ee28-321f-4676-ae17-277056b6c308'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I was reimbursed a different amount than what I submitted, I need to dispute this','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5da2ee28-321f-4676-ae17-277056b6c308'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '183dba5c-de62-48fc-9cfe-ceddee8baee8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please submit an expense claim for an ESTA or travel entry fee I paid for a work trip','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '183dba5c-de62-48fc-9cfe-ceddee8baee8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '281e508e-2d5c-4570-90aa-544474d255e4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please check on a stalled expense report and help move it forward','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '281e508e-2d5c-4570-90aa-544474d255e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '64c6da9d-89dd-4072-b37d-716986ea0059'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I submitted my expense report but have not received payment, please check the status','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '64c6da9d-89dd-4072-b37d-716986ea0059'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '388fc3f6-6d3e-417b-9aa0-2e6f9dd12d19'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please help me claim a wellness-related expense through the OktaWell program','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '388fc3f6-6d3e-417b-9aa0-2e6f9dd12d19'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'baa56e19-a80b-4e54-b853-85ac3121a532'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'A personal auto-renewal was billed to my corporate card, please help me reverse it','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'baa56e19-a80b-4e54-b853-85ac3121a532'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3790c368-40db-4095-86e9-e3f219c918b5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need help submitting out-of-pocket expenses from my onboarding trip through Navan or Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3790c368-40db-4095-86e9-e3f219c918b5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a6e8ed4f-8650-4375-a62e-2e14d62d7bc2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to raise a ticket to dispute an overcharge and get the difference refunded','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a6e8ed4f-8650-4375-a62e-2e14d62d7bc2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8504052a-9a0f-4c37-a1ec-77293f951aa5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I''d like to update my expense payment election in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8504052a-9a0f-4c37-a1ec-77293f951aa5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1963ad31-bcde-4070-8fc6-b21a876b6ee0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need a ticket raised to fix a Workday error that is preventing me from submitting my expenses','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1963ad31-bcde-4070-8fc6-b21a876b6ee0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a3d7b7b5-b847-4872-858d-9905ab4478df'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to claim a Global Entry or TSA PreCheck fee as a business travel expense','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a3d7b7b5-b847-4872-858d-9905ab4478df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '894e502a-594e-44f4-83c7-e40789992e29'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My internet is bundled with other charges on my bill, I need help submitting the reimbursable portion','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '894e502a-594e-44f4-83c7-e40789992e29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eedbf685-1c33-4c13-9f9f-6b4a43225ff6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please help me get a refund or credit applied for an overpayment on my corporate card','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eedbf685-1c33-4c13-9f9f-6b4a43225ff6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5ab73147-53f3-4eab-b08b-738ddd746250'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please file a dispute for an unauthorized transaction on my corporate AMEX','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5ab73147-53f3-4eab-b08b-738ddd746250'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '633d4c1d-2a6b-4535-96a0-e79cbbf22bb2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please create an expense ticket to add a delegate to my Workday expense account','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '633d4c1d-2a6b-4535-96a0-e79cbbf22bb2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '668aa978-cf6c-4094-b0a9-1e49a7a78128'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My expense reimbursement was deposited into the wrong bank account, please update my payment election in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '668aa978-cf6c-4094-b0a9-1e49a7a78128'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8fc7fbfe-8f7d-4036-8ffd-a5ea0244f34d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My AMEX card stopped working on a business trip, I need it unblocked immediately','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8fc7fbfe-8f7d-4036-8ffd-a5ea0244f34d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '853d88d2-203a-4a05-bd43-639b1e80fed5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to submit a claim to expense a new mobile phone or device','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '853d88d2-203a-4a05-bd43-639b1e80fed5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f258d81-ea1d-4c0c-9ce5-dd1aaafc7f37'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I was billed more than the agreed amount by a vendor and need to open a dispute','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f258d81-ea1d-4c0c-9ce5-dd1aaafc7f37'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3019cddc-b730-4a02-880a-77dd2b7b81bd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to submit a reimbursement claim for a wellness purchase through OktaWell','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3019cddc-b730-4a02-880a-77dd2b7b81bd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '70afcabc-9448-4cc7-9b44-c4418d0183c5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My corporate AMEX was charged for a personal expense, I need this corrected','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '70afcabc-9448-4cc7-9b44-c4418d0183c5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5a79b00b-45d5-4f91-b549-73c6f00f8f8e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I''m having trouble submitting ground transportation or travel meal expenses in Workday, please help','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5a79b00b-45d5-4f91-b549-73c6f00f8f8e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2603a72b-7721-40bc-ae28-fe2f83160cb4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I still want to proceed with my corporate card application, what are the next steps?','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2603a72b-7721-40bc-ae28-fe2f83160cb4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '755738d5-2a6a-4ce3-86c5-d5b2db3fab75'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to update my payment election in Workday so my next reimbursement goes to the correct account','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '755738d5-2a6a-4ce3-86c5-d5b2db3fab75'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '111bd2b5-8d30-450d-87f4-4cd7728d307d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please open a ticket to update my direct deposit details for expense reimbursements in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '111bd2b5-8d30-450d-87f4-4cd7728d307d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3fb93fff-0bf9-46dd-a7ac-5628f92add15'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please remove my current Workday expense delegate and replace them with someone else','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3fb93fff-0bf9-46dd-a7ac-5628f92add15'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c1983050-9ba5-48a0-a866-16d6ad30af7b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to escalate an urgent corporate card block while I am traveling','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c1983050-9ba5-48a0-a866-16d6ad30af7b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e97d1505-d631-4092-8a2d-78007c523c91'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please open a ticket to help me submit my onboarding home office expenses','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e97d1505-d631-4092-8a2d-78007c523c91'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e28b6428-ed0f-43da-9fea-d7b34c5a3990'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please help me fix a Workday submission error on my expense report','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e28b6428-ed0f-43da-9fea-d7b34c5a3990'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3351017e-b32b-4e1b-86bf-7ede4a6c3c0a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My expense report has been stuck in Waiting on Expense Partner status for weeks, please escalate it','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3351017e-b32b-4e1b-86bf-7ede4a6c3c0a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '949bd51f-7d59-4af9-8cba-543548265965'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to resolve an AMEX KYC rejection on my corporate card application','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '949bd51f-7d59-4af9-8cba-543548265965'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '389fee7c-f0c8-43a3-8bf9-279202ebe928'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to dispute a vendor overcharge on my corporate card','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '389fee7c-f0c8-43a3-8bf9-279202ebe928'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '08fb9746-6435-49be-b79c-aa0d14fe11b2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to resolve a payment election error in Workday that is blocking my expense report submission','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '08fb9746-6435-49be-b79c-aa0d14fe11b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9137cb17-7e21-49c9-98c8-1865c052bd2e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please add a colleague as my Workday expense delegate while I am on leave','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9137cb17-7e21-49c9-98c8-1865c052bd2e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f614ee82-7d55-4242-8520-1622c758eafa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I received a notice about outstanding AMEX charges and have now submitted them, please confirm and reactivate my card','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f614ee82-7d55-4242-8520-1622c758eafa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '158d4b55-49db-47f8-8829-9c874dceeb72'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to link my corporate AMEX to my personal AMEX account to earn points, please initiate this','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '158d4b55-49db-47f8-8829-9c874dceeb72'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1e036055-809f-4c46-9838-b2db8914ccac'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please give me an update on the status of my pending corporate card application','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1e036055-809f-4c46-9838-b2db8914ccac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0c98b2f0-3487-466c-b0a0-a334dbf8401f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please help me fix an error when submitting my monthly mobile or internet expense','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0c98b2f0-3487-466c-b0a0-a334dbf8401f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'abbd80a6-3493-4ad8-ad29-7779a08f1c25'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please raise an expense ticket to reactivate my corporate card','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'abbd80a6-3493-4ad8-ad29-7779a08f1c25'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '34622282-1602-4b88-8ea2-720b823efeec'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My AMEX balance is negative after I was asked to repay a personal charge, I need this resolved','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '34622282-1602-4b88-8ea2-720b823efeec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '24d60508-59d5-4d4e-87aa-b00b3325774b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please escalate my corporate card application which failed the AMEX identity verification step','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '24d60508-59d5-4d4e-87aa-b00b3325774b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9fc90752-6c1f-4c8f-a1e5-1790547a65e9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please correct a reimbursement that was paid for the wrong amount','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9fc90752-6c1f-4c8f-a1e5-1790547a65e9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '115f988c-294c-47b4-a20b-dd21276cbb43'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to report a fraudulent charge on my corporate card that I did not authorize','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '115f988c-294c-47b4-a20b-dd21276cbb43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '27c621b7-c550-4448-85b3-b99cd0a8966f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please help me dispute and remove a charge I did not make on my corporate AMEX','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '27c621b7-c550-4448-85b3-b99cd0a8966f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '207696a7-9290-43cf-9bf5-11d9a9c75eb5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My corporate AMEX is being declined, please open a ticket to get it unblocked urgently','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '207696a7-9290-43cf-9bf5-11d9a9c75eb5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '344b9d24-279b-4f69-8e1f-984276459f80'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I''m a former employee with unpaid expenses, please escalate this to get them processed','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '344b9d24-279b-4f69-8e1f-984276459f80'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '67be99f6-4c52-44ca-95a3-5b9e129ebbd0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I''m trying to submit my mobile and internet expense but keep getting a Workday error','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '67be99f6-4c52-44ca-95a3-5b9e129ebbd0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '36588dba-0064-49ef-93fd-4b0a43852b46'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My corporate card application was approved internally but rejected during AMEX identity verification','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '36588dba-0064-49ef-93fd-4b0a43852b46'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c96a8aab-1b2c-4e45-9d78-f846a3d27f9f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please help me submit onboarding trip expenses that I can''t process through Navan','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c96a8aab-1b2c-4e45-9d78-f846a3d27f9f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1cbe168e-fdf6-4a12-8882-d52da238e754'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I accidentally made a manual payment to my corporate AMEX and now have a negative balance','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1cbe168e-fdf6-4a12-8882-d52da238e754'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1e6ca89-4c10-44f2-87d3-dab2258fa29d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to report a personal charge that was auto-billed to my corporate card','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1e6ca89-4c10-44f2-87d3-dab2258fa29d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'acb2c16d-c1ba-48f8-b700-4e07deddac07'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to submit a new hire home office equipment reimbursement request','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'acb2c16d-c1ba-48f8-b700-4e07deddac07'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ae28640-6356-4f53-bf6a-2acdd2425ce3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please process my WFH setup expenses as a new hire','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ae28640-6356-4f53-bf6a-2acdd2425ce3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a4e77fec-b4ce-4cdf-9ffb-794d1ef3fced'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please open a ticket to help me claim the internet portion of a bundled bill','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a4e77fec-b4ce-4cdf-9ffb-794d1ef3fced'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '31047b54-1362-45f2-b697-5d97398f9808'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to remove my corporate card from a personal app and reverse the accidental charge','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '31047b54-1362-45f2-b697-5d97398f9808'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e41ec440-fef3-47a0-8d05-32682c09327d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I''m getting a Workday error that my expense date is more than 45 days old, please help me fix this','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e41ec440-fef3-47a0-8d05-32682c09327d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '64a258fe-2755-4d22-ba29-e81e07a5d559'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to submit my monthly mobile and internet reimbursement in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '64a258fe-2755-4d22-ba29-e81e07a5d559'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '49b85fb5-4c4b-4b90-b4bc-dfb9d4d5c6cf'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can you open an expenses ticket to unblock my corporate card?','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '49b85fb5-4c4b-4b90-b4bc-dfb9d4d5c6cf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'de428b68-a516-4753-8e94-cd1a27176a91'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to request a temporary increase to my corporate card spending limit for a business trip','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'de428b68-a516-4753-8e94-cd1a27176a91'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '190af264-b013-432f-a61a-ebc88e95abdf'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to use my OktaWell balance to expense a fitness equipment purchase, please submit the claim','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '190af264-b013-432f-a61a-ebc88e95abdf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81292697-ca4c-4287-9b43-64ebc6612755'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I left Okta and have outstanding reimbursements and commission payments that need to be resolved','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81292697-ca4c-4287-9b43-64ebc6612755'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5371fbc2-6acd-47ef-bad3-ac997f715748'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My out-of-pocket expense report is not progressing, please open a ticket to investigate','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5371fbc2-6acd-47ef-bad3-ac997f715748'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bb41fc3b-926a-4a98-8fb1-7a8be5c3ea09'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to raise a ticket to report fraud on my corporate card','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bb41fc3b-926a-4a98-8fb1-7a8be5c3ea09'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b3d83b0-6f94-465b-bced-d52b82a3cfa3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please raise a ticket to review or increase the spend limit on my corporate AMEX','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b3d83b0-6f94-465b-bced-d52b82a3cfa3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '780ec5b4-9179-48b9-92f6-0e0470fc969b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please raise a ticket to get a vendor overcharge refunded to my corporate card','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '780ec5b4-9179-48b9-92f6-0e0470fc969b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '03fdb17e-2b5e-4e7e-98ef-3050dc54cfd3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please open a ticket to check if linking my corporate card to my personal account is allowed and process it','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '03fdb17e-2b5e-4e7e-98ef-3050dc54cfd3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '98d84623-0fcb-43ec-b45f-202992fbd17c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please open a ticket to correct a personal subscription that was charged to my AMEX','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '98d84623-0fcb-43ec-b45f-202992fbd17c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '539d2953-e9d3-455a-aef7-ee050f77b735'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please open a ticket to get my visa application fee reimbursed','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '539d2953-e9d3-455a-aef7-ee050f77b735'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07ee7c3c-bd73-4971-a2cd-fee7abfbef07'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please open a ticket to process an OktaWell reimbursement for a fitness or health purchase','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07ee7c3c-bd73-4971-a2cd-fee7abfbef07'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '10a22406-0208-47c2-a307-34e4bc57ec53'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to escalate an expense report that has not been paid after several weeks','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '10a22406-0208-47c2-a307-34e4bc57ec53'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e5652a2a-b8e0-4ab1-9dba-b8816a908fd3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I''m getting errors when trying to submit my monthly mobile and internet reimbursement in Workday','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e5652a2a-b8e0-4ab1-9dba-b8816a908fd3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '823c002d-e4e9-4fe8-a0dd-28840bb62771'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Please open a ticket to process a mobile phone reimbursement for me','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '823c002d-e4e9-4fe8-a0dd-28840bb62771'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95b3bf16-90ac-4b8c-a7d5-cdb3804efb00'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to raise a ticket because my reimbursement amount does not match my submission','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95b3bf16-90ac-4b8c-a7d5-cdb3804efb00'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5063bac7-109c-4e78-9b7c-96670690d276'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My corporate card was lost, I need to report it and flag any fraudulent charges','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5063bac7-109c-4e78-9b7c-96670690d276'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8be8e1ef-067f-4432-bcd7-22c4abd91ec4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to set up a Workday expense delegate so someone can submit and manage my reports while I''m away','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8be8e1ef-067f-4432-bcd7-22c4abd91ec4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7f1d9a07-314e-4e6a-8281-d6355c088739'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to file a reimbursement for a visa fee I paid out of pocket for a business trip','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7f1d9a07-314e-4e6a-8281-d6355c088739'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '27282ab8-80e8-40db-85bc-3a6b4a03d10e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I''m a new employee and having trouble submitting my first expense report, please open a ticket','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '27282ab8-80e8-40db-85bc-3a6b4a03d10e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9b14aee-14b9-4e08-8537-2f35021ba92f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have submitted all my outstanding expenses in Workday, please verify and clear them so my card is reactivated','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9b14aee-14b9-4e08-8537-2f35021ba92f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '860afe84-dc05-48ad-be2a-b9eac72c13e3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have not been reimbursed yet, please escalate my expense payment','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '860afe84-dc05-48ad-be2a-b9eac72c13e3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a8d73806-4c70-4cb6-aae9-17b8ffd7e954'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I want to update my Workday expense delegation to a new team member','utterance'::public."utterance_type_enum",'2026-07-16 20:25:54.230793+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 20:25:54.230793+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a8d73806-4c70-4cb6-aae9-17b8ffd7e954'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a3a06739-e18c-4e39-ad8b-c7e814d9775c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'employment verification letters','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a3a06739-e18c-4e39-ad8b-c7e814d9775c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '57c33571-120f-43fd-bc2d-1eba49deb61d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'headcount reporting','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '57c33571-120f-43fd-bc2d-1eba49deb61d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ae7e5f89-dfa1-4ba6-8bb3-2f6f8f6c20ec'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Cornerstone LMS administration','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ae7e5f89-dfa1-4ba6-8bb3-2f6f8f6c20ec'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1679543d-0ad5-427d-b8ff-1eeb6375b96c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'immigration and visa support','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1679543d-0ad5-427d-b8ff-1eeb6375b96c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a020f140-510b-4f5c-a844-f83969b0dc80'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'interview scheduling','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a020f140-510b-4f5c-a844-f83969b0dc80'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bafcfcaa-cee3-43a1-b672-1171747ffa54'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'salary band inquiries','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bafcfcaa-cee3-43a1-b672-1171747ffa54'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7fd82d5f-f932-403e-924a-f913d7b15f06'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Okta access management','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7fd82d5f-f932-403e-924a-f913d7b15f06'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7e716c69-26ec-4f66-9282-f2d355701af5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'badge and facility access','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7e716c69-26ec-4f66-9282-f2d355701af5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '72523592-1eb1-4912-9f81-e80e7bbaaa80'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'payroll audit submissions','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '72523592-1eb1-4912-9f81-e80e7bbaaa80'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd2276e7c-8df0-4a3f-8ddd-aca5683e9505'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'leave of absence requests','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd2276e7c-8df0-4a3f-8ddd-aca5683e9505'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '56028617-4709-41cd-b8b2-0edfb61cb2e7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'position management','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '56028617-4709-41cd-b8b2-0edfb61cb2e7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a68193d8-112c-4f66-9f33-5f05eb42c28f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'new hire setup','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a68193d8-112c-4f66-9f33-5f05eb42c28f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '58078326-e7c9-4086-ad27-3680680b0709'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Greenhouse requisition management','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '58078326-e7c9-4086-ad27-3680680b0709'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '55689d1d-d6af-4c1e-a2c3-adc00ce4e4d4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Xactly compensation issues','topic'::public."utterance_type_enum",'2026-07-16 20:31:37.429712+05:30','system','system','2026-07-16 20:31:37.429712+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '55689d1d-d6af-4c1e-a2c3-adc00ce4e4d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8dda76d5-2679-462c-99b9-ebe82691ab8f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am booking a business trip to London. Can I put the flight on my Amex corporate card, or do I have to book through Navan?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8dda76d5-2679-462c-99b9-ebe82691ab8f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '78b9a4b2-4450-4060-b429-aac137bccf34'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Do I need any approvals before booking through Navan? Or an invitation?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '78b9a4b2-4450-4060-b429-aac137bccf34'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '27fbb3b6-b5b2-479e-8d0f-0b6309952de2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am traveling on business and there is flooding happening in the area. What cabin class can I book for my 3 hour flight?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '27fbb3b6-b5b2-479e-8d0f-0b6309952de2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '28921067-cfa6-44dd-8f41-3537f87ca5f6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Who can approve business class travel?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '28921067-cfa6-44dd-8f41-3537f87ca5f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '53ec691f-8792-49d1-9d03-905872e4426f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Who is responsible for approving my Out of Policy travel requests?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '53ec691f-8792-49d1-9d03-905872e4426f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3c1ff0df-8de5-448c-a9ce-5b7a7aed0ebc'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What should I do if I have a safety emergency while traveling, such as being detained by immigration or airport security?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3c1ff0df-8de5-448c-a9ce-5b7a7aed0ebc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '30a172cc-957a-46d3-b3cc-a07068e7fa24'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'If I booked a flight using my personal card instead of through Navan, can I get reimbursed via Workday?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '30a172cc-957a-46d3-b3cc-a07068e7fa24'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da474886-55fb-4287-bd67-9b8bce081915'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am due to travel to an offsite. How do I book my flight, and is my health insurance active abroad?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da474886-55fb-4287-bd67-9b8bce081915'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fe6b24ab-090f-47be-b17b-ff5cfc500d0c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When is Premium Economy allowed?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fe6b24ab-090f-47be-b17b-ff5cfc500d0c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c9a51620-8a23-4084-8a32-c0930816250a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I book a flight directly with the airline if it is cheaper than Navan?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c9a51620-8a23-4084-8a32-c0930816250a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c024c56a-93aa-4653-9400-ba21139aa305'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Am I allowed to book directly with an airline or hotel and expense it later?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c024c56a-93aa-4653-9400-ba21139aa305'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '73d138a5-2e9e-4e2a-8e75-a37576e3f173'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What airfare class is allowed for flights under five hours?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '73d138a5-2e9e-4e2a-8e75-a37576e3f173'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '078a5848-8244-483f-bc2e-939221b4761b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I book the hotel provided by a conference I am attending, or do I need to go through Navan?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '078a5848-8244-483f-bc2e-939221b4761b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd452ae4a-b563-4322-9ed0-402288bd7183'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'There are no train options on Navan for a route from Seoul to Busan. How should I proceed?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd452ae4a-b563-4322-9ed0-402288bd7183'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab9bd759-b798-42f6-b8d5-da1439c14592'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'If your flight is 9 hours long and you are visiting a customer, what cabin are you allowed to book with VP approval?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab9bd759-b798-42f6-b8d5-da1439c14592'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b47c9c5f-1194-433d-9a6c-08e44b1d6ffa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is there anyone I can call within the travel team instead of using the self-service tools?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b47c9c5f-1194-433d-9a6c-08e44b1d6ffa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '81516ebd-6b0a-46aa-b0c5-ce33fbad3347'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What should I do if Navan shows No Results Found but the airline website has seats available?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '81516ebd-6b0a-46aa-b0c5-ce33fbad3347'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4497148c-ae19-4bd6-8559-ebf21244421c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Since I did not book through Navan, I am concerned my reimbursement will be rejected due to non-compliance.','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4497148c-ae19-4bd6-8559-ebf21244421c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '63a32e06-1e27-4778-b8d1-2a98a47c7e6d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am traveling on my PTO but will need to work remotely for a day or two. What do I need to consider?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '63a32e06-1e27-4778-b8d1-2a98a47c7e6d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43a05df5-38ed-4543-8f86-7b24ec0faf45'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to request an exception to the T&E policy. How can I submit a ticket or email the right person with my request?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43a05df5-38ed-4543-8f86-7b24ec0faf45'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b0be9897-1c94-4a63-b411-625a3094c950'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I booked a roundtrip flight via Navan on a specific airline. Can I upgrade to first class by calling the airline directly and paying for the upgrade with my personal credit card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b0be9897-1c94-4a63-b411-625a3094c950'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d6cc01c-4fc9-4610-b0dc-09ed3d6b519b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I request an extra night if it means I do not have to take a red-eye flight?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d6cc01c-4fc9-4610-b0dc-09ed3d6b519b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9540214e-754d-4fd9-babf-287c4bc76b31'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Am I able to fly business class on international flights?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9540214e-754d-4fd9-babf-287c4bc76b31'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '03e82b60-4169-4fbf-84cc-7937d0ca2164'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I travel to North Korea?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '03e82b60-4169-4fbf-84cc-7937d0ca2164'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cde54c94-6867-4092-8240-133fca2d3d4e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the travel policy around business class for a company offsite?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cde54c94-6867-4092-8240-133fca2d3d4e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9974a620-576b-426a-81ce-a0c040702528'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When booking a hotel through Navan, is payment charged at the time of booking or at check-in and check-out?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9974a620-576b-426a-81ce-a0c040702528'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '02e256d7-f144-4c2c-b509-e0ca74ab84b2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I use a taxi or rideshare service as part of an expense?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '02e256d7-f144-4c2c-b509-e0ca74ab84b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ce644a2d-ecd8-4947-9a7c-e37963a8ea82'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I just booked a trip and may need to change my flight in the future. How would I go about doing that?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ce644a2d-ecd8-4947-9a7c-e37963a8ea82'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '12fdc66f-698a-4d6c-a7ce-7523691c9498'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Why is it mandatory to book all business flights and hotels through Navan?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '12fdc66f-698a-4d6c-a7ce-7523691c9498'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd8c0f357-7000-4757-9620-d2f65bdff9ae'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the approval process for traveling to high-risk or restricted international regions?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd8c0f357-7000-4757-9620-d2f65bdff9ae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bdb30df5-1064-4863-9dd6-10cfeea769a3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I use Okta''s corporate discount codes for car rentals on personal vacations?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bdb30df5-1064-4863-9dd6-10cfeea769a3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9d0d856f-6900-4655-bc94-006c1da070cd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if I book a non-refundable flight on my personal card in Navan, cancel it, and get an airline credit instead of a refund?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9d0d856f-6900-4655-bc94-006c1da070cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '01493d00-2a67-4646-af4c-d5e808b0f152'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'If my connecting flight is 3 hours but my international leg is 14 hours, do both legs qualify for Premium Economy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '01493d00-2a67-4646-af4c-d5e808b0f152'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '454b0944-e335-4795-9e44-75c14b7976ef'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What should I do if my visa application is delayed and I might miss my flight?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '454b0944-e335-4795-9e44-75c14b7976ef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '86c91748-a106-4f66-902b-5c017ba60424'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Does Okta cover the cost of Global Entry or TSA PreCheck?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '86c91748-a106-4f66-902b-5c017ba60424'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a8cc6d6b-e000-4c03-849c-0be26fb4fe82'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What do I do if I get into an accident in a business rental car?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a8cc6d6b-e000-4c03-849c-0be26fb4fe82'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b16f75e9-b4b4-4d2a-a7cc-e87e0abfd5ad'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Do I need to purchase additional rental car insurance at the counter?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b16f75e9-b4b4-4d2a-a7cc-e87e0abfd5ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '21f96c76-870f-40b7-8fb8-294efb5b79b6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My hotel rate was above the city cap because of a major city-wide conference. Will this be approved?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '21f96c76-870f-40b7-8fb8-294efb5b79b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ffc81cc8-b52d-4843-a7f4-120ead1b086d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'If I extend my business trip over the weekend, will Okta pay for my return flight?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ffc81cc8-b52d-4843-a7f4-120ead1b086d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1f42d6e3-317b-4d68-ae6f-a768ef1fad92'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can contractors use Navan to book business travel?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1f42d6e3-317b-4d68-ae6f-a768ef1fad92'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1de95d7f-b71f-4f4b-869e-6b6f3de72845'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'If an employee extends a business trip over a weekend for personal leisure, which specific costs, such as extended accommodation, extra meals, or personal transit, are excluded from reimbursement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1de95d7f-b71f-4f4b-869e-6b6f3de72845'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8910b393-29ba-4392-937a-69c74fbc5de8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Who must approve an event venue for an Okta corporate event?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8910b393-29ba-4392-937a-69c74fbc5de8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '841dfd72-1679-4b05-b9c8-07e48f505bb7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can alcohol be reimbursed during team dinners?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '841dfd72-1679-4b05-b9c8-07e48f505bb7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '632aae5d-8955-45bc-8e7f-71448e0af4d5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can decorative wall art for a home office be expensed?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '632aae5d-8955-45bc-8e7f-71448e0af4d5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3171750-3f64-4941-880b-67768a3d905b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can an AI-generated receipt be submitted if the original receipt is unavailable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3171750-3f64-4941-880b-67768a3d905b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '97007ae9-3fec-430d-8093-0e7469760bf5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I reimburse baby shower gifts for coworkers?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '97007ae9-3fec-430d-8093-0e7469760bf5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '30a54f71-4adc-4d24-a224-8b758fdde7af'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense candles or desk decor for my home office?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '30a54f71-4adc-4d24-a224-8b758fdde7af'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f2fb7891-daf6-45c4-81c0-71e471adc48b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When using my corporate card to pay for subscription software, it requires a billing address. Should I use a specific Okta address or my personal address?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f2fb7891-daf6-45c4-81c0-71e471adc48b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '45f36ded-4297-47ff-9181-a1ec27c95de5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is reimbursement allowed for parking tickets received during a business trip?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '45f36ded-4297-47ff-9181-a1ec27c95de5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0fe78352-bec1-42d2-8d4d-de16f87cc2b8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can software be purchased using a personal credit card and then expensed later?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0fe78352-bec1-42d2-8d4d-de16f87cc2b8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '642217eb-603d-4ab2-a5ee-e11b88eb55fb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are free conference tickets won through a raffle automatically acceptable under policy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '642217eb-603d-4ab2-a5ee-e11b88eb55fb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2f5b44a2-b0cc-4f5d-a2b4-29f82db1b1b3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is a cash award for employee appreciation reimbursable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2f5b44a2-b0cc-4f5d-a2b4-29f82db1b1b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ada39e48-b247-45b8-89d6-6bca8b04a20c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'A non-US employee incurred a $10 business expense. Is a receipt still required?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ada39e48-b247-45b8-89d6-6bca8b04a20c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8b25ce67-c492-460d-be2e-9dfe322a23ca'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have a corporate Amex card and would like to close it. Could you provide the process for that?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8b25ce67-c492-460d-be2e-9dfe322a23ca'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8cd0ad98-ffde-49d2-a118-c6cbcb48aede'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are gift certificates allowed for internal employee recognition programs?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8cd0ad98-ffde-49d2-a118-c6cbcb48aede'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db82dbbf-5fee-4f30-88b9-2de26e45c3d1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense home improvement costs for my workspace?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db82dbbf-5fee-4f30-88b9-2de26e45c3d1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'be92864d-1f04-48bc-81f3-6363bfc0df79'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are flowers for a coworker reimbursable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'be92864d-1f04-48bc-81f3-6363bfc0df79'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4aaa2db3-9972-4535-874b-cecd19a26386'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can an employee seek reimbursement for a personal charitable donation?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4aaa2db3-9972-4535-874b-cecd19a26386'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2bfd3213-7e77-4617-81d2-bd7dbba757e4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are holiday gifts allowed as reimbursable expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2bfd3213-7e77-4617-81d2-bd7dbba757e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f814604a-af22-450b-8064-97101b255831'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are personal Amazon Prime memberships reimbursable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f814604a-af22-450b-8064-97101b255831'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0956347f-ac69-4e74-8621-f85245036266'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense light bulbs for my home office?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0956347f-ac69-4e74-8621-f85245036266'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fec2da39-7cfb-4b2a-b17a-9b5952ade48d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is a coffee machine reimbursable for a home office?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fec2da39-7cfb-4b2a-b17a-9b5952ade48d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd009f8ba-1e0b-4624-8426-bcb308ebda32'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My employment has ended and I am having trouble redeeming my Amex card points now that the card is cancelled. The points are not showing under the benefits tab. Who can help, or should I contact Amex directly?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd009f8ba-1e0b-4624-8426-bcb308ebda32'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3c6f348-83a3-458c-b2d2-41f3b822cccc'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is home painting or room renovation covered for office setup?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3c6f348-83a3-458c-b2d2-41f3b822cccc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cad891ae-22c5-4572-acd6-7cb9b25c323c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have requested a replacement corporate card multiple times, but it has not arrived. Can a new card be issued, and can it be sent to the office for pickup by someone else instead of my home address?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cad891ae-22c5-4572-acd6-7cb9b25c323c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '04947a17-a919-42fe-85a9-43df846be114'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I reimburse internet upgrades for personal streaming use?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '04947a17-a919-42fe-85a9-43df846be114'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '21f7b454-03b3-4db1-b445-3b12a9fd10bb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'A US employee paid $70 out-of-pocket for a business meal. Is an itemized receipt required?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '21f7b454-03b3-4db1-b445-3b12a9fd10bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6d35555c-fd03-428c-8b57-984c18823626'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense breakfast for my team during a quarterly planning meeting?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6d35555c-fd03-428c-8b57-984c18823626'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3b3c069a-910c-4e54-ad96-de96f79a7080'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are personal entertainment expenses reimbursable during business travel?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3b3c069a-910c-4e54-ad96-de96f79a7080'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2878bae6-268c-475c-b041-84ec6228fedd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have an unknown taxi charge on my corporate card that I did not make. I disputed it with the card provider and will adjust it in my expense report.','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2878bae6-268c-475c-b041-84ec6228fedd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77a63654-910c-4a18-91b9-f443af3db8de'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'One of my expense reports is showing as Paid in Workday, but the payment is not showing on the Amex app yet. What should I do?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77a63654-910c-4a18-91b9-f443af3db8de'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0a28a44b-2b90-4763-ba30-ae4b60edfddd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I reimburse a docking station under the new hire office setup policy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0a28a44b-2b90-4763-ba30-ae4b60edfddd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd954e8ed-0860-4092-ba84-66c8bae033a5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are refurbished office equipment purchases allowed for reimbursement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd954e8ed-0860-4092-ba84-66c8bae033a5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0018d9dd-8994-45cd-b1c6-254a7d2c2b9c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are decorative office items reimbursable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0018d9dd-8994-45cd-b1c6-254a7d2c2b9c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'deeb73ef-9ed9-4dab-aa7e-67b63772cd7a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can a manager approve a high-value expense after purchase?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'deeb73ef-9ed9-4dab-aa7e-67b63772cd7a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '26c47c57-cbc6-4d88-9131-6f78e648d5ad'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When should Procurement be involved in a purchase?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '26c47c57-cbc6-4d88-9131-6f78e648d5ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5006f4a4-400e-4799-b2e1-83b99f073d24'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is dual-monitor setup covered under WFH reimbursement guidelines?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5006f4a4-400e-4799-b2e1-83b99f073d24'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0df726fa-344e-4f30-a836-ba88d0cacb18'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can headphones be reimbursed under office equipment?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0df726fa-344e-4f30-a836-ba88d0cacb18'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2abfdc92-4a32-4787-8d4f-90b3943431a8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Should large business purchases be made using the corporate card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2abfdc92-4a32-4787-8d4f-90b3943431a8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '43a0e963-c712-4084-938d-3956e02918e2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can family member expenses be included in expense reports?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '43a0e963-c712-4084-938d-3956e02918e2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b4986a0-4e8e-4978-a038-82fb7e38aea9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are order confirmations acceptable proof of payment for reimbursement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b4986a0-4e8e-4978-a038-82fb7e38aea9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e5b1079b-e3e9-4f22-9512-1042e45415b2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense smart home devices used in my workspace?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e5b1079b-e3e9-4f22-9512-1042e45415b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a3291b71-9be3-49f7-b117-de5ce7cdebd4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'A US employee charged $250 to their corporate card but lost the receipt. What documentation is required?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a3291b71-9be3-49f7-b117-de5ce7cdebd4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '16206535-62c9-4c07-b945-ca7d7ee86684'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can an employee submit a reimbursement for a coworker''s birthday gift?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '16206535-62c9-4c07-b945-ca7d7ee86684'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a42e3830-ebf8-4458-8e6c-59a1ea684e50'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are meal receipts mandatory for all business meal submissions?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a42e3830-ebf8-4458-8e6c-59a1ea684e50'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8734ff7-f480-4177-927b-09c83ba7ee29'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a farewell gift for a teammate leaving the company?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8734ff7-f480-4177-927b-09c83ba7ee29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '754e654f-8492-4bbd-b409-bf691c5dd997'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if the bot is unsure about a reimbursement category?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '754e654f-8492-4bbd-b409-bf691c5dd997'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '44d8c390-3172-407b-9bbf-ad9e199e3524'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is there a cap on home office reimbursement for remote employees?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '44d8c390-3172-407b-9bbf-ad9e199e3524'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0c507ead-b5ec-483b-a48b-f60dcad068d4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can team celebration expenses be submitted without manager approval?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0c507ead-b5ec-483b-a48b-f60dcad068d4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a6ba6546-fb63-4d57-9745-109de36e09b2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Several personal charges were mistakenly billed to my corporate Amex due to a payment default setting. These were personal expenses that should not be billed to the company. What is the process for reimbursing Okta for these charges?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a6ba6546-fb63-4d57-9745-109de36e09b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '90fd84aa-831c-412e-a3b4-6c9281e4f3f0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can a holiday gift basket for a teammate be expensed?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '90fd84aa-831c-412e-a3b4-6c9281e4f3f0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd19e9745-3d24-4a2f-ad50-f890e5442f7d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense fines or parking tickets?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd19e9745-3d24-4a2f-ad50-f890e5442f7d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5abed7f2-9f74-44ea-b19f-f5a049059cf9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if a corporate card transaction is not submitted by the required monthly deadline?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5abed7f2-9f74-44ea-b19f-f5a049059cf9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1bbe6b16-6ec7-4e13-a2f1-8ade0b9f3dc5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can internal team lunches be reimbursed without attendee names?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1bbe6b16-6ec7-4e13-a2f1-8ade0b9f3dc5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '69acec94-2fe2-478e-9f82-f6a76f2e0c53'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When is it mandatory to use a corporate travel card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '69acec94-2fe2-478e-9f82-f6a76f2e0c53'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd2a60509-b262-4f80-ae17-600dee420f1a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is considered a large purchase under policy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd2a60509-b262-4f80-ae17-600dee420f1a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '659e8f79-ec60-4baa-966d-18069b0911d3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What supporting documents are required for office equipment reimbursement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '659e8f79-ec60-4baa-966d-18069b0911d3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7384e6c3-235e-4796-8945-43fef73cee66'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I submit reimbursement claims in local currency?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7384e6c3-235e-4796-8945-43fef73cee66'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c1919ff4-d853-4114-bfcf-9ab3199dbeaf'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense equipment purchased before my official start date?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c1919ff4-d853-4114-bfcf-9ab3199dbeaf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '38be32d4-5178-4b61-9029-a23ad11dc53f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are birthday gifts reimbursable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '38be32d4-5178-4b61-9029-a23ad11dc53f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b090f77a-145e-4ef4-842b-b3d7e9a3a174'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if a personal card is used instead of the corporate card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b090f77a-145e-4ef4-842b-b3d7e9a3a174'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '389cbb1c-8905-439e-924e-98c1f172740f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can a tablet purchased for personal productivity be reimbursed?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '389cbb1c-8905-439e-924e-98c1f172740f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93eefb94-1895-4067-b711-b0da94a6641b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are commuting costs reimbursable for normal office attendance?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93eefb94-1895-4067-b711-b0da94a6641b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e3eddec9-66d0-4815-b8cd-a2df1df9a6b4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can SPIFF rewards be submitted through the expense system?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e3eddec9-66d0-4815-b8cd-a2df1df9a6b4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e1034a87-d7e4-4a86-bbdd-4885eabf9d59'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Do large purchases require pre-approval?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e1034a87-d7e4-4a86-bbdd-4885eabf9d59'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f2d4ace3-37ec-41d3-a0b4-33acfba05792'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can gratuity be included within reimbursable meal expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f2d4ace3-37ec-41d3-a0b4-33acfba05792'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '698b3978-8a41-463f-9abb-a34465ffa9c2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I received a notice that a payment is due on my corporate card while I am traveling for work. I have a few remaining expenses pending approval. Can I get help so my card is not frozen?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '698b3978-8a41-463f-9abb-a34465ffa9c2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'df9f61bc-1614-4366-a4eb-7dcbcaa572be'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What details must be included for client entertainment expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'df9f61bc-1614-4366-a4eb-7dcbcaa572be'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0de90e22-944e-4afb-96ef-34418d27b119'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What should the bot recommend if a user asks about bypassing procurement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0de90e22-944e-4afb-96ef-34418d27b119'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e84f560c-f7c6-484e-869f-7ef656fcf1e9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is a coworking space membership reimbursable under the new hire home office program?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e84f560c-f7c6-484e-869f-7ef656fcf1e9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6617ee78-12ea-44f1-80b0-4d4ed16a5d31'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is mileage reimbursement available when using a rental car?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6617ee78-12ea-44f1-80b0-4d4ed16a5d31'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93a932bf-1ce5-461b-b4fd-16949c557efd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can mobile phone expenses be charged directly to the corporate travel card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93a932bf-1ce5-461b-b4fd-16949c557efd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '95225c62-a1f1-4048-8ce5-14f18470fae0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can employees use personal cards for large purchases?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '95225c62-a1f1-4048-8ce5-14f18470fae0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '65a99673-05f6-4538-a9b6-e7681a8b61d7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My corporate card stopped working after a change in my employment status was reversed. I am traveling today for a customer event and need to use my card. How can this be expedited?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '65a99673-05f6-4538-a9b6-e7681a8b61d7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd327f66b-c8a7-4f18-9883-2f372dfc02f3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is a space heater reimbursable under WFH equipment?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd327f66b-c8a7-4f18-9883-2f372dfc02f3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd03665fd-803e-4e31-8597-c9d7c6d0c7e9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What qualifies as a Life Event Gift?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd03665fd-803e-4e31-8597-c9d7c6d0c7e9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3a53ca8-943f-4f9e-8085-b04532c4ab1c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Many merchants in France do not accept Amex. What tips can I share with my team for using a corporate card there, and is currency exchange recommended and reimbursed through Workday?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3a53ca8-943f-4f9e-8085-b04532c4ab1c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3e3139d2-14e9-42eb-89dc-0f7a78b88af7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I split my office setup expenses across multiple expense reports?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3e3139d2-14e9-42eb-89dc-0f7a78b88af7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7adb1b49-f3d4-4b26-8f2b-1cc8dccc1365'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How are foreign currency expenses converted for reimbursement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7adb1b49-f3d4-4b26-8f2b-1cc8dccc1365'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ac992214-1abf-425a-b54e-5fa405a73bda'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense internet setup charges for my home office?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ac992214-1abf-425a-b54e-5fa405a73bda'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3408a5ad-68cb-49fd-9ac3-bbed6edc7cfa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What information must appear on a receipt for it to be considered valid?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3408a5ad-68cb-49fd-9ac3-bbed6edc7cfa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '29e633a7-19be-41b0-adc9-77c275008dcb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can toll charges incurred during a normal commute be reimbursed?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '29e633a7-19be-41b0-adc9-77c275008dcb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2682b607-aa3f-41e0-a21a-8e998897d1cc'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can gift cards be expensed for employee appreciation?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2682b607-aa3f-41e0-a21a-8e998897d1cc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '34937156-e9c5-4a33-9437-97e03afd9de1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can a bank statement be used instead of a receipt for an out-of-pocket expense?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '34937156-e9c5-4a33-9437-97e03afd9de1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c94a7dcc-7781-4fd6-8faa-b9b07f106fab'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can fuel receipts be reimbursed in addition to mileage reimbursement for a personal vehicle?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c94a7dcc-7781-4fd6-8faa-b9b07f106fab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f3caaf80-072d-44ef-9ab9-e40ceea8c112'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Where should customer-billable travel expenses be submitted?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f3caaf80-072d-44ef-9ab9-e40ceea8c112'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8b53120b-f8ad-407b-bc4d-05a963013ee7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a standing desk converter?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8b53120b-f8ad-407b-bc4d-05a963013ee7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2162c42e-13d1-4cf8-9ebb-1bde7368460c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can snacks purchased for personal consumption during remote work be expensed?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2162c42e-13d1-4cf8-9ebb-1bde7368460c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e8e6f194-778b-4ce5-9585-9a09873d8c6c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I delegate expense submission while I am on leave?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e8e6f194-778b-4ce5-9585-9a09873d8c6c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77118cd2-283a-4eb4-bf14-184792b36a00'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I pay for my monthly home internet using my corporate card since I work from home?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77118cd2-283a-4eb4-bf14-184792b36a00'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a2dda58e-8cc3-400e-9434-dc8d2ec73d6a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What should I do if I lost the itemized receipt for a customer dinner?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a2dda58e-8cc3-400e-9434-dc8d2ec73d6a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '738420af-f61c-4e7b-9944-957dfa98bd3f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense office peripherals like keyboards and webcams?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '738420af-f61c-4e7b-9944-957dfa98bd3f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '02b9cbfc-0e4d-4259-9b5b-d698303e97e4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense tickets to a sporting event for a customer?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '02b9cbfc-0e4d-4259-9b5b-d698303e97e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c2aec805-a4ff-4637-8208-d717559691d9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What does it mean when an expense status shows Waiting on Expense Partner?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c2aec805-a4ff-4637-8208-d717559691d9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6f20365e-7134-44e1-bbef-20f35e733706'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am trying to submit my home internet bill, but Workday says an expense for this month already exists. How can I resolve this?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6f20365e-7134-44e1-bbef-20f35e733706'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fef15e29-bb8e-4e06-84a2-bbe38cb24da0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I forgot to expense my home internet and phone bill from a previous month. Can I still expense it?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fef15e29-bb8e-4e06-84a2-bbe38cb24da0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6bdda0dc-92b2-42ff-82a6-83efb29840ea'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When attending a conference, I paid for my hotel nights myself. Which expense item do I use?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6bdda0dc-92b2-42ff-82a6-83efb29840ea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9249203a-d2c2-4c2e-841b-b33eba29345d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I submit a local office expense in Workday?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9249203a-d2c2-4c2e-841b-b33eba29345d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a24cba92-c5f5-4d23-94ef-b74234411eb4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'During offboarding, I have a negative balance on my corporate card from an overpayment. How do I recover the funds?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a24cba92-c5f5-4d23-94ef-b74234411eb4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c8ee08c2-cb4a-4254-9958-acee54a90db7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I save an expense report and complete it later?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c8ee08c2-cb4a-4254-9958-acee54a90db7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dadeccd8-b32e-41a6-b4c7-f56f37375b72'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense meals during internal training sessions?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dadeccd8-b32e-41a6-b4c7-f56f37375b72'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '79402271-de48-4e87-92b8-2e767ebc79a9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Does the Amex card get paid directly by Okta after I submit an expense report?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '79402271-de48-4e87-92b8-2e767ebc79a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '094b0eb0-0010-4f59-886f-7267e322b0b1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I found that some of my personal out-of-pocket reimbursements may have included charges that should have been paid directly by my corporate card, so the card balance was not cleared correctly. Is there a report that flags which corporate card expenses were mistakenly paid out as personal reimbursements, and how do I reconcile this?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '094b0eb0-0010-4f59-886f-7267e322b0b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ebd7ab32-35ff-4825-bee0-a4c14821bd9c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I accidentally created a draft expense report for the wrong month, and now I cannot submit my current month''s bill. How do I remove or fix the draft?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ebd7ab32-35ff-4825-bee0-a4c14821bd9c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '27c9a6f5-7a08-4298-a6b1-2f64d1b05df6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense catering for a team offsite?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '27c9a6f5-7a08-4298-a6b1-2f64d1b05df6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5de5f84a-01e4-4049-bebe-71a5cbcf255d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What qualifies as necessary office equipment under the WFH policy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5de5f84a-01e4-4049-bebe-71a5cbcf255d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f553c11b-59a2-4291-8239-4aba3fe36d6e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How many days do I have to submit new hire equipment expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f553c11b-59a2-4291-8239-4aba3fe36d6e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11141124-2b1b-4a41-9a18-837ea058d18c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I applied for a corporate Amex card and received an error saying I am not authorized to log in, with no confirmation that the application was received. Is this normal, or was my application not submitted?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11141124-2b1b-4a41-9a18-837ea058d18c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '49415c50-9def-46f3-accf-abc2774bd9f1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I need to book transportation for a large group across two office locations. Can this be charged to an executive''s corporate card, or does it need to go through procurement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '49415c50-9def-46f3-accf-abc2774bd9f1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ebaa7059-848c-4462-bacd-d965d6d440ba'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the reimbursement limit for new hire home office setup expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ebaa7059-848c-4462-bacd-d965d6d440ba'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e6da3b90-8dd3-4b3e-a849-bc9ae93ce4d8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I got locked out of my corporate card application after clicking a link to review the terms and conditions, which opened a PDF and ended my session. Can I get help completing the application?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e6da3b90-8dd3-4b3e-a849-bc9ae93ce4d8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '37e49119-456a-4c48-b27a-928dd4f669a4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My apartment rent includes internet charges without a separate breakdown. What documentation can I provide for reimbursement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '37e49119-456a-4c48-b27a-928dd4f669a4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3bd44f49-a30f-4bdc-bf23-87d697d7d2b6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Would there be an exception to obtain a corporate credit card if I will be traveling frequently for work and it would otherwise affect my personal finances?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3bd44f49-a30f-4bdc-bf23-87d697d7d2b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9858382b-6bd3-45c4-986a-f070fd15bad1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have submitted all of my expense reports for charges on my Amex, but it has not been paid yet by Okta. What do I need to do?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9858382b-6bd3-45c4-986a-f070fd15bad1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f11440c-fec9-4c1c-b9f5-9a09e0646eb2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is considered entertainment versus a business meal?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f11440c-fec9-4c1c-b9f5-9a09e0646eb2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ef6c01be-909b-4f1b-8513-0e9d28a01a25'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My card was canceled due to fraud while I am in the middle of a business trip. How am I supposed to pay for my hotel checkout tomorrow morning?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ef6c01be-909b-4f1b-8513-0e9d28a01a25'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1cc81c44-0d57-4093-9a71-e31e0da9321d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I send my team an appreciation gift?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1cc81c44-0d57-4093-9a71-e31e0da9321d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e7383f66-b02e-4343-8791-00f94c3316b0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I paid for mobile roaming while attending a conference. Which expense item do I use?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e7383f66-b02e-4343-8791-00f94c3316b0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5a14dc34-d893-4511-971a-45b0d8385f09'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am at an airport right now and I think my corporate card was stolen.','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5a14dc34-d893-4511-971a-45b0d8385f09'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '91986868-120c-4d0c-92eb-19801e0ba243'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a meal with a prospective customer?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '91986868-120c-4d0c-92eb-19801e0ba243'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cc7b0f61-e7e0-43e1-8322-012d2229a005'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a portable monitor under the New Hire WFH Equipment policy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cc7b0f61-e7e0-43e1-8322-012d2229a005'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6d4731aa-b280-464f-977e-3fbac411177e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are filing cabinets reimbursable for home office setup?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6d4731aa-b280-464f-977e-3fbac411177e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0a5a133-2307-4dcf-b811-867f0413353a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I submitted a corporate card request but have not received the activation link yet. Did something go wrong?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0a5a133-2307-4dcf-b811-867f0413353a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1731f8af-bc2d-49a3-9ef3-b0987db101d1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I categorize travel transportation with a rideshare app like Uber?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1731f8af-bc2d-49a3-9ef3-b0987db101d1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f25aea69-ed91-481c-956e-96902c8773d8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense parking charges when visiting the office?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f25aea69-ed91-481c-956e-96902c8773d8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd67d7ca5-8be2-4971-9637-0a63c0b0b7d0'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My baggage was delayed by the airline and I had to buy emergency clothes and a toothbrush. Can I put these emergency items on my corporate card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd67d7ca5-8be2-4971-9637-0a63c0b0b7d0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '416dddc7-2f86-4c76-b38f-bb43b2d0bb5a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I accidentally charged a small personal rideshare fare to my corporate card and was told to log into the card provider''s website to pay it back myself, but I cannot complete a password reset. How can this be paid off?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '416dddc7-2f86-4c76-b38f-bb43b2d0bb5a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '74ef866f-581a-4c4d-8dca-929629a6e0c8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense coffee purchased for a customer meeting?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '74ef866f-581a-4c4d-8dca-929629a6e0c8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'df0cc74b-40fb-4e8b-aed0-fbb3f7116ec1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How long do I have to submit out-of-pocket expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'df0cc74b-40fb-4e8b-aed0-fbb3f7116ec1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a60561d7-8def-4f85-a3cf-5b2e358491c2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is gratuity reimbursable for business meals?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a60561d7-8def-4f85-a3cf-5b2e358491c2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6531b701-f306-4ba2-a849-6261262ad29f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a meal if only Okta employees attended?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6531b701-f306-4ba2-a849-6261262ad29f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '10b495cf-a36e-4639-a493-67f81cdf3b11'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I get an itemized receipt for my hotel?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '10b495cf-a36e-4639-a493-67f81cdf3b11'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f314914c-e3e8-4506-b954-e86f83ee21f2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'By when should corporate card transactions be submitted each month?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f314914c-e3e8-4506-b954-e86f83ee21f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11de0a36-e4c1-47c9-bb52-786c7e70d51a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What are our mileage rates?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11de0a36-e4c1-47c9-bb52-786c7e70d51a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '642ee9c1-beee-4dbd-aff7-43afea3e9e50'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a team dinner with my direct reports?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '642ee9c1-beee-4dbd-aff7-43afea3e9e50'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9492d3f4-bc59-4772-b487-0d7b12a47cea'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My corporate card is currently frozen and I am hosting a QBR for my team tomorrow. Can I get my recent report approved and my card unfrozen?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9492d3f4-bc59-4772-b487-0d7b12a47cea'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '952f4279-0c13-435c-bfac-b47963c5c337'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I do not have cash or a personal credit card. How do I pay for this?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '952f4279-0c13-435c-bfac-b47963c5c337'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5b9f27c4-052b-4036-9c4a-74cf10a639cd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My last day at the company is coming up, but I have to make a final work trip before then and my corporate card has already been cancelled. Can it be turned back on until my exit so I can submit final expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5b9f27c4-052b-4036-9c4a-74cf10a639cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2de2d4b8-bcfa-4cee-a86f-59e8e2fb49e1'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Workday is showing a duplicate validation error for both my mobile and internet claims, but I cannot identify which line item is causing the issue.','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2de2d4b8-bcfa-4cee-a86f-59e8e2fb49e1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c11207a6-2845-439a-bd3a-6102c3c068ab'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I see my transactions on the Amex mobile app, but they are not showing up in my Workday expense report queue yet. Can I just manually type them in so I do not miss the deadline?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c11207a6-2845-439a-bd3a-6102c3c068ab'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93e3f886-8b7f-4358-a746-44f1f56ce6c8'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the difference between Travel Meals (External) and Travel Meals (Internal)?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93e3f886-8b7f-4358-a746-44f1f56ce6c8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '783f9624-4161-4c68-84ca-1c87648deeb2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the attendee requirement for a business meal expense?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '783f9624-4161-4c68-84ca-1c87648deeb2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '519c98fd-03a5-475b-88c3-f8df408c2b90'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I submit reimbursement requests after 90 days from my hire date?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '519c98fd-03a5-475b-88c3-f8df408c2b90'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '19cb85ba-060e-409c-9d1c-39fb298871c5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I missed submitting my internet and phone bills for the last three months. Can I submit them together in one report?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '19cb85ba-060e-409c-9d1c-39fb298871c5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9289b04d-2afd-429d-b83d-41d5f7b8bdde'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense local transportation to the office?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9289b04d-2afd-429d-b83d-41d5f7b8bdde'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4b39243a-dc88-4934-9e88-afc337511b0c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What happens if my office setup expenses exceed the approved limit?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4b39243a-dc88-4934-9e88-afc337511b0c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '45254f99-d8e5-4885-ae49-7faecc741916'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can you tell me the threshold for business meals when traveling?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '45254f99-d8e5-4885-ae49-7faecc741916'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd6f57d77-d540-4a5f-8a33-fd9f212a7b06'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I missed the monthly deadline to submit my expenses, and now I see a late fee on my card statement. Will the company pay this, or am I in trouble?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd6f57d77-d540-4a5f-8a33-fd9f212a7b06'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '25e2df15-9b25-4074-bcb3-d395b1f1a135'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'When I try to attach a screenshot of my personal payment confirmation in Workday, it keeps throwing an error. Where exactly do I upload the payment confirmation?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '25e2df15-9b25-4074-bcb3-d395b1f1a135'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '57f16492-eb1a-45a8-a116-e2ea9c4de2f5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I submit expenses via Slack?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '57f16492-eb1a-45a8-a116-e2ea9c4de2f5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0bbc4c89-42e1-4eba-84fa-1a1244a38963'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How much can you spend on a gift for an Okta employee?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0bbc4c89-42e1-4eba-84fa-1a1244a38963'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99e2d99b-5039-4dd8-aac5-dbbfb4377b8c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What information is required when submitting a business meal expense?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99e2d99b-5039-4dd8-aac5-dbbfb4377b8c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '41309dd9-eb8b-47d9-8c6a-857c00b7b738'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'My phone bill cycle shifted because of a shorter month, and now Workday is flagging this month''s bill as a duplicate. What should I do?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '41309dd9-eb8b-47d9-8c6a-857c00b7b738'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6cb6d8f7-fea2-42ed-a262-885a90b1cefd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I accidentally used my corporate card for a personal expense today. What is the best way to handle the reimbursement or correct the charge?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6cb6d8f7-fea2-42ed-a262-885a90b1cefd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc6ddf35-0a07-4610-a796-7f5a2c30a430'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is it okay to expense travel for personal reasons?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc6ddf35-0a07-4610-a796-7f5a2c30a430'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '947c3b8f-1805-4a0b-9f62-a40910ebed5c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the delivery time for a corporate Amex card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '947c3b8f-1805-4a0b-9f62-a40910ebed5c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6fbd40f3-ca79-4c2a-9fe6-634d60dd08df'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I use this benefit to expense my cell phone and internet?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6fbd40f3-ca79-4c2a-9fe6-634d60dd08df'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bcb36da9-c9cd-4fd9-8122-d4af4b0591fb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am planning a virtual team event and want to authorize my team to purchase food or drink up to $100 using their corporate cards. Is this within policy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bcb36da9-c9cd-4fd9-8122-d4af4b0591fb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4979fdbe-a48a-4cb4-9ff6-015819b48447'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the limit for travel meals?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4979fdbe-a48a-4cb4-9ff6-015819b48447'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '24f4a116-d892-43ed-b831-ec1942aa3292'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'For travel, entertainment cost is mentioned as covered by the company. What kind of entertainment qualifies?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '24f4a116-d892-43ed-b831-ec1942aa3292'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '78a2ecfa-416b-44e6-893c-53600e201609'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I am missing a receipt for an expense on the corporate card over $500. How do I submit this expense?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '78a2ecfa-416b-44e6-893c-53600e201609'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cb9747d3-f3ca-4eb0-a131-80ad77351af3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense printer toner as an office supplies expense, for example for producing customer presentations?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cb9747d3-f3ca-4eb0-a131-80ad77351af3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '407adf28-a14e-49bf-ac71-a03a6eeb2d7c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I use the new hire WFH setup allowance?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '407adf28-a14e-49bf-ac71-a03a6eeb2d7c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '871ed759-fd72-40ab-94fd-5468c6760488'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can I expense a work-from-home monitor if I am not a new hire?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '871ed759-fd72-40ab-94fd-5468c6760488'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0843144b-5430-414f-8349-18aafb64af0e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is our receipt policy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0843144b-5430-414f-8349-18aafb64af0e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '29e9e7ea-e3c5-44a1-9c97-df9900d4365a'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is an Apple Watch reimbursable?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '29e9e7ea-e3c5-44a1-9c97-df9900d4365a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '59c2c352-eaaa-41f0-8394-9cfb782d0959'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the best way to expense checked baggage fees?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '59c2c352-eaaa-41f0-8394-9cfb782d0959'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a42ba0c2-58b7-426d-862d-76930bc71b57'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have never submitted an expense report before. How do I do it?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a42ba0c2-58b7-426d-862d-76930bc71b57'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fd8def19-7ed6-42e4-bc70-1b6aabea3831'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the dinner amount limit I can expense without a receipt in Canada?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fd8def19-7ed6-42e4-bc70-1b6aabea3831'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7da94de3-07f2-480f-9b66-b175dea90726'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I get reimbursed for Amex late fees?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7da94de3-07f2-480f-9b66-b175dea90726'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a840ddca-412f-4aba-9c44-ec125f54129e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'I have my whole family on my mobile phone plan. How much can I expense and how do I split it up?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a840ddca-412f-4aba-9c44-ec125f54129e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '80d070f5-a9b3-4852-a9d8-063d191dc4c5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Above what amount do I need to submit a receipt for an expense?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '80d070f5-a9b3-4852-a9d8-063d191dc4c5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd49cd541-a35b-464c-b2d6-c8462194f7b2'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What do I do if I accidentally paid a personal expense via my corporate card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd49cd541-a35b-464c-b2d6-c8462194f7b2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6b2553d2-fd33-4a8f-b227-1d49cb7d4ca7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are we allowed to expense a small farewell gift for a team member leaving Okta as a thank-you?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6b2553d2-fd33-4a8f-b227-1d49cb7d4ca7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d91d942-9934-486a-b95a-48c3c3d878a5'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How much can the spend be per guest for a customer dinner meeting?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d91d942-9934-486a-b95a-48c3c3d878a5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c7d5fe0f-7779-4bb8-9909-755d503d4723'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How are cell and internet expense reimbursements calculated if I start mid-month?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c7d5fe0f-7779-4bb8-9909-755d503d4723'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e2ecbfad-946b-440b-9c62-17c02c8757e6'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Who is responsible for mistakes if someone else submits my expense report?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e2ecbfad-946b-440b-9c62-17c02c8757e6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5c4c69f5-9c45-4501-a4d4-0bcb51dc669e'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Does applying for the corporate card involve a hard or soft credit pull?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5c4c69f5-9c45-4501-a4d4-0bcb51dc669e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c7b520ae-102d-4890-be94-2ca5fff0c63d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What qualifies as entertainment under the T&E policy?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c7b520ae-102d-4890-be94-2ca5fff0c63d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b2b9c890-e625-4320-9da8-a6fd73fcf6aa'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Am I allowed to use a personal credit card or an AP P-Card to buy software?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b2b9c890-e625-4320-9da8-a6fd73fcf6aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '03ce2a3e-f5e0-4748-bd76-dd53a68973b9'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the deadline window for purchasing home office equipment to be eligible for reimbursement?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '03ce2a3e-f5e0-4748-bd76-dd53a68973b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5608b18f-9556-4952-a1e3-9ff523dc9e23'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Can the AP P-Card be used to pay for business travel-related purchases?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5608b18f-9556-4952-a1e3-9ff523dc9e23'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'edd372d8-51e5-4857-bc3b-d588c6fbdc37'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Are there exceptions that allow giving meal delivery cards for virtual business meetings?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'edd372d8-51e5-4857-bc3b-d588c6fbdc37'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a4c2447d-5838-47e3-890a-11cd2947fc64'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Is it a violation to mischaracterize an improper transaction in expense reports?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a4c2447d-5838-47e3-890a-11cd2947fc64'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '985f22b0-0598-4a20-ad67-3f1935dced69'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Why are employees encouraged to submit expenses progressively instead of waiting until month-end?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '985f22b0-0598-4a20-ad67-3f1935dced69'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '274190cc-5599-4c72-a79d-8d2af24d5236'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How many days does it take for corporate card transactions to clear and sync to Workday?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '274190cc-5599-4c72-a79d-8d2af24d5236'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '47db3b05-1cd4-46a4-9767-0b9fb178a142'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'How do I submit an initial Lighthouse request for a corporate Amex card?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '47db3b05-1cd4-46a4-9767-0b9fb178a142'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1ba5e316-594d-4e7e-ba51-7f1b1cb18598'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Which countries are eligible for the Amex Corporate Travel Card program?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1ba5e316-594d-4e7e-ba51-7f1b1cb18598'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e71e2e84-1f08-4a6e-90a2-48d9892fedf3'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What is the correct contact email for card-specific questions?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e71e2e84-1f08-4a6e-90a2-48d9892fedf3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dd4a85b5-94cf-45d4-9a86-d7bc5d37a0d7'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'What specific details must be included in documentation for third-party payments?','utterance'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dd4a85b5-94cf-45d4-9a86-d7bc5d37a0d7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '83a38ca1-03e8-461f-ab85-610e56bedf1d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Booking through Navan','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '83a38ca1-03e8-461f-ab85-610e56bedf1d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cec20829-fd8b-46a6-8091-159f6e477e40'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Travel exceptions and approvals','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cec20829-fd8b-46a6-8091-159f6e477e40'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6a00e3fe-666b-4fcf-9f12-be9a2084db0c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Hotel booking and rate caps','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6a00e3fe-666b-4fcf-9f12-be9a2084db0c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '735776d8-349e-43b0-86ac-aace64972e6f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Travel companions and personal travel','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '735776d8-349e-43b0-86ac-aace64972e6f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8c714c2d-4b7b-4f92-9847-672d4264003f'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'International and restricted destination travel','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8c714c2d-4b7b-4f92-9847-672d4264003f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6e5d09ae-3f66-4e72-ae94-d9ef50f8959d'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Corporate travel card usage','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6e5d09ae-3f66-4e72-ae94-d9ef50f8959d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '685a0eea-dc1f-4fd8-a38f-196c6b739adb'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Travel safety and emergencies','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '685a0eea-dc1f-4fd8-a38f-196c6b739adb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '692f14c6-ea98-4235-b246-c61ad1e07162'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Trip extensions and personal travel add-ons','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '692f14c6-ea98-4235-b246-c61ad1e07162'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5ea364c0-f505-4ee1-9f8e-d5db9ad0086b'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Rental car policy','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5ea364c0-f505-4ee1-9f8e-d5db9ad0086b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fad73b1b-3f85-4df7-8ed5-6685e178f25c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Airport and baggage expenses','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fad73b1b-3f85-4df7-8ed5-6685e178f25c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1fe15fac-5b12-4f6a-9488-6025bda5e95c'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Travel insurance and loyalty programs','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1fe15fac-5b12-4f6a-9488-6025bda5e95c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '844deed6-f8fd-4be8-a805-35551dd924cd'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Contractor travel policy','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '844deed6-f8fd-4be8-a805-35551dd924cd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cce71738-6518-48fc-8f01-5ce499b069c4'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Travel team support','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cce71738-6518-48fc-8f01-5ce499b069c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2fb1b4cc-6c1d-4ed0-b646-0b9148de8769'::uuid,'edafeffa-d4b1-4ba9-a0ef-490011b05688'::uuid,'Visa and travel documentation delays','topic'::public."utterance_type_enum",'2026-07-22 18:42:23.389392+05:30','system','system','2026-07-22 18:42:23.389392+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2fb1b4cc-6c1d-4ed0-b646-0b9148de8769'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '58eab2fc-4c6e-4c9e-842d-6332a8c7d668'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I reinstall Okta Verify on my mobile device and laptop?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '58eab2fc-4c6e-4c9e-842d-6332a8c7d668'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f1e2fadf-284c-4058-9616-88ac2b55cdb8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'One of our partners is having an issue creating an Auth0 account. Two people at their company hit the same known issue per Auth0 community support. How do I submit a ticket to report this account-creation issue?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f1e2fadf-284c-4058-9616-88ac2b55cdb8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a3bacfc0-fc90-4d19-93e0-33b545709716'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is basecamp Auth0?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a3bacfc0-fc90-4d19-93e0-33b545709716'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0de62dca-2f31-48be-9b1c-bf71c91b143d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Are you using Auth0 for AI agents?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0de62dca-2f31-48be-9b1c-bf71c91b143d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8f571538-34b3-43c5-924a-ed1d4fe3a1d2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I would like to use my Auth0.com email to send email as well as my Okta.com email. Can you provide me access to select that?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8f571538-34b3-43c5-924a-ed1d4fe3a1d2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6b95b12e-0261-4478-9baf-3f0af9e29a1f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'A client keeps sending an email that is not being delivered to a specific Okta user via Docusign. Why might this be happening and how can it be resolved?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6b95b12e-0261-4478-9baf-3f0af9e29a1f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '16c7526a-bae7-4b1b-b5d3-c59c077f6bf5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I would like to make sure I am added to an email alias or distribution list.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '16c7526a-bae7-4b1b-b5d3-c59c077f6bf5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b2bd2892-aba7-4036-88c2-191900b95692'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I change my email address?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b2bd2892-aba7-4036-88c2-191900b95692'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '744c9542-c357-46b7-861c-785d9fced80e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am completing the Oktavate Your Journey eLearning program, and after completing all the steps I am unable to get the completion email.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '744c9542-c357-46b7-861c-785d9fced80e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '10dd8500-beb7-4c27-a3a1-e2ce81de4b4d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I sent myself a test email from my personal Gmail to my work email, but it was not received. What could be wrong?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '10dd8500-beb7-4c27-a3a1-e2ce81de4b4d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd49459b4-1aa0-4bc5-8687-70a01bd7bcd1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I have a problem with Touch ID on my Mac.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd49459b4-1aa0-4bc5-8687-70a01bd7bcd1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8b0ac83c-80b9-4666-9143-48b8456abd2d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'This is a calendar invite for a leadership meeting months away, and if new leaders are hired, I want them to automatically get the invite on their calendar given they are part of the distribution list. Is there a better way to do this?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8b0ac83c-80b9-4666-9143-48b8456abd2d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '554ef448-98de-4d3a-bd09-7b7469f91628'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need the specific documentation for adding Google Calendar to the iOS Calendar app with the corporate profile.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '554ef448-98de-4d3a-bd09-7b7469f91628'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b8b599b6-9a40-43a1-863e-ff70b6e610f4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'We are seeing a recurring sync issue between a shared Zoom account and Google Calendar. Manual date and timezone changes and manually added Zoom links keep reverting or getting deleted after the calendar sync re-enables itself, even after removing the integration. What is causing this and how can it be fixed?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b8b599b6-9a40-43a1-863e-ff70b6e610f4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f689c849-622f-4c80-ba0b-a8accd0aa830'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I make my events private and not visible on my Google Calendar?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f689c849-622f-4c80-ba0b-a8accd0aa830'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3f9dedc6-e422-4a62-87ad-49563721a078'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get access to GitHub?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3f9dedc6-e422-4a62-87ad-49563721a078'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '789b06d9-e64d-45dc-9131-4a2105532a4a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am trying to create a GitHub repo as part of an SRE team. What are the steps I need to follow?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '789b06d9-e64d-45dc-9131-4a2105532a4a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0e2d2c07-29bc-4cc4-a789-073fe7f4772b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am trying to share a large file (over 25MB) with a customer. Google Drive will not let me share a link externally and Google Workspace will not let me attach it to an email.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0e2d2c07-29bc-4cc4-a789-073fe7f4772b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '15da7826-4b2e-4bc8-99ce-e28a39f1444b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My home internet provider says my VPN is slowing down my connection and that IT needs to update a setting. Can IT help adjust the VPN connection setting?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '15da7826-4b2e-4bc8-99ce-e28a39f1444b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2005fbd6-43be-432f-b22e-53fdd0be06a3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am on a third-party WiFi network and cannot get my VPN to connect. It is stuck on connecting.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2005fbd6-43be-432f-b22e-53fdd0be06a3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5037302f-bfd0-44d0-806e-99413daa1ffa'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am getting a 505 error trying to access the VPN portal. Can you help?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5037302f-bfd0-44d0-806e-99413daa1ffa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a9cafc94-d100-4dbd-ab55-84f4b6e440e8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can a hackathon website I built be unblocked by the VPN or web filter?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a9cafc94-d100-4dbd-ab55-84f4b6e440e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eba3c653-e497-4786-9707-09bbd04bb803'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I disable VPN on my Mac?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eba3c653-e497-4786-9707-09bbd04bb803'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'adfe2fef-9d70-4636-b8d3-68c305ce71ad'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request office access for my badge?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'adfe2fef-9d70-4636-b8d3-68c305ce71ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ce928045-be57-466f-982f-75e21422c3ee'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am at the office and need to print a document. How can I do that?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ce928045-be57-466f-982f-75e21422c3ee'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '199ebfb5-92ff-4f92-88ac-a83ddb77eea7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where is the TDI help desk in the San Francisco office?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '199ebfb5-92ff-4f92-88ac-a83ddb77eea7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab1923c4-81d3-4bc2-9329-09045beb6131'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do you contact the Workday support team?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab1923c4-81d3-4bc2-9329-09045beb6131'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cfc6abe0-5801-479c-b20c-a06c73ab97d2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I connect my phone to office WiFi?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cfc6abe0-5801-479c-b20c-a06c73ab97d2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '245a40d0-124c-4f7a-a049-d441f918573a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get access to Docusign?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '245a40d0-124c-4f7a-a049-d441f918573a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9250200e-27ac-434d-afcd-7213e8a6e005'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am not able to authenticate with my badge on the office printer. When I put my card on the reader, it shows Your card is unknown.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9250200e-27ac-434d-afcd-7213e8a6e005'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1a3107ba-f3b6-41ff-a7c7-7501eeedc890'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get a license for Office 365?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1a3107ba-f3b6-41ff-a7c7-7501eeedc890'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '26b6da1c-c66c-4662-be4b-549eac5cf1ef'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need to be able to use the Anaplan Excel add-in for my role, and this has been in the back burner for a long time.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '26b6da1c-c66c-4662-be4b-549eac5cf1ef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '62dc3f95-7325-485e-8248-12f364f843eb'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need access to a specific application for time-sensitive layouts and markups related to an ongoing office relocation and construction project.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '62dc3f95-7325-485e-8248-12f364f843eb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cee9d603-542a-4ae4-9364-df7d397853a2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I would like Brighthire access to use in interviews.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cee9d603-542a-4ae4-9364-df7d397853a2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b2c1073f-14b4-48c2-a3ac-a93a3a52ce81'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I recently moved into a new role and need my Clari dashboard access updated to reflect my new broader sales org scope, not just my previous smaller region.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b2c1073f-14b4-48c2-a3ac-a93a3a52ce81'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5bfad1a0-be8b-4a6c-98f9-cc616346cfcd'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What do each of these access roles do: Eng - Mgr - Oncall, Cavok RO, Eng - Perf, Eng - Prodsquared?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5bfad1a0-be8b-4a6c-98f9-cc616346cfcd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ac87587-bfb0-41b8-9683-2cc1ec30b0f4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Do we have a Workday assistant?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ac87587-bfb0-41b8-9683-2cc1ec30b0f4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6fc72aaa-5f67-437a-8fe6-410e2113b72a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My manager asked me to get access to MS Teams to communicate with an external partner, but I do not see the right license option in my Okta Dashboard, only a limited guest option. How do I get the full MS Teams license?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6fc72aaa-5f67-437a-8fe6-410e2113b72a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2ccfa74d-97a0-4797-865f-a1d7d69b75a0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I have requested several times the full member license so I can edit Smartsheet. Can you please help?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2ccfa74d-97a0-4797-865f-a1d7d69b75a0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99534bcb-a8ec-4707-8064-b4cf9d1eb147'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Google Photos has started automatically uploading screenshots and photos to its library. How do I turn this off?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99534bcb-a8ec-4707-8064-b4cf9d1eb147'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0517c7f4-db37-4cd3-a8cf-144288d10c77'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I exclude a local folder from being synchronized with Google Drive?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0517c7f4-db37-4cd3-a8cf-144288d10c77'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b4ec682e-134d-4f8c-a633-d9b58fdd1bf5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request access to Asana?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b4ec682e-134d-4f8c-a633-d9b58fdd1bf5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '476dcae7-1478-4a89-a3bc-bf3b5b848ccb'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Please grant access for Confluence and Jira for new hire onboarding.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '476dcae7-1478-4a89-a3bc-bf3b5b848ccb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5e27807c-3ae9-49dd-b0e5-90207b633fff'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get access and admin rights to a Google Group for a team I now manage, after the previous manager left?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5e27807c-3ae9-49dd-b0e5-90207b633fff'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd99bfc6f-5e97-438e-921c-316fb7d1992a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Could you help me get access to Snyk, Semgrep, and Yotascale?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd99bfc6f-5e97-438e-921c-316fb7d1992a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ff38f7b-685f-4344-aac6-66626af5ad42'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My Salesforce role and region still show my old team, causing approvals to route incorrectly. How do I get my SFDC role updated to reflect my new team?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ff38f7b-685f-4344-aac6-66626af5ad42'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6a8c9445-3dbd-4e92-ae53-4a5f494bedef'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need access to NetSuite with specific AP-related roles to support UAT testing of payment processing and invoice and EFT workflows. What is needed to get this access approved?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6a8c9445-3dbd-4e92-ae53-4a5f494bedef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '51b8138a-a109-4d5a-8168-9170c9d74a04'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am trying to record customer meetings in Gong, but I get an error that the Zoom admin is blocking Gong recordings. Can someone help resolve this?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '51b8138a-a109-4d5a-8168-9170c9d74a04'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc642b25-9103-4129-8d5c-5b31f1a3180f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who is the business owner of the application Gong?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc642b25-9103-4129-8d5c-5b31f1a3180f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd32f0155-d7a0-4fe6-aa6d-fc99e775b952'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where in Lighthouse do I request admin access?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd32f0155-d7a0-4fe6-aa6d-fc99e775b952'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c43e95ca-da49-4be0-8f21-b08cca52e47b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What outstanding Lighthouse tickets do I have?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c43e95ca-da49-4be0-8f21-b08cca52e47b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bee907e6-4aa0-48d3-8cd2-80b1099e43e8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is the link to get into Lighthouse?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bee907e6-4aa0-48d3-8cd2-80b1099e43e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6feca1ea-ebe3-4d45-9293-d1f05e512348'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I create a Lighthouse ticket? I need help with my Claude Code setup, it has been crashing after I added a plugin and I cannot seem to remove it.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6feca1ea-ebe3-4d45-9293-d1f05e512348'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '56d0f15a-9d46-46c2-a06b-6bfc345c7d87'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I get a status update on a specific IT ticket?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '56d0f15a-9d46-46c2-a06b-6bfc345c7d87'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a7b95c47-43af-470d-895c-166be20824c6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you help me with ServiceNow tickets assigned to me?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a7b95c47-43af-470d-895c-166be20824c6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1767e15-085f-4077-bc51-bf191a308bde'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am a new joinee and I need access to modify the reporter field on a Jira ticket. Please give me the required permissions and access.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1767e15-085f-4077-bc51-bf191a308bde'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f02a7fce-a878-4bda-b40d-1775cf2df54e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'We have rescinded the Workday profile for a departed employee, intern, or contractor. Can you deactivate their account access on your end?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f02a7fce-a878-4bda-b40d-1775cf2df54e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '816a946f-09ce-46a4-a3fb-96f30a0f01b8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Please suspend access immediately for a departing employee.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '816a946f-09ce-46a4-a3fb-96f30a0f01b8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2a6b96c5-eb65-484a-946c-46b43968f5cb'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I mistakenly approved a permission bundle for a user who should not have it. Can you help remove that access bundle from them?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2a6b96c5-eb65-484a-946c-46b43968f5cb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c703a8d8-d29b-48ad-8d46-d7b4f99e873d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'After changing my last name, I am getting an error that I am not a recognized user and to contact my admin. Some applications are now inaccessible. How do I fix this?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c703a8d8-d29b-48ad-8d46-d7b4f99e873d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f8c6fff2-1797-4c56-8e76-57a00bb645e8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I requested access to Confluence before but still cannot access it as of today. Can you find a solution or advice?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f8c6fff2-1797-4c56-8e76-57a00bb645e8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ff01e000-679d-470e-83d1-f32c05258e67'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am unable to complete sign-in for the Anaplan add-on to Google Sheets. What should I do?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ff01e000-679d-470e-83d1-f32c05258e67'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3f12c0f1-7174-4deb-988b-60fe50192b3a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am trying to access Open Web UI and getting a 500 error message. Can you help?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3f12c0f1-7174-4deb-988b-60fe50192b3a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1534553d-5555-4e95-80ff-0c8383ddd6a6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am getting an Unable to locate user record with SSO ID error trying to access a procurement tool. My related access ticket was already closed as completed, but I still cannot sign in.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1534553d-5555-4e95-80ff-0c8383ddd6a6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c59799d4-779c-4690-8017-08ff31055f6b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I cannot use Slack at all today, on desktop or in Chrome. I get a server error screen. Please do not reach me via Slack since I will not get the message; reach me by email instead.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c59799d4-779c-4690-8017-08ff31055f6b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5602dbb6-a559-4966-9dbf-ac47636bfaa7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Slack is telling me I need to download JAMF and reinstall GlobalProtect, but the link it gives me will not open. What is the correct GlobalProtect portal address for my phone?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5602dbb6-a559-4966-9dbf-ac47636bfaa7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6089aafc-6cac-4a89-ba81-e3e2da88ec68'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Do I have Google Drive in Slack?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6089aafc-6cac-4a89-ba81-e3e2da88ec68'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a7b0fa39-66b6-42fc-bbff-92865a164770'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My Android work profile shows as compliant in Company Portal and Okta Verify, but Slack still says Additional setup required and blocks sign-in. What is going on?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a7b0fa39-66b6-42fc-bbff-92865a164770'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '80da7b34-59c2-4aa3-9ff2-5486c129812a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What are the approved AI tools for generating a video?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '80da7b34-59c2-4aa3-9ff2-5486c129812a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c321acf7-0fbf-4152-9ffb-d9e9136a7b1c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What kind of needs can you help me with?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c321acf7-0fbf-4152-9ffb-d9e9136a7b1c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af2c2b7f-777b-48f5-bae7-b2db3f416c71'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What data visualization tools do we have?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af2c2b7f-777b-48f5-bae7-b2db3f416c71'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7531aff9-a1f8-4d24-a343-5e61fd744d29'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get access to a specific external GitHub repository?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7531aff9-a1f8-4d24-a343-5e61fd744d29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9bde2041-4547-4c94-9bd5-0ab242897fc8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Do we have any tools that enable accurate voice dictation?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9bde2041-4547-4c94-9bd5-0ab242897fc8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e5676a64-fae2-4537-925e-2edc8cb8c26b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I find my employee ID?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e5676a64-fae2-4537-925e-2edc8cb8c26b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd9bacdd9-0b9e-4dac-93c5-770c174fe92d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What is the emergency phone number for IT support?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd9bacdd9-0b9e-4dac-93c5-770c174fe92d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2259690a-e710-40b0-9967-7f9efff60a54'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Where do I find my recovery key?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2259690a-e710-40b0-9967-7f9efff60a54'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c895bb66-2d67-42c2-ba92-9ce9df96d51b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request a company-managed device such as an iPhone?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c895bb66-2d67-42c2-ba92-9ce9df96d51b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e41b5b19-33ad-4379-8309-cf81058dde70'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I got a new phone. Tell me everything I need to know about installing email, calendar, and Slack on my new phone.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e41b5b19-33ad-4379-8309-cf81058dde70'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5fc2caf6-ef3b-4236-a092-0082d12a7ffd'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I configure a device access code on a new Android mobile device?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5fc2caf6-ef3b-4236-a092-0082d12a7ffd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0135a96b-28a2-4181-8627-1ad36862d8aa'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am unable to access Open WebUI.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0135a96b-28a2-4181-8627-1ad36862d8aa'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9d8c312a-6fd7-4dfa-99a2-4187b3e28f75'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I cannot use any browser other than Chrome. Why are other browsers locked down?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9d8c312a-6fd7-4dfa-99a2-4187b3e28f75'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7aa4d664-370c-46ae-b4dd-4f3108b2df04'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'After about 10 minutes, I lose access to Google Workspace, especially Slides and Docs, and have to restart Chrome or reboot to fix it temporarily. This started recently. What is causing it?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7aa4d664-370c-46ae-b4dd-4f3108b2df04'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '35e60a74-c690-4a59-843f-2c7a7d3c85b6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am unable to open the Ask Gemini sidebar in Chrome. It fails to load.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '35e60a74-c690-4a59-843f-2c7a7d3c85b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8cb72189-8f11-46bc-aa3a-c1ee3bd899ed'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'A contingent worker wants to enable automatic cloud recording in Zoom, but the option is disabled by admin in their settings. How can this be enabled?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8cb72189-8f11-46bc-aa3a-c1ee3bd899ed'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '30f95575-cf7e-4829-8902-bf13361bcccc'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I have an external meeting link from a vendor that I cannot access with my workforce Zoom account. I keep hitting a pop-up loop no matter how many times I restart or re-login. Can my Zoom access be adjusted so I can join this external call?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '30f95575-cf7e-4829-8902-bf13361bcccc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '584f5862-b1b5-409e-9976-9dd623e777b1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I release room reservations in Zoom?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '584f5862-b1b5-409e-9976-9dd623e777b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1fea41ac-25ea-44a4-91e8-841cbe3c0f59'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I reach out to our security team?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1fea41ac-25ea-44a4-91e8-841cbe3c0f59'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '07508ca4-2a60-484b-b50e-45752a2bf15b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My Infoblox says I am unprotected.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '07508ca4-2a60-484b-b50e-45752a2bf15b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '03befd76-6d55-46b8-8f3c-3bad91fc1d41'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Who owns the Breached Password Protection feature?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '03befd76-6d55-46b8-8f3c-3bad91fc1d41'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5dce5445-9489-4f7d-ae40-8483a2f624a9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I cannot log onto my computer because I forgot my password.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5dce5445-9489-4f7d-ae40-8483a2f624a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '11c89ef5-98cb-4fa8-9af3-4ec1a3ea4591'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'When I enter my password, I get your account is locked.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '11c89ef5-98cb-4fa8-9af3-4ec1a3ea4591'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1f5301b8-af8d-43ea-a501-b0ac88ce6ba1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'After setting up a new laptop and using it again after a delay, my saved password stopped working. I used my YubiKey to get in and had to reset my password, but now I am stuck in a loop asking to reset a numeric PIN instead of my full passcode. Is this the YubiKey PIN, and where do I reset my actual login passcode?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1f5301b8-af8d-43ea-a501-b0ac88ce6ba1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf0e0aa6-dc45-459f-88a5-a0815f20276c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I received a new laptop and am trying to set it up, but I am unable to log in and need assistance.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf0e0aa6-dc45-459f-88a5-a0815f20276c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0c406284-7ee9-4fa3-b424-7cdbc3c44da8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am locked out after entering the correct password, and I am not sure if my account was deactivated or something else happened. I also did not attempt a recent login myself and I am concerned it may have been a malicious login attempt.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0c406284-7ee9-4fa3-b424-7cdbc3c44da8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1926d86-d4df-4c92-88c8-9bcff7a7bbe8'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Looking to get a privacy screen for my laptop.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1926d86-d4df-4c92-88c8-9bcff7a7bbe8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b4915cf6-5df4-474a-afe8-257e8b26d364'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My computer makes a loud rattling noise at random times. It typically stops after a few minutes but is pretty distracting.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b4915cf6-5df4-474a-afe8-257e8b26d364'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7cae2773-8b50-4e33-bb14-f3fda4b0275b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My laptop screen was damaged and is cracked or not functioning, though I can still work using an external monitor. Can I get a replacement, and what are the next steps?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7cae2773-8b50-4e33-bb14-f3fda4b0275b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '895606e0-9fb1-43be-b287-3b0baab8c049'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'My computer will not turn on. I think it might be time for a new one.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '895606e0-9fb1-43be-b287-3b0baab8c049'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a4b1012f-41f2-45fc-8632-24f5ad2c3d69'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I cannot add a screenshot. My screen is pixelating on the left-hand side edge and bottom edge. Seems to be a hardware issue, not software.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a4b1012f-41f2-45fc-8632-24f5ad2c3d69'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1742233-b3ca-47d2-8c84-911dddc37d84'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I download DisplayLink Manager to use a DisplayLink docking station?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1742233-b3ca-47d2-8c84-911dddc37d84'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0f8a7313-c64f-403a-a445-bbbf7b4a84b9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Would someone be able to grant me access to the Google sandbox in ITSD?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0f8a7313-c64f-403a-a445-bbbf7b4a84b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '629545f3-2387-45d0-bdad-cfef822ff0f1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'As a new hire, how do I access company Gmail and Google Workspace on my mobile device? I tried the Gmail app and Chrome, verified with Fastpass, but got a you do not have permission to perform the requested action message.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '629545f3-2387-45d0-bdad-cfef822ff0f1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b091987b-0d1d-4ecd-b03a-19b679009b1b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Is WhatsApp accessible on the company laptop, or is it blocked?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b091987b-0d1d-4ecd-b03a-19b679009b1b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4fe54002-65f8-4667-a1df-da5adb0908bb'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How can I access Open WebUI to use other AI apps?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4fe54002-65f8-4667-a1df-da5adb0908bb'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c000a750-29ed-408b-9cb9-aa7bcffc49bc'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Should I use Gemini through Gemini Enterprise on the Okta Dashboard, or through Google Gemini directly?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c000a750-29ed-408b-9cb9-aa7bcffc49bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'badba484-12cc-428b-ad26-8f7e0d0e4fd5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am trying to log into the Okta dashboard for the first time as a new hire and I am getting a login error. What should I do?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'badba484-12cc-428b-ad26-8f7e0d0e4fd5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'af86de0e-187d-4bc9-87a9-09116d0b5805'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'VPN tells me I do not have permission. Is it required to remove the existing Okta Verify on my personal profile? How would I get my 2FA back?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'af86de0e-187d-4bc9-87a9-09116d0b5805'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '29a085a0-93d0-449a-82b1-d3a30197b62e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I keep getting sign-in attempt notifications for Okta AI Gallery Prod and Google Workspace due to failed GlobalProtect VPN zone enforcement. The alerts do not show location, device, or IP. What is causing this?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '29a085a0-93d0-449a-82b1-d3a30197b62e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3d5f3bc9-bcfb-424b-a02c-90f0f8d37eff'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am trying to complete an online training course that requires SSO login, but Okta Verify is asking for a password instead of biometrics, and password reset is not sending a push notification or email link. How can I get logged in?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3d5f3bc9-bcfb-424b-a02c-90f0f8d37eff'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1bf7dca4-d99f-4f37-bef0-3157bf946893'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I am submitting a ticket on behalf of a colleague who can access their laptop and connect to VPN but cannot get Okta Verify to work, blocking access to email, Slack, and other apps.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1bf7dca4-d99f-4f37-bef0-3157bf946893'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3691366-e447-4c6f-aada-f25ada5ce8f2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How should I get help if my Windows security will not verify me on Okta on the first attempt? I get the PIN or fingerprint correct and it still will not log me in.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3691366-e447-4c6f-aada-f25ada5ce8f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '550ab754-8577-4850-bd14-68c6e4123822'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I need help accessing a delegated email account via my Okta-managed mobile device.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '550ab754-8577-4850-bd14-68c6e4123822'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a6c21f4c-cbfc-41d8-940b-2df1e13f6547'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'I just received my corporate iPhone. It says it has been lost and is locked by Okta, and that I should return it.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a6c21f4c-cbfc-41d8-940b-2df1e13f6547'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6e277b46-9d57-4e1d-b2ae-2170b362cb8d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can you help me install Claude Code?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6e277b46-9d57-4e1d-b2ae-2170b362cb8d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '818c5622-1bdd-4154-b1a2-1bd81367eda5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I get access to VS Code on a Mac?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '818c5622-1bdd-4154-b1a2-1bd81367eda5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'abda6b8b-eda4-4f5d-be9f-c2f70306a651'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can we use Claude Code as a VS Code extension?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'abda6b8b-eda4-4f5d-be9f-c2f70306a651'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b9fb246e-4bc8-47ee-8d58-22a59ca6535f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'What does OIG stand for?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b9fb246e-4bc8-47ee-8d58-22a59ca6535f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ecafa5b4-45c1-4a5d-8bbb-1f2b19687524'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'The office printer is streaking thick black ink and leaving faded horizontal lines across all printed pages.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ecafa5b4-45c1-4a5d-8bbb-1f2b19687524'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a33183b6-64a3-45ca-b8da-a38c3b735e67'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'The office printer is showing an error code on its screen and refusing to process any print jobs from the queue.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a33183b6-64a3-45ca-b8da-a38c3b735e67'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4ba0955b-5be1-4970-ae1d-b602c86ff8ae'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'The USB-C extension cable or docking station at my desk is not charging my laptop when plugged in.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4ba0955b-5be1-4970-ae1d-b602c86ff8ae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '781d0d7b-6c12-4f08-9af9-2d0af0aa844f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I install the corporate printer drivers on my new Mac so I can send print jobs to a specific floor''s printer queue?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '781d0d7b-6c12-4f08-9af9-2d0af0aa844f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a6e8b2e8-ac83-4e01-bce8-3e32bdfbc063'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I request a secondary monitor and an upgraded dual-monitor arm setup for my desk?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a6e8b2e8-ac83-4e01-bce8-3e32bdfbc063'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6965729b-935b-46ec-86bf-f0d17eee74b0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request a replacement USB-C laptop docking station for my workstation?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6965729b-935b-46ec-86bf-f0d17eee74b0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dd13e1dd-9c13-44f5-8e19-f6561889c5d3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request specialized heavy-cardstock paper or a specific roll size for the office plotter printer?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dd13e1dd-9c13-44f5-8e19-f6561889c5d3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '774f618a-0d4d-4f3b-b950-e6b90ae88d1c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I get the network name, IP address, or queue configuration details for a specific office printer?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '774f618a-0d4d-4f3b-b950-e6b90ae88d1c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'deeaaf43-9269-42f0-b7cb-6651b187774a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up mobile printing so I can send a document directly from my phone to the office copier?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'deeaaf43-9269-42f0-b7cb-6651b187774a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a25f1d1d-945e-4c50-b453-fa41750f1947'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I order a backup stock of replacement toner cartridges for our team''s local printer?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a25f1d1d-945e-4c50-b453-fa41750f1947'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c4a0cbd3-f92d-4807-8940-21f404f63bba'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I request a longer Thunderbolt cable to connect my laptop to my desktop peripherals?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c4a0cbd3-f92d-4807-8940-21f404f63bba'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '234796f9-a917-4844-9a38-03370cd1e500'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request an IT desk move to relocate my monitor and peripheral setup to a different floor?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '234796f9-a917-4844-9a38-03370cd1e500'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ba58c976-db47-415a-a140-107576370ae3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I set up an automated Zoom cloud recording link to post to our team''s Slack channel after a recurring meeting?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ba58c976-db47-415a-a140-107576370ae3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c08cf983-86ac-4131-bdc8-a544a9e88416'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I request a temporary wireless lavalier mic and IT standby support for an upcoming all-hands meeting?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c08cf983-86ac-4131-bdc8-a544a9e88416'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9b3691ff-dfb6-4550-a3cd-9dae224ece42'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I authorize a guest speaker''s external laptop to share audio and video on our internal Zoom Room network?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9b3691ff-dfb6-4550-a3cd-9dae224ece42'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '57e57b0a-e697-4cdf-a4dc-103c3a589669'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can we get an Apple TV or native casting profile set up for wireless screen sharing in a huddle space?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '57e57b0a-e697-4cdf-a4dc-103c3a589669'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '656695a0-31cd-455e-a8f6-db69a1e74fb4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request a digital whiteboard license upgrade for a meeting room''s touch display?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '656695a0-31cd-455e-a8f6-db69a1e74fb4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '214934f1-c0a0-4890-a33b-13d22338041e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Can I get a walkthrough on syncing a Google Workspace shared calendar to an external room scheduling panel?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '214934f1-c0a0-4890-a33b-13d22338041e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e80da7f7-6167-4b7a-a853-9ba01e11a992'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I request an advanced multi-camera layout and audio mixing setup for a high-profile executive broadcast?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e80da7f7-6167-4b7a-a853-9ba01e11a992'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8bea3f91-7949-43d0-bad6-9da940ba255e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'How do I order a replacement USB-C to HDMI adapter kit for the executive boardroom?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8bea3f91-7949-43d0-bad6-9da940ba255e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a9021d7f-6d45-46f0-8baf-f12b9c9cdd2c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'The dual screens in the main training room are inverted. The presentation shows on the side panel instead of the main screen.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a9021d7f-6d45-46f0-8baf-f12b9c9cdd2c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b79b3ca1-7d12-4c74-862f-266f7994034c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Slack access and account management','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b79b3ca1-7d12-4c74-862f-266f7994034c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd86ba5b7-7f89-4679-8d24-030e92d0c53a'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Slack channel management','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd86ba5b7-7f89-4679-8d24-030e92d0c53a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '280119df-3bea-482d-85da-e64bf60a30d1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Google Workspace and Gemini access','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '280119df-3bea-482d-85da-e64bf60a30d1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2ea269af-433c-4bee-9f16-1de6b4f53a73'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Google Workspace integrations and issues','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2ea269af-433c-4bee-9f16-1de6b4f53a73'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3731be26-c9c0-4354-9b19-83d6f751738d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Adobe license management','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3731be26-c9c0-4354-9b19-83d6f751738d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b3c38240-7851-4326-b342-b8043bb14645'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'JetBrains license management','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b3c38240-7851-4326-b342-b8043bb14645'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a290f6db-10c1-4922-b194-febd4332a922'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Software license renewal','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a290f6db-10c1-4922-b194-febd4332a922'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '736201b3-53dc-4110-889a-20e6d7fcda88'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Application access requests','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '736201b3-53dc-4110-889a-20e6d7fcda88'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'db5b2ca8-ccd1-4e11-90ae-4a2993abcd43'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'YubiKey and hardware MFA','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'db5b2ca8-ccd1-4e11-90ae-4a2993abcd43'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a27d5c42-9004-4041-a0bf-d921a695e086'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Okta Verify setup and troubleshooting','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a27d5c42-9004-4041-a0bf-d921a695e086'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8fe75fb2-c0c2-439d-b732-88297ef36cd0'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'MFA reset and account recovery','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8fe75fb2-c0c2-439d-b732-88297ef36cd0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '77020425-3b14-4686-b9f4-60459a2ba633'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Password reset and account lockout','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '77020425-3b14-4686-b9f4-60459a2ba633'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2a212086-3eb6-4935-8ff6-4afe9a7ff16b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Device enrollment and MDM','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2a212086-3eb6-4935-8ff6-4afe9a7ff16b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'efcafc5a-4b5b-4065-aa8f-b2e3e63fa9ce'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Laptop setup and login issues','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'efcafc5a-4b5b-4065-aa8f-b2e3e63fa9ce'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'da0bb8bf-0600-4bc5-97fa-83d365c2ed78'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Laptop hardware issues','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'da0bb8bf-0600-4bc5-97fa-83d365c2ed78'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bd976dfb-7a9a-4fe6-addf-00be4c0bebe6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Laptop replacement and refresh','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bd976dfb-7a9a-4fe6-addf-00be4c0bebe6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '79b25980-c4e3-44a0-aadd-e671d91e3537'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Docking station and peripherals','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '79b25980-c4e3-44a0-aadd-e671d91e3537'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a7371136-d14d-4721-81cf-b3320409e0f2'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Monitor and desk equipment requests','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a7371136-d14d-4721-81cf-b3320409e0f2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd499d296-2a81-4dce-82f3-568ba3cd33bf'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Printer setup and troubleshooting','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd499d296-2a81-4dce-82f3-568ba3cd33bf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5697130d-c963-482c-9bae-9ce7731b5054'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Print job and printer hardware issues','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5697130d-c963-482c-9bae-9ce7731b5054'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e51cc3f-2761-42f9-8350-952d0338c722'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'VPN connectivity issues','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e51cc3f-2761-42f9-8350-952d0338c722'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '796de6b1-cf85-41fd-bd7b-d4a2ffd57d47'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'VPN configuration and access','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '796de6b1-cf85-41fd-bd7b-d4a2ffd57d47'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4aafaecf-794a-4696-9177-bf51cad89185'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Office badge and building access','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4aafaecf-794a-4696-9177-bf51cad89185'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '46876551-0f55-49bc-9c3a-879502a18fcf'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Office network and printing setup','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '46876551-0f55-49bc-9c3a-879502a18fcf'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3d9b4d57-b259-4a86-84ba-3c17b06ea419'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Zoom account and meeting issues','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3d9b4d57-b259-4a86-84ba-3c17b06ea419'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '904567d8-2375-4a68-8463-40407978e0d1'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Zoom Room and AV equipment','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '904567d8-2375-4a68-8463-40407978e0d1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b9ab9b0b-f93f-4b4c-8806-d1e2044ebf8c'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Calendar integration issues','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b9ab9b0b-f93f-4b4c-8806-d1e2044ebf8c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3fd17203-8ec0-4f63-80f7-d8031cdc5d22'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Email delivery issues','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3fd17203-8ec0-4f63-80f7-d8031cdc5d22'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '504496ce-917d-4dd1-81d1-9657de56ebb9'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Email alias and distribution list management','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '504496ce-917d-4dd1-81d1-9657de56ebb9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5b85329a-9516-486e-a878-bc67f7846939'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'GitHub access and repository setup','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5b85329a-9516-486e-a878-bc67f7846939'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'eccb66e5-0bf4-4372-9509-98cb385fa97b'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Google Drive file sharing','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'eccb66e5-0bf4-4372-9509-98cb385fa97b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9fcfda2b-327a-45c0-8abc-7ffd90a80d8d'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Confluence and Jira access','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9fcfda2b-327a-45c0-8abc-7ffd90a80d8d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2d64c664-ea5a-45dd-a23e-4131c252f2b6'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Atlassian tooling access','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2d64c664-ea5a-45dd-a23e-4131c252f2b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab52aa77-2f4a-45b9-8637-385c36064a2f'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'ServiceNow and Lighthouse tickets','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab52aa77-2f4a-45b9-8637-385c36064a2f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4e61e49c-8ba6-4c71-9aa9-e3a91c9400b5'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Salesforce and CRM access','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4e61e49c-8ba6-4c71-9aa9-e3a91c9400b5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '50c4d679-9140-41bf-a24e-0c61b38e4680'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'NetSuite and finance systems access','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '50c4d679-9140-41bf-a24e-0c61b38e4680'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e86d5899-beb4-40b9-ab72-1b94e1e797ac'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Sales tools access','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e86d5899-beb4-40b9-ab72-1b94e1e797ac'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '458ad61d-18d0-43a5-8d62-2671b11f75c7'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'HR offboarding account deactivation','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '458ad61d-18d0-43a5-8d62-2671b11f75c7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f6b060e4-bc8b-46e0-bd89-0ea5f2024080'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Access revocation and permission corrections','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f6b060e4-bc8b-46e0-bd89-0ea5f2024080'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e48a5802-f2d8-454f-807e-9c4c81b3d77e'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'AI tools and Claude Code','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e48a5802-f2d8-454f-807e-9c4c81b3d77e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b5d19a1b-3a5e-4306-9727-b6bf3f005a67'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Browser restrictions','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b5d19a1b-3a5e-4306-9727-b6bf3f005a67'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ea5578a1-b890-4c04-849e-373ad84caf50'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Security team contact','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ea5578a1-b890-4c04-849e-373ad84caf50'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '99e0d467-05c1-430c-bdfb-fe6528bafbf3'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Employee ID and recovery key lookup','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '99e0d467-05c1-430c-bdfb-fe6528bafbf3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '87d14897-4761-4a03-9b54-ddbf915b8948'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'Corporate device provisioning','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '87d14897-4761-4a03-9b54-ddbf915b8948'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b13d787a-2d29-40ff-9600-2c7b05b0e0c4'::uuid,'270a41cc-9d83-4836-b3aa-643ce9a03d36'::uuid,'AV and conference room setup requests','topic'::public."utterance_type_enum",'2026-07-22 18:41:58.672375+05:30','system','system','2026-07-22 18:41:58.672375+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b13d787a-2d29-40ff-9600-2c7b05b0e0c4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fb7b0bdd-b414-4ef6-964e-09ce69cada04'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the remote work guidelines for my location?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fb7b0bdd-b414-4ef6-964e-09ce69cada04'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '893ddff9-b4f8-4b8b-bd13-2fa0936bc582'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get a new link for a survey I never received?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '893ddff9-b4f8-4b8b-bd13-2fa0936bc582'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fc389371-49ff-44c9-83c3-91e194badfae'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'file feed','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fc389371-49ff-44c9-83c3-91e194badfae'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1ee2d20e-d711-40e7-ba8a-50b7bd0c0af2'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'victimizing','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1ee2d20e-d711-40e7-ba8a-50b7bd0c0af2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b6e90057-d671-472d-831d-d78e828a69d0'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'victimized','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b6e90057-d671-472d-831d-d78e828a69d0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b73b1e34-2cb3-4ce5-8451-992226f1480a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Does Okta offer a company-sponsored retirement or pension plan?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b73b1e34-2cb3-4ce5-8451-992226f1480a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5ca562de-51b0-420f-a428-d4fb64e35002'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When does my Delta Dental coverage begin?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5ca562de-51b0-420f-a428-d4fb64e35002'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8ae45597-bdee-4c6e-9c24-d4d27f416083'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I pick up my new laptop during onboarding?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8ae45597-bdee-4c6e-9c24-d4d27f416083'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '09f9a4dd-9b90-4fc4-8a60-d7647de7c65b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How many weeks of work from home can I take in a year?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '09f9a4dd-9b90-4fc4-8a60-d7647de7c65b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3f10045b-687b-4265-adf2-e50ec5b564bc'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'disparate treatment','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3f10045b-687b-4265-adf2-e50ec5b564bc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c251ff78-4ae1-4447-b364-580fb1286021'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'escalate, escalating','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c251ff78-4ae1-4447-b364-580fb1286021'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd4774003-7a0b-40c2-85a0-1b8acfb746a9'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'national origin','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd4774003-7a0b-40c2-85a0-1b8acfb746a9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8b2bda6a-5e86-4e34-8cf0-b056310db9dd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What merchants can I use for OktaWell?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8b2bda6a-5e86-4e34-8cf0-b056310db9dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0bf89307-761e-4f0d-ac81-6f24160f2211'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What expenses qualify for OktaWell reimbursement?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0bf89307-761e-4f0d-ac81-6f24160f2211'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '22c386e1-ca0f-4bc4-8960-7033db9b95b1'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'non-compliant','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '22c386e1-ca0f-4bc4-8960-7033db9b95b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8d15533d-8fe0-44ee-8bfe-74ce0bfc1610'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I change my answers after submitting a survey?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8d15533d-8fe0-44ee-8bfe-74ce0bfc1610'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '25b0903c-0f95-48c1-9b4a-a86dd24cbcd1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where do I request a verification of employment letter?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '25b0903c-0f95-48c1-9b4a-a86dd24cbcd1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c0c94b41-fe66-41ef-941c-d9b3fd329262'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'sexual','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c0c94b41-fe66-41ef-941c-d9b3fd329262'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a991a2f6-8aba-4d86-aeb2-16b57d04fac7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is there a list of approved vendors for the OktaWell program?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a991a2f6-8aba-4d86-aeb2-16b57d04fac7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5e218396-3498-4a45-99f1-6e6d5dbddde8'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What parental or family leave am I entitled to?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5e218396-3498-4a45-99f1-6e6d5dbddde8'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e3c608c8-2eb9-40d7-b181-0c70f8e4f497'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'sexually','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e3c608c8-2eb9-40d7-b181-0c70f8e4f497'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '36155e2c-287f-416b-ac10-d454376074b3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the temporary work from home policy?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '36155e2c-287f-416b-ac10-d454376074b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9d0a74b2-8703-4170-aa89-7d0b3afb54b3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I return my contractor laptop when I convert to a full-time employee?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9d0a74b2-8703-4170-aa89-7d0b3afb54b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8d3bfb05-c7c4-452d-89b3-3e91b63e3a62'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'unwanted','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8d3bfb05-c7c4-452d-89b3-3e91b63e3a62'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '20fe9e2c-ec4d-4bc5-ad24-6f60d2b098e4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I remove myself from a training I was enrolled in?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '20fe9e2c-ec4d-4bc5-ad24-6f60d2b098e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e102d1ac-35f3-42be-9150-267cafe79ada'::uuid,'9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid,'violation','utterance'::public."utterance_type_enum",'2026-07-24 17:55:18.751459+05:30','anurag.batra@okta.com','anurag.batra@okta.com','2026-07-24 17:55:18.751459+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e102d1ac-35f3-42be-9150-267cafe79ada'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6de4d462-874a-443c-9d0f-023ae0367ae7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What can I buy with my OktaWell wellbeing account?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6de4d462-874a-443c-9d0f-023ae0367ae7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a4b3f0f1-ae81-47b2-bdc7-7398dd9bf12d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Why can''t I find my assigned course in the Learning Portal?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a4b3f0f1-ae81-47b2-bdc7-7398dd9bf12d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2324b408-0530-4c50-b87e-4e80a540ecf5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'When can an early background check be initiated?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2324b408-0530-4c50-b87e-4e80a540ecf5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '44f51a60-2bc0-45a9-9afc-2e07c2217bf7'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who provides the Okta Voice survey link to employees?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '44f51a60-2bc0-45a9-9afc-2e07c2217bf7'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f36e51b1-fbf2-43b9-8eab-f0dedada2ca0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Do I need to disclose an arrest to Okta?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f36e51b1-fbf2-43b9-8eab-f0dedada2ca0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c9032e50-518b-4094-b081-2afa69adfe61'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I submit an OktaWell reimbursement?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c9032e50-518b-4094-b081-2afa69adfe61'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '19169f00-c28c-4011-9a1b-5cb3a64f34d2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the in-office requirement for my office?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '19169f00-c28c-4011-9a1b-5cb3a64f34d2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd8554f67-c7c3-4431-8cfc-e8927fe8b614'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can the background verification process be expedited?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd8554f67-c7c3-4431-8cfc-e8927fe8b614'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8fffcafc-ef56-457f-9674-180a0dca144a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What happens if I get arrested?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8fffcafc-ef56-457f-9674-180a0dca144a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '35181216-e304-4f8f-ad34-359dd8fdb9e0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Which brokerage does Okta''s ESPP use?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '35181216-e304-4f8f-ad34-359dd8fdb9e0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd7b278af-1286-4fdf-9067-ebf85e403953'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I reschedule an instructor-led training session?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd7b278af-1286-4fdf-9067-ebf85e403953'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b1e5a161-75f3-4f7d-94e6-2c0bfb0fa72e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I redeem my wellbeing health voucher?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b1e5a161-75f3-4f7d-94e6-2c0bfb0fa72e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5a84f7a1-9aa6-4ac5-bfcb-fe3c50f1b164'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I drop off my contractor laptop and pick up my new one during onboarding?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5a84f7a1-9aa6-4ac5-bfcb-fe3c50f1b164'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '479f84d0-ec83-4700-8e0f-5e914e67c593'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I get an employment verification letter?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '479f84d0-ec83-4700-8e0f-5e914e67c593'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e82b9739-04e9-4862-9637-e5a52fbdc0b1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is my start date contingent on my background check clearing?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e82b9739-04e9-4862-9637-e5a52fbdc0b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9f380358-1a95-48e2-8ead-90e96b1f9a3d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can a background check be expedited for fast hiring timelines?','utterance'::public."utterance_type_enum",'2026-07-16 13:26:39.217668+05:30','akash.chatterjee@okta.com','akash.chatterjee@okta.com','2026-07-16 13:26:39.217668+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9f380358-1a95-48e2-8ead-90e96b1f9a3d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '436aa53c-16a0-4e65-bbdf-8d15ddf44e9a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can a new hire find their schedule and onboarding details for their first week in the office based in Toronto?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '436aa53c-16a0-4e65-bbdf-8d15ddf44e9a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f59db9d1-7a82-4301-b47e-f0614c6c87e4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the specifics of the sick leave policy for employees based in India?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f59db9d1-7a82-4301-b47e-f0614c6c87e4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1267f3e1-cd2d-40a9-9f54-15a8824e4d9f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are we allowed to use company funds to purchase a recurring subscription gift for our admin as a token of appreciation?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1267f3e1-cd2d-40a9-9f54-15a8824e4d9f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'cf571b98-dbbd-4d05-a140-69fde52f440a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is on-call pay processed for employees supporting production environments outside of regular hours?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'cf571b98-dbbd-4d05-a140-69fde52f440a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c40b0850-dca3-4ff2-9497-a7f0c2a70897'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the correct procedure for issuing a monetary reward or points equivalent to a contractor who won a team activity?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c40b0850-dca3-4ff2-9497-a7f0c2a70897'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '85fc4642-bcb5-45a6-bfed-26cbc8b22994'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who do I contact to change my registration date for an upcoming instructor-led training course?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '85fc4642-bcb5-45a6-bfed-26cbc8b22994'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '93b8e2e7-c2e6-40dc-aa09-4e93e975dcf9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the steps for a new employee in the ANZ region to sign up for health insurance benefits?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '93b8e2e7-c2e6-40dc-aa09-4e93e975dcf9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '6373f331-1eb4-4225-afac-9661bd1641e5'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find a comprehensive list of approved vendors for the OktaWell program?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '6373f331-1eb4-4225-afac-9661bd1641e5'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ab6cfbc2-a7f1-4710-85ec-a76b03e5637c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can the background verification process be expedited to keep up with fast hiring timelines?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ab6cfbc2-a7f1-4710-85ec-a76b03e5637c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '559f1bb8-3fba-466d-95ae-57618346810b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What are the scheduled dates for the upcoming company wellness week?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '559f1bb8-3fba-466d-95ae-57618346810b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f0623db-a575-4da3-a500-295a630ae13c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can I claim digital subscriptions like YouTube Premium or iCloud storage under the OktaWell reimbursement benefit?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f0623db-a575-4da3-a500-295a630ae13c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '48b87b4a-7ffe-41e1-97f1-90bc2ed7a5b1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I request an extension for an employee''s mandatory compliance training if they are currently on sick leave?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '48b87b4a-7ffe-41e1-97f1-90bc2ed7a5b1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '92fb7837-ba82-4be0-8781-d304a008ef8c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the process for obtaining a formal business travel invitation letter for an upcoming offsite?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '92fb7837-ba82-4be0-8781-d304a008ef8c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b8528879-c3ce-4849-926b-591528144d3f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Can you issue a letter verifying my employment and confirming the company''s superannuation contributions for a mortgage application?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b8528879-c3ce-4849-926b-591528144d3f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fd8f5a29-e8f1-43eb-be8a-196351c1d978'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Who should I contact if I am experiencing technical difficulties completing my General Security Awareness training?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fd8f5a29-e8f1-43eb-be8a-196351c1d978'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a7889e89-63dc-4f99-8b8c-ec851ae80a0c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the maximum company match percentage or amount for 401k contributions?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a7889e89-63dc-4f99-8b8c-ec851ae80a0c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7f28f1d4-8793-4ffa-b13a-aad2f2dede42'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Why isn''t my recently finished compliance training showing as complete in my transcript?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7f28f1d4-8793-4ffa-b13a-aad2f2dede42'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e3552bc4-fc6a-444c-a2cf-b3244898c0dc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What should I do if a mandatory training session conflicts with an important priority meeting?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e3552bc4-fc6a-444c-a2cf-b3244898c0dc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b0aa7120-93af-4f47-922c-0c09aa9fece1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can we reassign onboarding tasks in the system if the new hire''s manager hasn''t started yet?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b0aa7120-93af-4f47-922c-0c09aa9fece1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '842d8976-1ab7-4fef-b1ab-d466c3b1c872'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I eligible for holiday premium pay if I am working onsite in the US during a public holiday in my home country?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '842d8976-1ab7-4fef-b1ab-d466c3b1c872'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fb14a0c7-667d-458e-8a7b-4cbaa3d3a109'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the policy for flexible work arrangements?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fb14a0c7-667d-458e-8a7b-4cbaa3d3a109'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0ccd2594-2469-4a44-82e9-52d8e8d17420'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Should employee recognition go through Oktappreciate instead of expenses?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0ccd2594-2469-4a44-82e9-52d8e8d17420'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f7a5deb6-0990-4bc6-94a3-4f7f599ca6b3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I find the task to review employee probations?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f7a5deb6-0990-4bc6-94a3-4f7f599ca6b3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '8f5983d5-d631-4774-bfd7-203e95ad960b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Could you please share the current guidelines regarding the annual permissible remote work duration for employees based in Bengaluru?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '8f5983d5-d631-4774-bfd7-203e95ad960b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '05c602bd-d295-4572-a793-c4f71a1da1a6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I just got married. How can I update my legal name in Workday and what are the requirements?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '05c602bd-d295-4572-a793-c4f71a1da1a6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c95bbc0b-f827-4198-9f63-af22b571ee5b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Where can I check my remaining paid annual leave (PTO) balance?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c95bbc0b-f827-4198-9f63-af22b571ee5b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1200563d-e2a5-405d-9d69-7d75c6419c54'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I pick the right buddy for my new hire?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1200563d-e2a5-405d-9d69-7d75c6419c54'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '49d773b9-a54e-436c-b69a-292524fcf09f'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the benefit of assigning a buddy to my new hire?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '49d773b9-a54e-436c-b69a-292524fcf09f'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '3665d698-d99b-456d-80d1-0e85c4935728'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I currently have an HSA with Fidelity. Do I need to re-enroll during Open Enrollment or leave it as is?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '3665d698-d99b-456d-80d1-0e85c4935728'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b2167373-6830-4e33-8d77-d46cba8a00c6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Since my onboarding is happening at a different office location, am I able to drop off my old contractor laptop and pick up my new one there?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b2167373-6830-4e33-8d77-d46cba8a00c6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'b98ca0b3-abc2-482b-a87b-89b265059a45'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Is cash reimbursement allowed for employee recognition?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'b98ca0b3-abc2-482b-a87b-89b265059a45'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7d7fd449-b43e-4d6b-91c4-193f35e10bda'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How can I refer an intern?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7d7fd449-b43e-4d6b-91c4-193f35e10bda'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e451d5c-45f2-4e47-b9d1-ae7644fd4fef'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Am I eligible for a new laptop?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e451d5c-45f2-4e47-b9d1-ae7644fd4fef'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c35c512f-6b83-4a05-b6b4-741a20329659'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How much is the employee referral bonus and when will it be paid out?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c35c512f-6b83-4a05-b6b4-741a20329659'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7ae254b3-1ca5-47ad-b870-301d447048d6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How does Okta''s 401(k) match work and how do I manage my contribution?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7ae254b3-1ca5-47ad-b870-301d447048d6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '202cef19-e42d-42f0-b13e-1362056e4919'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Why can''t I find the Okta Essentials (on-demand) course in Cornerstone?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '202cef19-e42d-42f0-b13e-1362056e4919'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5524884f-4f6b-4183-8ebf-a3d675b3c3b9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I update or correct a learner''s training transcript?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5524884f-4f6b-4183-8ebf-a3d675b3c3b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '847b446f-610a-439a-9060-aa615deec04d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I submit an OktaWell reimbursement and what expenses qualify?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '847b446f-610a-439a-9060-aa615deec04d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '882214b5-a91d-47e8-ba72-582d664a8e29'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'There is an error in my personal data that is affecting my benefits. How do I correct it?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '882214b5-a91d-47e8-ba72-582d664a8e29'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '83802348-12b3-4e36-b499-b15b021caae4'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How are retirement contributions handled for employees in Argentina?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '83802348-12b3-4e36-b499-b15b021caae4'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'bbf3b4dd-2c66-487b-8d3a-5c67d56beb86'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is Australia''s Carer''s Leave and how do I apply?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'bbf3b4dd-2c66-487b-8d3a-5c67d56beb86'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '5e592ebe-5dbc-4bbc-89b1-ca65c3985cb0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is ''International Time Off'' for Belgium employees?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '5e592ebe-5dbc-4bbc-89b1-ca65c3985cb0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '429fbde9-8373-4b74-a944-5b962528479d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Tell me more about the SmartMonday superannuation brochure.','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '429fbde9-8373-4b74-a944-5b962528479d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ddf772f0-9544-4581-99a7-d72320d1eee1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the SmartMonday superannuation brochure?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ddf772f0-9544-4581-99a7-d72320d1eee1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4436abd7-e2ba-4b32-951b-b128504bdca1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I am a new hire and my onboarding tasks are not showing up in Workday. What should I do?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4436abd7-e2ba-4b32-951b-b128504bdca1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9ce870f2-7ae4-401c-86a9-7c628d80a156'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I register for or get details about in-person new hire orientation?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9ce870f2-7ae4-401c-86a9-7c628d80a156'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2e4f267e-6905-4c93-9897-8e9b08f1e2b6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I got a spot bonus. Where can I find information on it?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2e4f267e-6905-4c93-9897-8e9b08f1e2b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '9c8d87b9-04e0-4f77-8c4e-d094948df6b6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the company policy if an employee is arrested?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '9c8d87b9-04e0-4f77-8c4e-d094948df6b6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0c60085e-5b48-4afa-91e8-857eec016974'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How do I access LearnLux?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0c60085e-5b48-4afa-91e8-857eec016974'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'c3895346-c0f9-46f5-8274-e29f469e5017'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'I have a question about my RSU grant. Who can help?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'c3895346-c0f9-46f5-8274-e29f469e5017'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a06121bf-fc29-47b9-a325-2391ca0b7f47'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Are extensions permitted for interns based in the United Kingdom?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a06121bf-fc29-47b9-a325-2391ca0b7f47'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '56375628-e4db-4ba2-aab2-c2e6db034852'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'How is the 10-day sick time entitlement adjusted for an Irish intern''s FTE percentage?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '56375628-e4db-4ba2-aab2-c2e6db034852'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'e4c118ac-f774-4a41-b231-03fc987e6328'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'What is the standard maximum length of service permitted for UK interns?','utterance'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'e4c118ac-f774-4a41-b231-03fc987e6328'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '29826bfa-8674-478e-ae99-8b89c5806676'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Background check process','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '29826bfa-8674-478e-ae99-8b89c5806676'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '57f68e96-3982-4464-a539-76136cfd81dd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'PTO and holiday policies','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '57f68e96-3982-4464-a539-76136cfd81dd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '36397512-18f3-4305-b06b-2c3f4d65d2bd'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'International leave policies','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '36397512-18f3-4305-b06b-2c3f4d65d2bd'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4381bb02-2f14-4a40-aa2c-328c3dca9374'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'HSA and 401k contributions','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4381bb02-2f14-4a40-aa2c-328c3dca9374'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f0014158-1229-4203-ba2c-e703a54d0c36'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'ESPP and RSU stock plans','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f0014158-1229-4203-ba2c-e703a54d0c36'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '878c7f0c-18b8-4552-92b4-387d2801420d'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Family support benefits','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '878c7f0c-18b8-4552-92b4-387d2801420d'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'f87bc49a-b4e4-4188-a4d7-a1dbd31549fc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Superannuation and retirement contributions','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'f87bc49a-b4e4-4188-a4d7-a1dbd31549fc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'de3ad197-12af-48c2-99f1-86fdd8be86b9'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Fitness and wellness reimbursement','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'de3ad197-12af-48c2-99f1-86fdd8be86b9'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '85be56dd-ebe1-4c52-a01d-0e50c657902c'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Wellness program vendors and schedule','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '85be56dd-ebe1-4c52-a01d-0e50c657902c'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '281429cc-9ce2-4f76-9714-116271a54021'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Employee recognition program','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '281429cc-9ce2-4f76-9714-116271a54021'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '51b52c52-a0d6-4792-a125-797dafdb6a82'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Spot and referral bonuses','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '51b52c52-a0d6-4792-a125-797dafdb6a82'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'ecabf7bc-b142-4095-947f-1f44c0fcec59'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Performance review and promotion process','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'ecabf7bc-b142-4095-947f-1f44c0fcec59'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd766c6bb-2212-402e-8dca-c0265d2382cc'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'On-call and holiday pay','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd766c6bb-2212-402e-8dca-c0265d2382cc'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dc81e770-3028-4640-8670-fa65eb0fb7ad'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Training registration and transcripts','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dc81e770-3028-4640-8670-fa65eb0fb7ad'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '2c78f6c5-6625-4bfe-8f9d-d1ef9501bcf0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Compliance training','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '2c78f6c5-6625-4bfe-8f9d-d1ef9501bcf0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '68d9a3df-4fcf-47f8-8d21-662594205e6a'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Learning platform access','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '68d9a3df-4fcf-47f8-8d21-662594205e6a'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'dab1054a-4741-4eb0-bb8a-57fd6590e218'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Employee survey management','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'dab1054a-4741-4eb0-bb8a-57fd6590e218'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7f388491-37f4-4e04-b53b-7da1bdaf22f6'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Employment verification letters','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7f388491-37f4-4e04-b53b-7da1bdaf22f6'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '397ef731-f441-4f99-863b-c25d532f8d5b'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Equipment and laptop eligibility','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '397ef731-f441-4f99-863b-c25d532f8d5b'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4a2afd31-4937-42ed-9f03-0295f3559ce2'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid,'Intern policies','topic'::public."utterance_type_enum",'2026-07-22 18:41:38.918122+05:30','system','system','2026-07-22 18:41:38.918122+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4a2afd31-4937-42ed-9f03-0295f3559ce2'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '7249bd56-2e20-4df9-8468-d55b27ee8ec3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I want to request a spot-bonus for one of my employee''s who has had an exceptional Q2, how can I request this?','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '7249bd56-2e20-4df9-8468-d55b27ee8ec3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'a095aa04-ed12-48d0-beee-dd7b08a86fb3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to update my direct report''s business title','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'a095aa04-ed12-48d0-beee-dd7b08a86fb3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '33763cfb-fa2e-4f6b-8469-8fa04a233a83'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I need to submit a payment request for an employee who worked on-call over the weekend from 7/25-7/26 for 8 hours each day','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '33763cfb-fa2e-4f6b-8469-8fa04a233a83'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'fefb5042-80a6-453f-b9c0-6cb9221bdbc3'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'How do I start to evaluate performance for someone not meeting expectations on my team?','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'fefb5042-80a6-453f-b9c0-6cb9221bdbc3'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '1abddb2a-e0ed-43ad-9667-798ba544c49e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'I have an under-performing employee; how do I put them on a PIP?','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '1abddb2a-e0ed-43ad-9667-798ba544c49e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '58b57b44-1cac-46be-a224-7d1f670324d0'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'One of my employees just put in their 2 weeks notice, where do I process their resignation?','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '58b57b44-1cac-46be-a224-7d1f670324d0'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'df892cef-f2e1-427f-9d40-6ba4176488f1'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'One of my reports didn''t meet their quarterly quota, what is the process for starting a PIP?','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'df892cef-f2e1-427f-9d40-6ba4176488f1'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT 'd1e24c47-1f74-4b50-9081-3343ab9bd986'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'A direct report is leaving Okta on 8/1, can I submit their termination in Workday?','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = 'd1e24c47-1f74-4b50-9081-3343ab9bd986'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4330be18-25b2-413a-a61a-886610e3e945'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'How do I request a bonus payment for an employee outside of the annual cycle?','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4330be18-25b2-413a-a61a-886610e3e945'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4f96a3ca-7467-4a61-8fe7-413b76d1666e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Change my employee''s supervisory org and move them into a manager role on 8/1/26','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4f96a3ca-7467-4a61-8fe7-413b76d1666e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '4bd787ea-2860-4bca-9118-10d5cd191c6e'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'How do I submit a resgination for an employee leaving?','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '4bd787ea-2860-4bca-9118-10d5cd191c6e'::uuid);

INSERT INTO skill_utterance (utterance_id,skill_id,utterance_text,utterance_type,created_at,created_by,last_updated_by,updated_at)
SELECT '0d0dc0c2-b0d8-4649-a537-0a356606b003'::uuid,'8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid,'Move all direct reports under X to X effective on 8/1/26','utterance'::public."utterance_type_enum",'2026-07-28 23:37:45.45863+05:30','guilherme.gadelha@okta.com','guilherme.gadelha@okta.com','2026-07-28 23:37:45.45863+05:30'
WHERE NOT EXISTS (SELECT 1 FROM skill_utterance WHERE utterance_id = '0d0dc0c2-b0d8-4649-a537-0a356606b003'::uuid);

