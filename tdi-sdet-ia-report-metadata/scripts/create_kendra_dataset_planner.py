#!/usr/bin/env python3
"""
Generate an Excel workbook for planning the Agentforce Kendra dataset.
Sheets:
  1. Agentforce Kendra Dataset  — full Q&A dataset with categories & evaluation
  2. Document Inventory         — catalog of all docs to index
  3. FAQ Dataset                — question / answer pairs for Kendra FAQ index
  4. Test Queries               — test queries with expected answers & evaluation criteria
  5. Metadata Schema            — Kendra index attribute definitions
  6. Data Sources               — Kendra data-source configuration tracker
  7. Coverage Matrix            — topic coverage & gap analysis
"""

import os
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import (
    Alignment,
    Border,
    Font,
    PatternFill,
    Side,
)
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

# ── Styling ──────────────────────────────────────────────────────────────────
HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
HEADER_FILL = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
SECTION_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
GREEN_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
YELLOW_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
RED_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)
WRAP_ALIGN = Alignment(wrap_text=True, vertical="top")
CENTER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)

# ── Agentforce Kendra Dataset ────────────────────────────────────────────────
# Each entry: (category, query, expected_response, response_type, has_links)
AGENTFORCE_KENDRA_DATA = [
    (
        "Directory Integration / AD",
        "We are planning to remove AD as a Source for Okta from both our Preview and Prod environments. We are currently putting together a plan, and wondered if you have any advice, or any guides to ensure we think of everything we need to.",
        'That\'s a great question. Based on the available information, there are a few key areas to plan for when removing Active Directory (AD) as a profile source in Okta.\n\nHere are the main steps and best practices:\n1. Review profile sourcing – Before removing AD, ensure another profile source (like Okta Universal Directory or an HR system) is ready to take over.\n2. Disable profile mastering – In the Admin Console, remove AD as the profile master to stop automatic updates from AD to Okta.\n3. Review and update attribute mappings – Use the Okta Profile Editor to confirm that attributes previously mastered by AD are now mapped correctly to the new source or have default values.\n4. Check dependencies – Review group rules, application assignments, and provisioning settings that may currently depend on AD attributes or groups.\n5. Test in a non-production environment – It\'s strongly recommended to perform all steps in the Preview environment first to make sure no data or access is lost.\n6. Manual or bulk updates – If any user data becomes incomplete, you can update profiles manually or by importing a CSV.\n7. Uninstall AD agents (optional) – Once you\'re sure AD is no longer needed, you can uninstall the Okta AD Agent from your servers.\n\nHelpful articles:\n- Best Practices when Switching from One Profile Source to Another\n- How To Uninstall the Okta AD Agent From Windows Server',
        "Detailed Guidance",
        "Yes",
    ),
    (
        "Authentication / MFA",
        'How do I enable "Authentication Method Chain" feature to add 3rd factor for authentication.',
        'To enable the Authentication Method Chain feature so users can verify with a third factor in Okta Identity Engine, follow these steps:\n1. Go to Security > Authentication Policies in your Okta Admin Console.\n2. Select the application you want to protect.\n3. Choose the policy Rule you want to edit, then click Edit under Actions.\n4. In the THEN Access is section, select Authentication method chain from the dropdown list.\n5. Define the sequence of authentication methods (for example, password → Okta Verify → security key).\n6. Save your changes.\n\nThis feature lets you require users to authenticate with multiple methods in a specific order.\n\nPlease note that the Authentication Method Chain feature is included with MFA or Adaptive MFA licenses. If you don\'t see the option, your environment may need a license upgrade.\n\nHelpful article: Require Third MFA Factor (Authenticator Sequencing on OIE)',
        "Step-by-Step",
        "Yes",
    ),
    (
        "SIEM / Logging",
        "No results for the policy.rule.update eventType in SEIM",
        'If your SIEM isn\'t showing results for the policy.rule.update event, it could mean one of the following:\n- No policy rule updates have occurred during the time range you\'re searching.\n- The event data hasn\'t yet been ingested or synchronized from Okta to your SIEM.\n- The search filter or event mapping in your SIEM doesn\'t exactly match Okta\'s event name.\n\nTo confirm that these events exist in Okta, you can check directly in the Okta System Log:\n1. Go to Reports > System Log in the Admin Console.\n2. In the search bar, enter: eventType eq "policy.rule.update".\n3. Adjust the date range if needed.\n\nIf you see the events in the System Log but not in your SIEM, you may need to verify that your SIEM integration is capturing policy events from Okta.',
        "Troubleshooting",
        "No",
    ),
    (
        "Workflows / Workday",
        "When trying to add the Workday Connector to Okta Workflows, I am entering in all required information like the Client ID, Client Secret, authorization domain, etc. But for some reason I am not getting a green checkmark in the \"Authorization domain\" and \"Token and API Endpoint domain\" fields. This is stopping us from continue the implementation of Workday as we need to ensure we have automated processes in place.",
        'When the green checkmark doesn\'t appear for the "Authorization Domain" or "Token and API Endpoint Domain" fields, it usually means the values entered don\'t match the required format or Workday isn\'t reachable for validation. Here are a few things you can check:\n\n1. Make sure the Authorization Domain follows this format: https://{authorization_domain}/{tenant}/authorize. Only enter the {authorization_domain} portion (for example: impl.workday.com).\n2. For the Token and API Endpoint Domain, use the domain portion of your Workday REST API URL. Example: if your API endpoint is https://wd2-impl-services1.workday.com/ccx/api/v1/okta_example, then this field should be wd2-impl-services1.workday.com.\n3. Confirm that you\'re signed in to Workday in the same browser session before creating the connection.\n4. Check whether Workday is under maintenance. Their API is unavailable between 8 PM PT Friday and 11 AM PT Saturday.',
        "Troubleshooting",
        "No",
    ),
    (
        "Directory Integration / AD",
        "Unable to install AD Agent",
        'There are a few common reasons why an AD Agent installation might fail. Common issues and their fixes based on the error:\n- If you see "Microsoft Edge Webview2 Runtime Download failed", try running the installer as Administrator and manually install the Microsoft Edge WebView2 Runtime.\n- If the authentication page opens but you can\'t enter a username or password, turn off IE Enhanced Security Configuration or add your Okta URL to trusted sites.\n- If you\'re using AWS Simple AD, please note that Okta AD Agent cannot be installed with it. You\'ll need to use another directory service.\n\nHelpful articles:\n- AD Agent Install Error "Microsoft Edge Webview2 Runtime Download failed"\n- Okta Agent Unable to Complete the Installation\n- Unable to Install the AD Agent with AWS Simple AD',
        "Troubleshooting",
        "Yes",
    ),
    (
        "Directory Integration / AD",
        "After an AD sync to Okta or all our Usernames that matched the salesforce app configured on the Okta side has been update and no longer matched",
        'It sounds like after your AD sync, the Okta usernames changed and no longer match the Salesforce usernames.\n\nThis can happen if:\n- The AD integration is configured as the profile source, and Okta usernames are being updated from an AD attribute.\n- The Salesforce app\'s "Application username format" is tied to the Okta username.\n\nYou can correct this by updating Salesforce usernames in bulk through provisioning:\n1. In the Okta Admin Console, go to Apps > Salesforce > Provisioning.\n2. Temporarily uncheck the Create and Deactivate options.\n3. Go to Sign On > Application username format, change the format to match the desired value.\n4. Set Update application username to Create and update.\n5. Refresh the page and click Update Now.\n6. Verify and fix any provisioning errors.\n7. Set Update application username back to Create only, and re-enable the Create and Deactivate options.\n\nHelpful article: Update the Salesforce Username in Bulk through Provisioning with Okta',
        "Step-by-Step",
        "Yes",
    ),
    (
        "Directory Integration / AD",
        "I\'m trying to add a user called dup tech into Okta. This account has been in AD for a while. I see the user in the logs but not under people. What am I missing?",
        "Since the user exists in Active Directory but doesn't appear under People in Okta, it may be that the user hasn't been imported or assigned correctly from AD yet.\n\nA few things to check:\n1. Confirm that the AD integration is active and the directory agent is running.\n2. In the Admin Console, go to Directory → Directory Integrations → Active Directory.\n3. Click Import Now to manually sync users from AD.\n4. After the import completes, check under Directory → People to see if the user appears.\n\nIf the user still doesn't show up, confirm whether the AD user is in an OU that's included in your Okta import settings.",
        "Troubleshooting",
        "No",
    ),
    (
        "Backup / Disaster Recovery",
        "Let\'s say due an incident, some or all of our critical settings/configurations (e.g attribute mappings for user provisioning, Okta rules used for automation in app assignments, Authentication policies, etc.) get deleted - either by mistake or on purpose. Do we have a way to recover those settings/configs should such incident happens?",
        "Okta does not have a built-in backup or restore feature for configuration data such as attribute mappings, automation rules, or authentication policies. Once these are deleted or changed, they cannot be automatically recovered.\n\nHere's what Okta recommends:\n- There are no native Okta tools to roll back or restore an org's configuration.\n- It's best to document or export configuration details before making changes.\n- Okta APIs can be used to collect and store configuration information for manual restoration if needed later.\n- Enhanced Disaster Recovery does not include configuration backup or restoration; it focuses only on service availability during regional outages.\n\nHelpful article: Is There Any Tool/Utility to Backup and Restore Okta Orgs",
        "Informational",
        "Yes",
    ),
    (
        "Directory Integration / AD",
        "An scheduled import(AD) failed due to app assignment last night. We\'ve cancelled the failed (full) import and resumed incremental imports. We\'d like to re-run the full import, but we\'d like to know the details of the impact before doing so. Is there a way to find out which app and which users are to be unassigned?",
        "When an import safeguard or roadblock occurs, details about which users and apps are affected can be reviewed in the Import Monitoring report in the Admin Console.\n\nHere's what you can do:\n1. In the Admin Console, go to Reports > Import Monitoring.\n2. Review the warning dialog for the failed import. It will show details about the import and the reason it stopped.\n3. If the details shown aren't enough and you need a list of the specific users or groups involved, Okta Support can provide that information.\n\nTo get that level of detail, please open a case with Okta Support: https://support.okta.com/help/s/opencase",
        "Troubleshooting",
        "Yes",
    ),
    (
        "Custom Domain / SSO",
        "We are implementing some new integration into a user platform that uses Okta for it\'s IdP. As part of that we want to bring them both onto the same domain to remove barriers like 3rd party cookies, allowing users to store passwords in password managers, etc.",
        "Bringing both your Okta org and the user platform onto the same domain is a good approach to avoid third-party cookie issues and improve the user experience.\n\nTo do this, you can set up a custom domain in Okta. This makes Okta's URLs part of your company's main domain, so cookies are treated as first-party. For example:\n- If your Okta org is company.okta.com and your app is app.company.com, you can create a custom domain like login.company.com.\n\nOnce the custom domain is set up:\n1. Point your apps to use that new domain.\n2. Update any external Identity Provider configurations (such as SAML ACS URLs) to match the new domain.\n3. If you have a self-hosted Sign-In Widget, make sure it uses the custom domain in its baseUrl or issuer settings.\n\nHelpful article: How Blocked Third Party Cookies can Potentially Impact an Okta Environment",
        "Detailed Guidance",
        "Yes",
    ),
    (
        "Provisioning / Import",
        'Applications do not have the option to "import" users',
        'When an application in Okta doesn\'t show the "Import" option, it typically means that provisioning hasn\'t been set up for that app yet.\n\nBefore provisioning is configured, the only available import option is Import from CSV. However, this method doesn\'t automatically match or confirm users — each must be manually confirmed.\n\nHelpful article: Application "Import from CSV" Not Auto-Matching Users',
        "Informational",
        "Yes",
    ),
    (
        "Org Setup",
        "Help me set up my okta org",
        "To set up your Okta org, you'll need to go through a few main steps:\n\n1. Create your Okta account – Sign up for an Okta Developer Edition org if you don't already have one. After signing up, Okta will send a verification email.\n2. Enable required features – Make sure the Interaction Code grant type is enabled. Update your default custom authorization server if needed.\n3. Create an application – In the Admin Console, create an app integration for your use case.\n4. Set up trusted origins (for web apps) – Go to Security > API > Trusted Origins. Click Add Origin and enter a name and base URL. Select both CORS and Redirect checkboxes and click Save.\n5. Configure your org for your use case – For basic password login, passwordless, or multifactor login, set up policies and authenticators according to your needs.\n\nHelpful article: Set up your Okta org | Okta Developer",
        "Step-by-Step",
        "Yes",
    ),
    (
        "Authentication / SSO",
        "Our executive is getting a 403 Access Forbidden error when trying to access ChatGPT SSO application",
        'A "403 Access Forbidden" error can happen for a few reasons in Okta:\n1. Review the authentication or sign-on policies for the ChatGPT SSO application to ensure the executive meets the requirements.\n2. Check the Network Zones to confirm that their IP address is not being blocked.\n3. The issue could also relate to Okta ThreatInsight temporarily blocking the IP after suspicious activity. If that\'s the case, the IP will automatically unblock after 24 hours.\n\nHelpful article: User Receives "403 Access Forbidden" Error When Logging In',
        "Troubleshooting",
        "Yes",
    ),
    (
        "Directory Integration / AD",
        'When importing Active Directory users to Okta, Okta no longer assigns the correct AD groups to the new Okta accounts. New Okta accounts only have the following group memberships: Everyone, Users, Domain Users. Old Okta accounts still have their correct AD group memberships. AD agents are current and do not show any connection or authentication errors. However, when I use the "Test Active Directory Credentials" function under Directory Integrations -> Integration -> Delegated Authentication it always fails with error message: "Active Directory authentication failed!"',
        "Since the test for delegated authentication is failing even though your AD agents appear healthy, this could point to a problem with the service account credentials or permissions used for the integration.\n\nConfirm whether the service account password or permissions in Active Directory were recently changed. If the credentials are outdated or the account lacks permission to read group memberships, that could cause both the \"Active Directory authentication failed\" message and the missing group assignments during imports.",
        "Troubleshooting",
        "No",
    ),
    (
        "Workflows / Entra",
        "Entra connector is not working in Workflows to list users from Entra in UAT. Body is not giving the user value as expected when matching checking the matching profiles in Entra.",
        "A few checks can help narrow this down:\n1. Ensure your Entra connector is properly authorized using OAuth 2.0. Sometimes expired or invalid tokens can cause incomplete responses.\n2. Try reauthorizing the Azure Active Directory connector in Workflows and test again.\n3. If a specific card (like \"Read User\" or \"List Users\") is failing, check which card and whether any error code or message appears in the flow run.",
        "Troubleshooting",
        "No",
    ),
    (
        "Access Gateway / OAG",
        'We are upgrading OAG Servers from version 2022.3.1 to 2025.08 and as dependency need to install the package "okta-mgmt-user-2023.9.1-64a0a16e6". However, we have been observing that post installation of okta-mgmt-user when server reboot is perform and attempting to login below error is occurred. Tried with password used before package installation as well as Okta Mgmt default password, none of it is accepted',
        "Based on what you described, it sounds similar to a known behavior after installing or syncing Access Gateway components when password resets are unexpectedly prompted.\n\nWith the new password restriction change in version 2025.3.1, when admins log in to the Management console for the first time, both the oag-mgmt and admin passwords are reset. After setup or a sync from the admin to a worker, the system may incorrectly prompt for a password change again.\n\nThe workaround is to edit the local auth module in the Admin UI and update the password manually. This is a one-time operation.\n\nHelpful article: Access Gateway Local Auth Module – OAG Admin UI Password Reset Prompt Post Sync",
        "Troubleshooting",
        "Yes",
    ),
    (
        "Provisioning / ServiceNow",
        'We have an issue with Provisioning for application: ServiceNow Test Provisioning from OKTA. Error message: FAILURE: Could not deserialize the cpc user string. Errors found while setting values to the app user. appUserId=null, errors=com.saasure.framework.validation.util.SimpleErrors: 1 errors Error in object \'appUser\': codes [invalidValueTypeForProperty.appUser,invalidValueTypeForProperty]; arguments [location]; default message [Unsupported data type value for given key]',
        "This issue usually occurs when Okta encounters an unsupported or unknown value for a field in ServiceNow, such as Department, Cost Center, or Location.\n\nHow to fix:\n1. In the Okta Admin Console, go to Applications.\n2. Select your ServiceNow app.\n3. Click Provisioning.\n4. In the left pane, select API Integration.\n5. Click Edit, then click Test API Credentials.\n6. When you see a message confirming successful authentication, click Save.\n7. Go back to Dashboard > Tasks.\n8. Find the failed tasks and click Retry Selected.\n\nIf that doesn't resolve it, refresh the ServiceNow application data:\n- Go to Applications > More > Refresh Application Data, then run the import again.",
        "Step-by-Step",
        "No",
    ),
    (
        "General / Org Management",
        "How can I request a new Org for my account?",
        "I don't have that specific information available right now, alternatively you can create a case here: https://support.okta.com/help/s/opencase",
        "Deflection",
        "Yes",
    ),
    (
        "General / Network",
        "How I can have the network option enabled in my Org",
        'Could you clarify what you mean by "network option"? Are you referring to enabling network zones so you can apply them in policies or API token restrictions?',
        "Clarification Needed",
        "No",
    ),
    (
        "General / Feature Enablement",
        "Help enabling a feature in my Okta",
        "Could you tell me which specific feature you want to enable in Okta?",
        "Clarification Needed",
        "No",
    ),
    (
        "Provisioning / Google",
        "google push profile failed",
        "Could you please share the exact error message shown for the failed Google Workspace profile push in your Okta Admin Console? This will help identify the specific cause and right fix.",
        "Clarification Needed",
        "No",
    ),
    (
        "Logging / Log Streaming",
        "Looking for assistance on log streaming",
        "Could you tell me a bit more about what you'd like to do with log streaming? For example, are you trying to set it up, edit an existing stream, or troubleshoot an issue?",
        "Clarification Needed",
        "No",
    ),
    (
        "Provisioning / Profile Push",
        "Unable to clear the profile push errors",
        "Could you tell me which application the profile push errors are appearing for, such as Workday, Office 365, or another app? That will help me give you the right steps to clear them.",
        "Clarification Needed",
        "No",
    ),
    (
        "Authentication / Credentials",
        "Application not accepting OKTA credentials",
        "Could you please tell me which specific application is not accepting Okta credentials? This will help me provide the right steps to resolve the issue.",
        "Clarification Needed",
        "No",
    ),
    (
        "User Lifecycle / Automation",
        "Please help to disable our user accounts with the last logon more than 90 days. If you can\'t do it on our behalf please advise the script and steps.",
        "You can handle this using Okta Automations to automatically disable user accounts that haven't logged in for more than 90 days. Here's how to set it up:\n\n1. In the Okta Admin Console, go to Workflow and select Automation.\n2. Click Add automation to create a new one.\n3. Under Conditions, set the following:\n   - Schedule: Choose how often it should run (for example, daily).\n   - Group membership: Select which user groups to target.\n   - Additional condition: Choose User Inactivity in Okta and set the duration to 90 days.\n4. Under Actions, select Change user lifecycle in Okta, and set the state to Deactivated.\n5. Save and activate the automation.",
        "Step-by-Step",
        "No",
    ),
    (
        "General / Email",
        "How to remove emails from the bounce list?",
        "I don't have that specific information available right now, alternatively you can create a case here: https://support.okta.com/help/s/opencase",
        "Deflection",
        "Yes",
    ),
    (
        "SAML / SSO",
        "Okta NameID During SAML Assertion Does not Reflect the Custom Value of the Okta Attribute.",
        "I don't have that specific information available right now, alternatively you can create a case here: https://support.okta.com/help/s/opencase",
        "Deflection",
        "Yes",
    ),
    (
        "Directory Integration / LDAP",
        "LDAPS interface denying login",
        "I don't have that specific information available right now, alternatively you can create a case here: https://support.okta.com/help/s/opencase",
        "Deflection",
        "Yes",
    ),
    (
        "Authentication / FastPass",
        "We have a handful of windows users who regularly get a failure on Okta Fastpass as the Okta Verify app can not parse the ZTA certificate from Crowdstrike which is integral to the process of verification. This is almost exclusively hitting windows devices and can often be solved by rebooting a machine, but this can happen outside of our IT helpdesk hours, which can be impactful and damaging to end users.",
        "I don't have that specific information available right now, alternatively you can create a case here: https://support.okta.com/help/s/opencase",
        "Deflection",
        "Yes",
    ),
    (
        "Authentication / IdP",
        "After deleting 2 IDP's all the settings of Authenticators and Authentication policies roles are missing",
        "Actions involving deletion can have unintended consequences. Could you tell me a bit more about what you're trying to achieve? For example, are you trying to restore the previous settings or recreate the authentication configuration after deleting the IdPs?",
        "Clarification Needed",
        "No",
    ),
]


def style_header(ws, num_cols):
    """Apply header styling to row 1."""
    for col in range(1, num_cols + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER_ALIGN
        cell.border = THIN_BORDER
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"


def auto_width(ws, min_width=12, max_width=55):
    """Auto-fit column widths based on content."""
    for col_cells in ws.columns:
        col_letter = get_column_letter(col_cells[0].column)
        length = max(len(str(c.value or "").split("\n")[0]) for c in col_cells)
        ws.column_dimensions[col_letter].width = min(max(length + 4, min_width), max_width)


# ── Sheet Builders ───────────────────────────────────────────────────────────

def build_agentforce_dataset(wb):
    """Sheet 1: Full Agentforce Kendra Q&A dataset with categorization."""
    ws = wb.active
    ws.title = "Agentforce Kendra Dataset"

    headers = [
        "ID", "Source", "Category", "User Query",
        "Expected Response", "Response Type",
        "Has Reference Links", "Difficulty",
        "Test Status", "Actual Response",
        "Pass / Fail", "Evaluator Score", "Notes",
    ]
    ws.append(headers)

    for idx, (cat, query, response, resp_type, has_links) in enumerate(AGENTFORCE_KENDRA_DATA, 1):
        # auto-assign difficulty
        if resp_type in ("Deflection", "Clarification Needed"):
            difficulty = "Easy"
        elif resp_type == "Detailed Guidance":
            difficulty = "Hard"
        elif resp_type == "Step-by-Step":
            difficulty = "Medium"
        else:
            difficulty = "Medium"

        ws.append([
            f"AK-{idx:03d}",
            "agentforce kendra",
            cat,
            query,
            response,
            resp_type,
            has_links,
            difficulty,
            "Not Tested",  # Test Status
            "",             # Actual Response
            "",             # Pass/Fail
            "",             # Evaluator Score
            "",             # Notes
        ])

    # Validations
    resp_type_dv = DataValidation(type="list", formula1='"Detailed Guidance,Step-by-Step,Troubleshooting,Informational,Deflection,Clarification Needed"')
    diff_dv = DataValidation(type="list", formula1='"Easy,Medium,Hard"')
    status_dv = DataValidation(type="list", formula1='"Not Tested,In Progress,Complete"')
    result_dv = DataValidation(type="list", formula1='"Pass,Fail,Partial,Not Tested"')
    yn_dv = DataValidation(type="list", formula1='"Yes,No"')

    for dv in [resp_type_dv, diff_dv, status_dv, result_dv, yn_dv]:
        ws.add_data_validation(dv)

    resp_type_dv.add("F2:F500")
    diff_dv.add("H2:H500")
    status_dv.add("I2:I500")
    result_dv.add("K2:K500")
    yn_dv.add("G2:G500")

    # Widen key columns
    ws.column_dimensions["D"].width = 60  # Query
    ws.column_dimensions["E"].width = 70  # Response

    style_header(ws, len(headers))
    auto_width(ws)
    # Override auto-width for long text columns
    ws.column_dimensions["D"].width = 60
    ws.column_dimensions["E"].width = 70


def build_document_inventory(wb):
    ws = wb.create_sheet("Document Inventory")

    headers = [
        "Doc ID", "Document Title", "Category", "Sub-Category",
        "Source System", "File Format", "S3 Path / URL",
        "Owner / Team", "Last Updated", "Version",
        "Kendra Index Status", "Content Summary",
        "Word Count (est.)", "Priority", "Notes",
    ]
    ws.append(headers)

    sample_data = [
        ["DOC-001", "AD Profile Source Removal Guide", "Directory Integration / AD",
         "AD Migration", "Okta Support KB", "HTML", "s3://kendra-docs/directory/ad-removal-guide.html",
         "Platform Eng", "2026-01-15", "1.0", "Indexed",
         "Best practices for removing AD as profile source in Okta Preview and Prod", "2500", "P1", ""],
        ["DOC-002", "Authentication Method Chain Setup", "Authentication / MFA",
         "MFA", "Okta Support KB", "HTML", "s3://kendra-docs/auth/method-chain.html",
         "Security Eng", "2026-02-01", "2.0", "Indexed",
         "Enabling 3rd factor authentication via Authentication Method Chain in OIE", "1800", "P1", ""],
        ["DOC-003", "AD Agent Installation Troubleshooting", "Directory Integration / AD",
         "AD Agent", "Okta Support KB", "HTML", "s3://kendra-docs/directory/ad-agent-install.html",
         "BT Support", "2025-12-10", "3.0", "Indexed",
         "Common AD Agent installation errors and fixes", "2200", "P1", ""],
        ["DOC-004", "Workday Connector Configuration", "Workflows / Workday",
         "Connectors", "Okta Support KB", "HTML", "s3://kendra-docs/workflows/workday-connector.html",
         "Platform Eng", "2025-11-20", "1.5", "Indexed",
         "Authorization domain and Token endpoint setup for Workday in Okta Workflows", "1500", "P2", ""],
        ["DOC-005", "ServiceNow Provisioning Guide", "Provisioning / ServiceNow",
         "Provisioning", "Okta Support KB", "HTML", "s3://kendra-docs/provisioning/servicenow.html",
         "IT Ops", "2026-01-05", "2.0", "Indexed",
         "ServiceNow provisioning troubleshooting including deserialization errors", "2000", "P1", ""],
        ["DOC-006", "Okta Custom Domain Configuration", "Custom Domain / SSO",
         "Custom Domain", "Okta Developer Docs", "HTML", "s3://kendra-docs/sso/custom-domain.html",
         "Platform Eng", "2026-02-10", "1.0", "Indexed",
         "Setting up custom domains for first-party cookies and SSO", "1800", "P2", ""],
        ["DOC-007", "Backup and Restore Okta Configuration", "Backup / Disaster Recovery",
         "DR", "Okta Support KB", "HTML", "s3://kendra-docs/admin/backup-restore.html",
         "InfoSec", "2025-10-15", "1.0", "Indexed",
         "Okta org backup limitations and API-based config export strategies", "1200", "P1", ""],
        ["DOC-008", "User Lifecycle Automation Guide", "User Lifecycle / Automation",
         "Automation", "Okta Support KB", "HTML", "s3://kendra-docs/lifecycle/automation.html",
         "IT Ops", "2026-01-20", "2.0", "Indexed",
         "Automating user deactivation based on inactivity using Okta Automations", "1600", "P2", ""],
        ["DOC-009", "Access Gateway (OAG) Upgrade Guide", "Access Gateway / OAG",
         "OAG", "Okta Support KB", "HTML", "s3://kendra-docs/oag/upgrade-guide.html",
         "Platform Eng", "2026-02-05", "1.0", "Pending",
         "OAG upgrade from 2022.x to 2025.x and password reset workarounds", "1400", "P2", ""],
        ["DOC-010", "Okta Org Setup Guide", "Org Setup",
         "Setup", "Okta Developer Docs", "HTML", "s3://kendra-docs/admin/org-setup.html",
         "BT Support", "2025-09-01", "4.0", "Indexed",
         "Step-by-step guide to setting up a new Okta org with app integration", "3000", "P1", ""],
    ]
    for row in sample_data:
        ws.append(row)

    cat_dv = DataValidation(type="list", formula1='"Directory Integration / AD,Authentication / MFA,Authentication / SSO,Authentication / FastPass,Authentication / IdP,Authentication / Credentials,Workflows / Workday,Workflows / Entra,Provisioning / ServiceNow,Provisioning / Import,Provisioning / Google,Provisioning / Profile Push,Custom Domain / SSO,SAML / SSO,Backup / Disaster Recovery,User Lifecycle / Automation,Access Gateway / OAG,SIEM / Logging,Logging / Log Streaming,Org Setup,General / Org Management,General / Network,General / Feature Enablement,General / Email,Directory Integration / LDAP,Other"')
    status_dv = DataValidation(type="list", formula1='"Not Started,Pending,Indexed,Re-index Needed,Excluded"')
    priority_dv = DataValidation(type="list", formula1='"P1,P2,P3,P4"')
    format_dv = DataValidation(type="list", formula1='"HTML,PDF,DOCX,TXT,MD,CSV,JSON,PPT"')

    ws.add_data_validation(cat_dv)
    ws.add_data_validation(status_dv)
    ws.add_data_validation(priority_dv)
    ws.add_data_validation(format_dv)

    cat_dv.add("C2:C500")
    status_dv.add("K2:K500")
    priority_dv.add("N2:N500")
    format_dv.add("F2:F500")

    style_header(ws, len(headers))
    auto_width(ws)


def build_faq_dataset(wb):
    """FAQ Dataset — auto-generated from the Agentforce Kendra Q&A data."""
    ws = wb.create_sheet("FAQ Dataset")

    headers = [
        "FAQ ID", "Category", "Question", "Answer",
        "Response Type", "Has Reference Links",
        "Keywords / Tags", "Confidence Target",
        "Status", "Last Reviewed", "Notes",
    ]
    ws.append(headers)

    # Generate from real dataset
    for idx, (cat, query, response, resp_type, has_links) in enumerate(AGENTFORCE_KENDRA_DATA, 1):
        # Auto-generate keywords from category
        keywords = ", ".join(
            w.lower() for w in cat.replace("/", ",").replace(" ", ",").split(",")
            if w.strip() and len(w.strip()) > 2
        )
        # Set confidence based on response type
        if resp_type in ("Detailed Guidance", "Step-by-Step"):
            confidence = "HIGH"
        elif resp_type in ("Troubleshooting", "Informational"):
            confidence = "MEDIUM"
        else:
            confidence = "LOW"

        ws.append([
            f"FAQ-{idx:03d}",
            cat,
            query,
            response,
            resp_type,
            has_links,
            keywords,
            confidence,
            "Active",
            "2026-02-19",
            "",
        ])

    status_dv = DataValidation(type="list", formula1='"Draft,In Review,Active,Deprecated,Archived"')
    conf_dv = DataValidation(type="list", formula1='"HIGH,MEDIUM,LOW"')
    ws.add_data_validation(status_dv)
    ws.add_data_validation(conf_dv)
    status_dv.add("I2:I500")
    conf_dv.add("H2:H500")

    ws.column_dimensions["C"].width = 60
    ws.column_dimensions["D"].width = 70

    style_header(ws, len(headers))
    auto_width(ws)
    ws.column_dimensions["C"].width = 60
    ws.column_dimensions["D"].width = 70


def build_test_queries(wb):
    """Test Queries — auto-generated from the Agentforce Kendra Q&A data with pass criteria."""
    ws = wb.create_sheet("Test Queries")

    headers = [
        "Query ID", "Test Category", "Query Text",
        "Expected Answer (Summary)", "Response Type",
        "Difficulty", "Query Type",
        "Pass Criteria", "Actual Response", "Pass / Fail",
        "Latency (s)", "Confidence Score", "Run Date", "Notes",
    ]
    ws.append(headers)

    for idx, (cat, query, response, resp_type, has_links) in enumerate(AGENTFORCE_KENDRA_DATA, 1):
        # Auto-generate pass criteria
        if resp_type == "Deflection":
            query_type = "Boundary"
            pass_criteria = "Must indicate info is not available; provide support case link"
        elif resp_type == "Clarification Needed":
            query_type = "Ambiguous"
            pass_criteria = "Must ask clarifying follow-up question before answering"
        elif resp_type == "Step-by-Step":
            query_type = "Procedural"
            pass_criteria = "Must provide numbered steps matching expected procedure"
        elif resp_type == "Detailed Guidance":
            query_type = "Summarization"
            pass_criteria = "Must cover key points; reference helpful articles"
        elif resp_type == "Troubleshooting":
            query_type = "Factual"
            pass_criteria = "Must identify likely cause and provide actionable troubleshooting steps"
        else:
            query_type = "Factual"
            pass_criteria = "Must provide accurate information matching expected response"

        if resp_type in ("Deflection", "Clarification Needed"):
            difficulty = "Easy"
        elif resp_type == "Detailed Guidance":
            difficulty = "Hard"
        else:
            difficulty = "Medium"

        # Truncate expected response for summary
        summary = response[:200] + "..." if len(response) > 200 else response

        ws.append([
            f"TQ-{idx:03d}",
            cat,
            query,
            summary,
            resp_type,
            difficulty,
            query_type,
            pass_criteria,
            "",  # Actual Response
            "",  # Pass/Fail
            "",  # Latency
            "",  # Confidence
            "",  # Run Date
            "",  # Notes
        ])

    diff_dv = DataValidation(type="list", formula1='"Easy,Medium,Hard"')
    type_dv = DataValidation(type="list", formula1='"Factual,Summarization,Procedural,Comparison,Boundary,Adversarial,Ambiguous,Multi-hop"')
    result_dv = DataValidation(type="list", formula1='"Pass,Fail,Partial,Not Tested"')
    ws.add_data_validation(diff_dv)
    ws.add_data_validation(type_dv)
    ws.add_data_validation(result_dv)
    diff_dv.add("F2:F500")
    type_dv.add("G2:G500")
    result_dv.add("J2:J500")

    ws.column_dimensions["C"].width = 60
    ws.column_dimensions["D"].width = 55

    style_header(ws, len(headers))
    auto_width(ws)
    ws.column_dimensions["C"].width = 60
    ws.column_dimensions["D"].width = 55


def build_metadata_schema(wb):
    ws = wb.create_sheet("Metadata Schema")

    headers = [
        "Attribute Name", "Display Name", "Type",
        "Searchable", "Facetable", "Displayable", "Sortable",
        "Allowed Values", "Description", "Example",
    ]
    ws.append(headers)

    sample_data = [
        ["_category", "Category", "STRING_VALUE", "Yes", "Yes", "Yes", "Yes",
         "Directory Integration / AD, Authentication / MFA, Provisioning, Workflows, etc.",
         "Primary topic category of the document", "Directory Integration / AD"],
        ["_sub_category", "Sub-Category", "STRING_VALUE", "Yes", "Yes", "Yes", "No",
         "AD Agent, MFA, SSO, SAML, FastPass, Workday, ServiceNow, etc.",
         "More specific topic within the category", "AD Agent"],
        ["_response_type", "Response Type", "STRING_VALUE", "Yes", "Yes", "Yes", "Yes",
         "Detailed Guidance, Step-by-Step, Troubleshooting, Informational, Deflection, Clarification Needed",
         "Type of response the agent should provide", "Troubleshooting"],
        ["_source_system", "Source System", "STRING_VALUE", "Yes", "Yes", "Yes", "Yes",
         "Okta Support KB, Okta Developer Docs, Confluence, ServiceNow",
         "Where the document originates", "Okta Support KB"],
        ["_has_reference_links", "Has Links", "STRING_VALUE", "No", "Yes", "Yes", "No",
         "Yes, No",
         "Whether the response includes support article links", "Yes"],
        ["_owner_team", "Owner Team", "STRING_VALUE", "Yes", "Yes", "Yes", "No",
         "BT Support, InfoSec, Platform Eng, IT Ops, Security Eng",
         "Team responsible for the document", "BT Support"],
        ["_doc_version", "Version", "STRING_VALUE", "No", "No", "Yes", "Yes",
         "", "Document version number", "2.1"],
        ["_last_updated", "Last Updated", "DATE_VALUE", "No", "Yes", "Yes", "Yes",
         "", "Date document was last modified", "2026-02-19"],
        ["_priority", "Priority", "STRING_VALUE", "No", "Yes", "Yes", "Yes",
         "P1, P2, P3, P4",
         "Indexing priority for the document", "P1"],
        ["_difficulty", "Difficulty", "STRING_VALUE", "No", "Yes", "Yes", "Yes",
         "Easy, Medium, Hard",
         "Query difficulty level for test planning", "Medium"],
    ]
    for row in sample_data:
        ws.append(row)

    type_dv = DataValidation(type="list", formula1='"STRING_VALUE,STRING_LIST_VALUE,LONG_VALUE,DATE_VALUE"')
    yn_dv = DataValidation(type="list", formula1='"Yes,No"')
    ws.add_data_validation(type_dv)
    ws.add_data_validation(yn_dv)
    type_dv.add("C2:C100")
    for col_range in ["D2:D100", "E2:E100", "F2:F100", "G2:G100"]:
        yn_dv.add(col_range)

    style_header(ws, len(headers))
    auto_width(ws)


def build_data_sources(wb):
    ws = wb.create_sheet("Data Sources")

    headers = [
        "Source ID", "Source Name", "Source Type",
        "Connection Config", "S3 Bucket / URL",
        "Sync Schedule", "Document Count (est.)",
        "Status", "Last Sync", "Owner", "Notes",
    ]
    ws.append(headers)

    sample_data = [
        ["DS-001", "Okta Support Knowledge Base", "Web Crawler",
         "web-crawler-v2", "https://support.okta.com/help/s/",
         "Daily 2:00 AM UTC", "200+", "Active", "2026-02-18", "BT Support",
         "Primary source for Agentforce Kendra responses"],
        ["DS-002", "Okta Developer Documentation", "Web Crawler",
         "web-crawler-v2", "https://developer.okta.com/docs/",
         "Weekly Sunday 3:00 AM UTC", "150+", "Active", "2026-02-16", "Platform Eng",
         "Org setup, API, SDK guides"],
        ["DS-003", "S3 Document Bucket", "S3",
         "s3-connector", "s3://okta-kendra-documents/",
         "Every 6 hours", "75", "Active", "2026-02-18", "Platform Eng",
         "Curated PDF/DOCX uploads from internal teams"],
        ["DS-004", "Agentforce Kendra FAQ Index", "Custom / FAQ",
         "faq-csv-upload", "s3://okta-kendra-faq/agentforce-faq.csv",
         "On-demand", "30", "Active", "2026-02-19", "SDET Team",
         "Generated from FAQ Dataset sheet — 30 Q&A pairs"],
        ["DS-005", "Internal Confluence KB", "Confluence",
         "confluence-connector-v2", "https://okta.atlassian.net/wiki/spaces/BT",
         "Daily 4:00 AM UTC", "100", "Planned", "", "BT Support",
         "Phase 2 — internal troubleshooting guides"],
        ["DS-006", "ServiceNow KB Articles", "ServiceNow",
         "servicenow-connector", "https://okta.service-now.com/kb",
         "Daily 4:00 AM UTC", "200", "Planned", "", "IT Ops",
         "Phase 3 — incident resolution articles"],
    ]
    for row in sample_data:
        ws.append(row)

    status_dv = DataValidation(type="list", formula1='"Active,Planned,Paused,Error,Deprecated"')
    ws.add_data_validation(status_dv)
    status_dv.add("H2:H100")

    style_header(ws, len(headers))
    auto_width(ws)


def build_coverage_matrix(wb):
    """Coverage Matrix — auto-calculated from the real Agentforce Kendra dataset."""
    ws = wb.create_sheet("Coverage Matrix")

    headers = [
        "Topic / Category", "Sub-Topics Covered",
        "# Dataset Entries", "# Detailed Responses", "# Deflections",
        "Coverage Level", "Gap Description",
        "Action Required", "Owner", "Target Date", "Status",
    ]
    ws.append(headers)

    # Calculate from real data
    from collections import Counter, defaultdict
    cat_counter = Counter()
    detailed_counter = Counter()
    deflection_counter = Counter()
    cat_group = defaultdict(set)
    for (cat, query, response, resp_type, has_links) in AGENTFORCE_KENDRA_DATA:
        top_cat = cat.split("/")[0].strip()
        cat_counter[top_cat] += 1
        cat_group[top_cat].add(cat)
        if resp_type in ("Detailed Guidance", "Step-by-Step", "Troubleshooting", "Informational"):
            detailed_counter[top_cat] += 1
        elif resp_type == "Deflection":
            deflection_counter[top_cat] += 1

    coverage_data = [
        ("Directory Integration", "AD removal, AD Agent install, AD sync issues, AD group imports, AD import monitoring, LDAP",
         "", "Need more LDAP, Azure AD/Entra content", "Add LDAP troubleshooting and Entra sync guides",
         "Platform Eng", "2026-03-15", "In Progress"),
        ("Authentication", "MFA method chain, SSO 403 errors, FastPass/Crowdstrike, IdP deletion, Credentials",
         "", "FastPass + Crowdstrike ZTA is a deflection — no content", "Create FastPass/ZTA troubleshooting guide",
         "Security Eng", "2026-03-01", "Not Started"),
        ("Workflows", "Workday connector, Entra connector",
         "", "Only 2 entries — need more workflow connector coverage", "Add Slack, Jira, Google connectors",
         "Platform Eng", "2026-04-01", "Not Started"),
        ("Provisioning", "ServiceNow errors, Import users, Google push, Profile push",
         "", "Google push and profile push are clarification-only", "Add detailed Google Workspace provisioning guide",
         "IT Ops", "2026-03-15", "Not Started"),
        ("General", "Org requests, Network options, Feature enablement, Email bounce list",
         "", "Most are deflections or clarifications — low content", "Create FAQ content for common general queries",
         "BT Support", "2026-04-01", "Not Started"),
        ("Custom Domain", "Third-party cookies, Same-domain SSO",
         "", "—", "None — good coverage",
         "Platform Eng", "", "Complete"),
        ("SIEM", "policy.rule.update event troubleshooting",
         "", "Only 1 entry — need more SIEM event types", "Add guides for common SIEM event types",
         "Security Eng", "2026-04-01", "Not Started"),
        ("Backup", "Configuration recovery, Okta org backup",
         "", "—", "None — good coverage",
         "InfoSec", "", "Complete"),
        ("Access Gateway", "OAG upgrade, password reset after install",
         "", "Only 1 entry", "Add OAG migration and HA setup guides",
         "Platform Eng", "2026-04-15", "Not Started"),
        ("User Lifecycle", "90-day inactivity automation",
         "", "—", "None — good coverage",
         "IT Ops", "", "Complete"),
        ("Org Setup", "New org setup, trusted origins",
         "", "—", "None — good coverage",
         "BT Support", "", "Complete"),
        ("Logging", "Log streaming",
         "", "Only clarification — no detailed guide", "Add log streaming setup guide",
         "Security Eng", "2026-03-15", "Not Started"),
        ("SAML", "NameID custom value",
         "", "Deflection — no content", "Add SAML assertion troubleshooting guide",
         "Platform Eng", "2026-04-01", "Not Started"),
    ]

    for row_data in coverage_data:
        top_cat = row_data[0]
        total = cat_counter.get(top_cat, 0)
        detailed = detailed_counter.get(top_cat, 0)
        deflections = deflection_counter.get(top_cat, 0)

        # Auto-determine coverage level
        if total == 0:
            level = "None"
        elif detailed >= 3:
            level = "Excellent"
        elif detailed >= 2:
            level = "Good"
        elif detailed >= 1:
            level = "Partial"
        else:
            level = "Low"

        ws.append([
            row_data[0],  # Topic
            row_data[1],  # Sub-Topics
            str(total),
            str(detailed),
            str(deflections),
            level,
            row_data[3],  # Gap
            row_data[4],  # Action
            row_data[5],  # Owner
            row_data[6],  # Target Date
            row_data[7],  # Status
        ])

    cov_dv = DataValidation(type="list", formula1='"Excellent,Good,Partial,Low,None"')
    stat_dv = DataValidation(type="list", formula1='"Not Started,In Progress,In Review,Complete"')
    ws.add_data_validation(cov_dv)
    ws.add_data_validation(stat_dv)
    cov_dv.add("F2:F100")
    stat_dv.add("K2:K100")

    style_header(ws, len(headers))
    auto_width(ws)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    wb = Workbook()

    build_agentforce_dataset(wb)
    build_document_inventory(wb)
    build_faq_dataset(wb)
    build_test_queries(wb)
    build_metadata_schema(wb)
    build_data_sources(wb)
    build_coverage_matrix(wb)

    # Apply border + wrap to all data cells in every sheet
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=ws.max_column):
            for cell in row:
                cell.border = THIN_BORDER
                cell.alignment = WRAP_ALIGN

    output_dir = os.path.join(os.path.dirname(__file__), "..", "tdi_ai_testing", "data")
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "agentforce_kendra_dataset_planner.xlsx")

    wb.save(output_path)
    print(f"✅ Excel file created: {os.path.abspath(output_path)}")
    print(f"\nSheets:")
    for ws in wb.worksheets:
        print(f"  📄 {ws.title} — {ws.max_row - 1} sample rows, {ws.max_column} columns")


if __name__ == "__main__":
    main()
