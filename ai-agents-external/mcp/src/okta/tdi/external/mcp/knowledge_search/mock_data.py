"""
Mock data for Knowledge Search MCP server.

Topic-keyed article pools for E2E testing without AWS infrastructure.
"""

import random
from typing import Any, Dict, List


# Topic-specific article pools
MOCK_ARTICLES: Dict[str, List[Dict[str, Any]]] = {
    "mfa": [
        {"content": "To reset MFA for a user in Okta, navigate to Directory > People, select the user, click 'More Actions' and choose 'Reset Multifactor'. The user will be prompted to re-enroll on their next sign-in. Ensure you have Super Admin or Org Admin privileges before attempting this action.", "url": "https://help.okta.com/en-us/content/topics/security/mfa-reset.htm"},
        {"content": "Okta supports multiple MFA factor types: Okta Verify (push + TOTP), SMS, Voice Call, Email, WebAuthn/FIDO2, Google Authenticator, and YubiKey. Admins can configure which factors are required vs. optional in Security > Multifactor. Users can self-service enroll via the Okta dashboard under Settings > Extra Verification.", "url": "https://help.okta.com/en-us/content/topics/security/mfa-enrollment.htm"},
        {"content": "For bulk MFA reset across multiple users, use the Okta Users API: POST /api/v1/users/{userId}/lifecycle/reset_factors. This revokes all enrolled factors. Rate limit is 600 requests per minute. Consider using pagination with the List Users API to iterate over a large user base.", "url": "https://developer.okta.com/docs/reference/api/users/#reset-factors"},
        {"content": "If a user has lost their phone and cannot complete MFA, an admin can temporarily add a bypass code. Navigate to the user's profile, click 'More Actions' > 'Generate Recovery Codes'. Each code is single-use. Alternatively, set up a temporary phone number for SMS/Voice factor.", "url": "https://help.okta.com/en-us/content/topics/security/mfa-bypass.htm"},
        {"content": "Okta Verify FastPass enables passwordless authentication using device-bound biometrics. When users report issues with FastPass, verify their device is registered in Okta Devices. Common resolution: remove and re-register the device, then re-enroll Okta Verify.", "url": "https://help.okta.com/en-us/content/topics/security/fastpass-troubleshoot.htm"},
    ],
    "sso": [
        {"content": "To configure SAML 2.0 SSO for a custom application, go to Applications > Add Application > Create New App. Select SAML 2.0, enter the Single Sign-On URL and Audience URI from your service provider, and download the Okta metadata XML to configure on the SP side.", "url": "https://help.okta.com/en-us/content/topics/apps/apps-saml.htm"},
        {"content": "For OIDC/OAuth 2.0 SSO, create an OpenID Connect app in Okta. The Authorization Server issues tokens using the authorization_code or implicit flow. Configure redirect URIs, grant types, and scopes. Use /.well-known/openid-configuration for discovery.", "url": "https://developer.okta.com/docs/guides/implement-auth-code/overview/"},
        {"content": "Common SSO troubleshooting: (1) SAML assertion mismatch — verify the ACS URL matches exactly. (2) Clock skew — ensure system clocks are synced via NTP. (3) Certificate expiry — rotate the SP certificate before it expires. Check System Log > Events for detailed SAML error codes.", "url": "https://help.okta.com/en-us/content/topics/apps/apps-saml-troubleshoot.htm"},
        {"content": "Okta Secure Web Authentication (SWA) allows SSO for apps that don't support SAML or OIDC. Okta fills in credentials via a browser plugin. To set up: Applications > Add App > search for the app or create a custom SWA integration.", "url": "https://help.okta.com/en-us/content/topics/apps/apps-swa.htm"},
    ],
    "password": [
        {"content": "Okta password policies are configured under Security > Authentication > Password. You can set minimum length (recommended: 12+), complexity requirements, lockout thresholds, and password history. Different policies can target different groups.", "url": "https://help.okta.com/en-us/content/topics/security/password-policy.htm"},
        {"content": "Users can self-service reset passwords via the Okta sign-in page ('Need help signing in?' > 'Forgot password?'). Admins can force a password reset via Directory > People > user > 'Reset Password'. The user receives an email with a reset link valid for the configured token lifetime.", "url": "https://help.okta.com/en-us/content/topics/security/password-reset.htm"},
        {"content": "For programmatic password reset, use the Users API: POST /api/v1/users/{userId}/credentials/forgot_password. Optionally use ?sendEmail=false to handle the reset flow in your own UI. The returned resetPasswordUrl token expires per the org's token policy.", "url": "https://developer.okta.com/docs/reference/api/users/#forgot-password"},
        {"content": "Okta supports delegated authentication where passwords are validated against Active Directory or LDAP. When using AD delegation, password changes in Okta are synced back to AD via the Okta AD Agent. Ensure the agent has write permissions to the AD domain.", "url": "https://help.okta.com/en-us/content/topics/directory/ad-agent-password.htm"},
    ],
    "provisioning": [
        {"content": "SCIM (System for Cross-domain Identity Management) provisioning in Okta automates user lifecycle management. Go to Applications > your app > Provisioning > Configure API Integration. Enable Create Users, Update User Attributes, and Deactivate Users. Map Okta profile attributes to the app's SCIM schema.", "url": "https://help.okta.com/en-us/content/topics/provisioning/provisioning-scim.htm"},
        {"content": "Okta Lifecycle Management (LCM) automates joiner/mover/leaver workflows. Configure provisioning rules in Directory > Profile Editor to map attributes. Use Group Push to sync Okta groups to downstream apps. Monitor provisioning events in Reports > System Log.", "url": "https://help.okta.com/en-us/content/topics/provisioning/provisioning-overview.htm"},
        {"content": "For HR-driven provisioning, integrate Okta with Workday, BambooHR, or another HR source. Okta imports user profiles and maps them to Universal Directory attributes. Changes in the HR system (new hire, manager change, termination) automatically trigger Okta provisioning actions.", "url": "https://help.okta.com/en-us/content/topics/provisioning/provisioning-hr.htm"},
    ],
    "api": [
        {"content": "Okta API tokens are created in Security > API > Tokens. Tokens inherit the permissions of the admin who creates them. Best practice: create a service account with only the required admin roles, generate the token from that account, and rotate tokens regularly. Rate limits: 600 req/min for most endpoints.", "url": "https://developer.okta.com/docs/guides/create-an-api-token/overview/"},
        {"content": "The Okta OAuth 2.0 Authorization Server supports custom scopes and claims. Configure at Security > API > Authorization Servers. Add custom claims based on user profile attributes or group membership. Use the /token endpoint with client_credentials grant for machine-to-machine access.", "url": "https://developer.okta.com/docs/guides/customize-authz-server/overview/"},
        {"content": "To handle Okta API rate limiting: check X-Rate-Limit-Remaining and X-Rate-Limit-Reset headers. Implement exponential backoff with jitter. For high-throughput operations, use the /api/v1/users?limit=200 pagination parameter instead of fetching users one at a time.", "url": "https://developer.okta.com/docs/reference/rate-limits/"},
    ],
    "directory": [
        {"content": "Okta Active Directory (AD) integration syncs users and groups from on-premises AD to Okta Universal Directory. Install the Okta AD Agent on a domain-joined Windows server. The agent communicates outbound over HTTPS (port 443), no inbound firewall rules needed.", "url": "https://help.okta.com/en-us/content/topics/directory/ad-agent-install.htm"},
        {"content": "Okta LDAP Interface allows legacy applications that only support LDAP to authenticate against Okta. Enable it under Directory > Directory Integrations > LDAP Interface. Apps connect to Okta's LDAP endpoint (ldaps://your-org.ldap.okta.com:636) using the user's Okta credentials.", "url": "https://help.okta.com/en-us/content/topics/directory/ldap-interface.htm"},
        {"content": "Universal Directory in Okta provides a single view of all users and groups, sourced from AD, LDAP, HR systems, or direct creation. Profile mappings (Directory > Profile Editor) control how attributes flow between sources. Mastering rules determine which source of truth wins for each attribute.", "url": "https://help.okta.com/en-us/content/topics/directory/universal-directory.htm"},
    ],
}

# Catch-all articles for queries that don't match any specific topic
MOCK_GENERAL: List[Dict[str, Any]] = [
    {"content": "Okta is an enterprise identity platform providing SSO, MFA, lifecycle management, and API access management. The admin console at yourorg-admin.okta.com is the central management interface. Key areas: Dashboard, Directory, Applications, Security, and Reports.", "url": "https://help.okta.com/en-us/content/topics/getting-started/overview.htm"},
    {"content": "Okta System Log captures all authentication events, admin actions, and provisioning operations. Access via Reports > System Log. Use the filter bar to search by event type (e.g. user.authentication.sso), actor, target, or time range. Logs are retained for 90 days (standard) or 365 days (with premium).", "url": "https://help.okta.com/en-us/content/topics/reports/system-log.htm"},
    {"content": "Okta Workflows (formerly Azuqua) provides a no-code automation platform for identity processes. Build flows that trigger on Okta events (user created, group membership changed, etc.) and connect to 80+ pre-built connectors (Slack, Jira, ServiceNow, etc.). Access via Workflow > Flows.", "url": "https://help.okta.com/en-us/content/topics/workflows/workflows-main.htm"},
    {"content": "The Okta Browser Plugin enables SWA (Secure Web Authentication) for apps that don't support SAML or OIDC. Install from chrome.google.com/webstore or deploy via MDM. The plugin also enhances the Okta dashboard experience with credential auto-fill.", "url": "https://help.okta.com/en-us/content/topics/apps/browser-plugin.htm"},
    {"content": "Okta ThreatInsight analyzes authentication traffic across the Okta network to detect credential-based attacks. Enable under Security > General > Okta ThreatInsight. When a suspicious IP is detected, Okta can block or challenge the request before evaluating credentials.", "url": "https://help.okta.com/en-us/content/topics/security/threat-insight.htm"},
    {"content": "For Okta org-to-org integration, use Okta Org2Org to federate identities between a hub org and spoke orgs. This enables centralized identity governance across business units or M&A integrations. Configure via Applications > Add App > 'Okta Org2Org'.", "url": "https://help.okta.com/en-us/content/topics/apps/apps-org2org.htm"},
]



def get_mock_results(query: str, top_k: int) -> List[Dict[str, Any]]:
    """
    Return mock results matched by keyword, shuffled for variety.

    Args:
        query: Search query string
        top_k: Number of results to return

    Returns:
        List of mock result dicts with rank, score, content, url, metadata
    """
    query_lower = query.lower()

    # Find all matching topic pools based on keywords in the query
    matched_articles: List[Dict[str, Any]] = []
    for keyword, articles in MOCK_ARTICLES.items():
        if keyword in query_lower:
            # Add metadata to articles based on keyword/topic
            for article in articles:
                enriched = article.copy()
                # Add basic metadata (in real implementation, this would come from data source)
                enriched["metadata"] = {
                    "source": "mock",
                    "category": "security" if keyword in ["mfa", "password"] else ("sso" if keyword == "sso" else "provisioning" if keyword == "provisioning" else "api" if keyword == "api" else "directory"),
                    "subcategory": keyword,
                    "visibility": "public",
                    "doc_type": "help_article",
                    "audience": ["admin", "end_user"] if keyword in ["mfa", "password"] else ["admin"] if keyword in ["sso", "provisioning", "directory"] else ["developer"],
                    "has_code_samples": keyword == "api",
                    "difficulty_level": "beginner" if keyword in ["mfa", "password"] else "intermediate",
                }
                matched_articles.append(enriched)

    # Fall back to general articles if no keyword matched
    if not matched_articles:
        for article in MOCK_GENERAL:
            enriched = article.copy()
            enriched["metadata"] = {
                "source": "mock",
                "category": "admin",
                "visibility": "public",
                "doc_type": "help_article",
                "audience": ["admin", "end_user"],
            }
            matched_articles.append(enriched)

    # Shuffle to vary results across calls, then take top_k
    random.shuffle(matched_articles)
    selected = matched_articles[:top_k]

    results = []
    for rank, article in enumerate(selected, start=1):
        results.append({
            "rank": rank,
            "score": round(random.uniform(0.65, 0.98), 4),
            "source_url": article["url"],
            "content": article["content"],
            "metadata": article.get("metadata", {}),
        })

    return results
