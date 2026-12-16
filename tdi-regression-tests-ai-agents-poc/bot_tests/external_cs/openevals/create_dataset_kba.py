"""Create (or update) the LangSmith dataset used for evaluation.

Run this once before your first eval, or whenever you want to refresh examples:

    uv run python bot_tests/external_cs/openevals/create_dataset_kba.py
"""

from langsmith import Client

DATASET_NAME = "Mock Questions from Public Okta Product KBA Evaluation Dataset"
DATASET_DESCRIPTION = "Question-answer pairs sourced from Okta Public Knowledge Base articles, covering VPN, SSO, MFA, Phishing Awareness, Endpoint Security, Zero Trust, Ransomware Protection, Incident Response, Password Management, and Data Encryption."

EXAMPLES = [
    {
        "inputs": {
            "question": "I need help with VPN. I am having an issue described in the article 'Okta RADIUS Login Is Not Prompting User to Select Which MFA Factor to Use'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """In the event that the user has enrolled in more than one MFA (for example, Okta Verify and YubiKey), there is no need for the user to specify which they are using – their entered code will be processed by each handler until it is validated successfully.

Reference: Okta RADIUS Login Is Not Prompting User to Select Which MFA Factor to Use. More info: https://support.okta.com/help/s/article/Okta-RADIUS-login-is-not-prompting-user-to-select-which-MFA-factor-to-use"""
        },
    },
    {
        "inputs": {
            "question": "I need help with VPN. I am having an issue described in the article 'Okta RADIUS Authentication Failure Despite Correct Credentials'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Remove the special characters from the RADIUS secret by following these steps:  
 Navigate to the Okta Admin Console &gt; Applications &gt; Applications . Search for the   configured RADIUS Application ,  then click it. Go to the  Sign On tab, and in the Settings section, click on Edit . Reenter the Secret key , ensure no special characters are added, and press Save . 
   
 Restart the RADIUS service on the RADIUS server to confirm that the secret is updated on the backend. 
   
 NOTE: 
 
 Please ensure the RADIUS Secret Key is updated in the application that uses it. The Secret Key can be up to 16 characters long. Please make sure that the RADIUS Service on the server is restarted, especially if AWS is used.

Reference: Okta RADIUS Authentication Failure Despite Correct Credentials. More info: https://support.okta.com/help/s/article/RADIUS-authentication-fails-with-invalid-creds-even-though-correct-credentials-are-specified"""
        },
    },
    {
        "inputs": {
            "question": "I need help with VPN. I am having an issue described in the article 'Create a CA-Signed Certificate for Okta Palo Alto Networks SAML Applications'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Please follow the steps detailed at the following Palo Alto link to create a CA-signed certificate: Steps to configure CA-issued certificate and enable Validate Identity Provider Certificate on PAN-OS .   
 NOTE: Okta has created a script that performs the steps outlined in the above link.  The script can be found on this  GitHub page. Please note that the CSR still needs to be signed by a certificate authority; the script cannot automate this operation. 
   
 Related References 
 Configure a Certificate Authority

Reference: Create a CA-Signed Certificate for Okta Palo Alto Networks SAML Applications. More info: https://support.okta.com/help/s/article/How-to-create-a-CA-signed-certificate-for-Palo-Alto-Networks-SAML-Applications"""
        },
    },
    {
        "inputs": {
            "question": "I need help with VPN. I am having an issue described in the article 'How Does \"Accept password and security token in the same login request\" Work for Okta MFA RADIUS Authentication'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """The setting can be enabled by going to the designated RADIUS app in Okta from under the  Sign On  tab of the app. 
 Scroll down to  Authentication  and select the  Accept password and security token in the same login request option . The factors supported by this setting are SMS, Push, Call, Email, and Okta Verify token code. Regarding which factor is used, the user will have to &quot;Log In&quot; two times for SMS, Email, and Okta Verify token code. The first time to request a factor and the second time to enter the factor code received. There are two scenarios now:
 If only one factor is enabled:
 
 The user must enter their Username and Password and log in; 
 
 If Call or Push is the enabled factor, the user will authenticate via the Mobile device and will be logged in. If SMS / Email or Okta Verify token code is used, follow the next step; 
 
 The user must enter their Username and Password again, but this time, they must add a comma to the end of their password, followed by the code received via SMS / Email or Okta Verify. 
 
 If multiple factors are enabled (SMS, Email, Okta Verify, etc.):
 
 The user must enter their Username and Password followed by the comma and the factor required to use; 
 
 If Call or Push is the enabled factor, the user will authenticate via the Mobile device and will be logged in. If SMS / Email or Okta Verify token code is used, follow the next step; 
 
 The user must enter their Username and Password comma and the code received. 
 
 
 
 Examples: 
 Scenario A 
 
 The user enters the following: 
 
 Username:  test@test.com 
 
 Password: Password1 
 
 Factor code received: 0000 
 
 
 The user enters again: 
 
 Username:  test@test.com 
 
 Password: Password1,0000 
 
 
 Scenario B 
 
 User enters: 
 
 Username:  test@test.com 
 
 Password: Password1,sms 
 
 Factor code received: 0000 
 
 
 The user enters again: 
 
 Username:  test@test.com 
 
 Password: Password1,0000 
 
 
 Related References  
 
 How to Test if Okta RADIUS Agent / RADIUS Application is Working Properly with NTRadPing

Reference: How Does "Accept password and security token in the same login request" Work for Okta MFA RADIUS Authentication. More info: https://support.okta.com/help/s/article/How-does-Accept-password-and-security-token-in-the-same-login-request-work-for-Okta-MFA-RADIUS-authentication"""
        },
    },
    {
        "inputs": {
            "question": "I need help with VPN. I am having an issue described in the article 'Okta Verify with Push not Working when using Network Policy Server (NPS) with Cisco ASA VPN'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Increasing the timeout response in the NPS Server (RADIUS Authentication):  
 
 Go to the Start Menu and click on  Administrative Tools . 
 
 Go to  Network Policy Server  (NPS). 
 
 Expand  RADIUS Clients and Servers . 
 
 Highlight  Remote RADIUS Server Groups , right-click &gt;  New . 
 
 Name the group, then click  Add to add a RADIUS server. 
 
 Type in the Address of the RADIUS agent. 
 
 Click on the  Authentication/Accounting  tab to configure the RADIUS Server options. 
 
 Type in the Shared Secret that has been configured in the RADIUS Agent. 
 
 Click on the  Load Balancing  tab to configure the RADIUS timeout. 
 
 Under  Advanced Settings , set the  Number of seconds without response before request is considered dropped  from the default of 3 to a higher value (20 seconds or higher is recommended), and click  OK . 
 
   
 Related References 
 Integrate your existing Network Policy Server (NPS) infrastructure with Azure AD Multi-Factor Authentication

Reference: Okta Verify with Push not Working when using Network Policy Server (NPS) with Cisco ASA VPN. More info: https://support.okta.com/help/s/article/Okta-Verify-with-Push-not-working-when-using-Network-Policy-Server-NPS-with-Cisco-ASA-VPN"""
        },
    },
    {
        "inputs": {
            "question": "I need help with SSO. I am having an issue described in the article 'Add More Than 20 Identity Providers to an Okta Global Session Policy Rule'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How are more than 20 Identity Providers added to a Global Session Policy rule? 
 Perform the following steps to locate and select an Identity Provider that is not on the initial list. 
 Navigate to the Okta Admin Console . Go to Security &gt; Global Session Policy . Select an existing policy and edit or create a rule. Locate the Identity Providers section. Enter the specific name or a partial character string of the Identity Provider in the search field. 
 Okta populates the list with the relevant results matching the search query. The following examples illustrate how the search functionality filters Identity Provider (IdP) results in an environment with 22 providers named  IDP1 through IDP22 . 
 Searching for IDP displays only the first 20 created providers. Searching for 3 displays IDP3 and IDP13 . Searching for IDP2 displays IDP2 , IDP20 , IDP21 , and IDP22 .

Reference: Add More Than 20 Identity Providers to an Okta Global Session Policy Rule. More info: https://support.okta.com/help/s/article/how-to-add-more-than-20-idps-to-a-global-session-policy-rule"""
        },
    },
    {
        "inputs": {
            "question": "I need help with SSO. I am having an issue described in the article 'Configure a Custom SAML Application in Okta'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How is a Custom SAML Application Configured in Okta? 
 This video will show how to configure a custom SAML app. 
 NOTE: There is no official Okta documentation for configuring a custom SAML application. The application vendor must provide or confirm all details and settings available in the custom SAML application settings. This is a very important difference, since OIN apps usually include a SAML documentation page under the Sign-On tab. 
 
 Step 1: Create the App Integration 
 The following steps describe how to create a custom SAML 2.0 application integration in the Admin Console. 
 
 In the Admin Console, go to Applications &gt; Applications . 
 
 Select Create App Integration . 
 
 Choose SAML 2.0 as the Sign-on method . 
 
 Select Next . 
 
 Enter a name in the App name field. 
 
 (Optional) Add a logo in the App logo field. 
 
 Select the App visibility setting. 
 Select Next . 
 Step 2: Configure Core SAML Settings 
 The following steps describe how to enter the core SAML settings provided by the application vendor. The two most critical fields are defined below. 
 Core SAML Field Definitions: 
 
 Single Sign-On URL (ACS URL): The Assertion Consumer Service (ACS) URL is the endpoint on the service provider where Okta sends the SAML assertion after authentication. This value is provided by the application vendor. 
 
 Audience URI (Entity ID): The Entity ID is a globally unique identifier for the service provider. It tells Okta which application the SAML assertion is intended for. This value is also provided by the application vendor. 
 
 Complete the following steps to configure the SAML settings: 
 
 Enter the ACS URL in the Single sign-on URL field. 
 
 Enter the Entity ID in the Audience URI (SP Entity ID) field. 
 
 Set the Name ID format and Application username as directed by the vendor. 
 
 Configure any additional SAML attribute statements using the app-specific documentation and the Okta tooltips. 
 
 Select Next . 
 
 Complete the feedback section and select Finish . 
 
 NOTE: All custom SAML applications can be configured with a name and a logo. To identify a custom SAML application, navigate to the application&#39;s General tab. If the SAML Settings section is visible, the application is not an OIN application. 
 
 
   
 Step 3: Assign Users to the Application 
 The following steps describe how to assign users to the newly created SAML application so they can access it. 
 
 In the Admin Console, go to Directory &gt; People . 
 
 Select the user to assign. 
 
 Navigate to the Applications tab. 
 
 Select Assign Applications . 
 
 Select the application created in the previous steps and select Save . 
 
 Alternatively, assign a group directly from the application: 
 
 Navigate to the application in Applications &gt; Applications . 
 
 Select the Assignments tab. 
 
 Select Assign and choose Assign to Groups . 
 Select the appropriate group and select Done . 
 Step 4: Retrieve the IdP Metadata 
 The following steps describe how to retrieve the Okta IdP metadata and provide it to the application vendor to complete the SAML trust on the service provider side. 
 
 Navigate to the application in Applications &gt; Applications . 
 
 Select the Sign On tab. 
 
 Scroll to the SAML Signing Certificates section. 
 
 Select Actions next to the active certificate and choose View IdP Metadata to open the XML metadata in a browser, or download the metadata file directly. 
 
 Provide the metadata URL or downloaded file to the application vendor to complete the SAML configuration on their end. 
 
 NOTE: The IdP metadata contains the Okta Single Sign-On URL, the Issuer URI, and the signing certificate. The application vendor requires these values to establish the SAML trust relationship. 
 For additional troubleshooting, open a support case. 
 
 Related References 
 Create SAML app integrations SAML App Advanced Settings Create a Basic Custom SAML Application Using SP Metadata File

Reference: Configure a Custom SAML Application in Okta. More info: https://support.okta.com/help/s/article/How-To-Configure-A-Custom-SAML-App"""
        },
    },
    {
        "inputs": {
            "question": "I need help with SSO. I am having an issue described in the article 'Unable to Delete Custom Okta Profiles'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """This issue requires intervention from the Okta Support team to complete the deletion. 
 
 Identify the name of the custom profile type that failed to delete. 
 Access the profile in question. Check the page URL and look for an ID starting with &quot;oty&quot; at the end. Copy the entire ID. 
 
 Open a case with the Okta Support.  NOTE: Reference this article in the support case for faster resolution.

Reference: Unable to Delete Custom Okta Profiles. More info: https://support.okta.com/help/s/article/unable-to-delete-custom-okta-profiles"""
        },
    },
    {
        "inputs": {
            "question": "I need help with SSO. I am having an issue described in the article 'Integrate Microsoft Entra ID as an Identity Provider for Okta and Vice Versa'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How is Microsoft Entra ID integrated as an Identity Provider for Okta? 
 Administrators can configure Microsoft Entra ID as an external IdP for Okta using either SAML 2.0 or OIDC. Select one of the following methods to review the integration steps: 
 Make Microsoft Entra ID an Identity Provider using the &quot;SAML 2.0 IdP&quot; Make Microsoft Entra ID an Identity Provider using OpenID Connect 
   
 NOTE: Incorrect attribute mappings between Microsoft Entra ID and Okta disrupt Just-In-Time (JIT) provisioning. 
 
 How is Okta configured as the Identity Provider for Microsoft Entra ID? 
 Configuring Okta as the IdP for Microsoft Entra ID requires a Web Services Federation (WS-Fed) integration with Microsoft Office 365. Information from Microsoft Office 365 mirrors directly into Microsoft Entra ID. Review the following documentation to perform this setup: 
 
 WS-Fed integration with Office 365 
 
   
 Microsoft Entra ID application services natively support only a limited number of external IdP services, which does not include Okta. When integrating Entra ID with Okta, Entra ID functions as the IdP and Okta acts as the Service Provider (SP). By selecting the appropriate method based on the organization&#39;s requirements and following the respective solution steps, Entra ID can be seamlessly synced with Okta, enhancing user management and enabling SSO capabilities for the organization. 
 NOTE: Do not require Microsoft as the Identity Provider for users in a federated domain where Okta acts as the Identity Provider. This configuration traps federated users in an infinite authentication loop. 
 
 Related References 
 Make Microsoft Entra ID an Identity Provider using the &quot;SAML 2.0 IdP&quot; Make Microsoft Entra ID an Identity Provider using OpenID Connect WS-Fed integration with Office 365

Reference: Integrate Microsoft Entra ID as an Identity Provider for Okta and Vice Versa. More info: https://support.okta.com/help/s/article/Integrate-Microsoft-Entra-as-an-Identity-Provider-for-Okta-and-Vice-Versa"""
        },
    },
    {
        "inputs": {
            "question": "I need help with SSO. I am having an issue described in the article 'Enabling Org2Org Claims Sharing Encrypts SAML Responses for Okta Org2Org Applications'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Since the encryption of SAML responses when Claims Sharing is enabled is an  intentional security feature , there is no action to take to disable it. This behavior is designed to enhance the security of data exchanged between Okta organizations.

Reference: Enabling Org2Org Claims Sharing Encrypts SAML Responses for Okta Org2Org Applications. More info: https://support.okta.com/help/s/article/enabling-org2org-claims-sharing-encrypts-saml-responses-for-okta-org2org-applications"""
        },
    },
    {
        "inputs": {
            "question": "I need help with MFA. I am having an issue described in the article 'Troubleshoot Okta Delegated Authentication Timeouts'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How are Delegated Authentication timeouts investigated and resolved? 
   
 Most Delegated Authentication timeouts are caused by environmental issues outside of Okta. Use the following methods to determine the root cause of a timeout. 
 
 Confirm the Okta AD Agent service is running 
 The Okta AD Agent must remain active to process requests. If the service stops during authentication, the attempt fails. 
 Open the Windows Task Manager and navigate to Services.msc . Locate the Okta AD Agent service and verify that the status is  Running . Alternatively, open the Okta AD Agent Manager located at C:\\Program Files (x86)\\Okta\\Okta AD Agent\\OktaAgentManager.exe to check the status. 
   
 Review the Okta System Logs 
 Analyze the System Log to determine if the issue impacts specific regions, servers, or users. Use the following search filter to isolate the events: 
 eventType eq &quot;user.authentication.auth_via_AD_agent&quot; and outcome.reason co &quot;timed out&quot; 
 
 
   
 
 
 
 
 
 
   
 Review Okta AD Agent Logs 
 The agent logs provide detailed execution times for each stage of the authentication. Access these logs at C:\\Program Files (x86)\\Okta\\Okta AD Agent\\logs . 
 Review the logs for high executionTime values. The following log snippet illustrates a transaction that exceeded the 4-second limit due to a 3.41-second domain controller response time combined with a 0.70-second packaging delay: 
   
 2026/01/24 15:33:48.131+00:00 Info -- &lt;serverHostname&gt;(&lt;thread#&gt;) -- Authenticating user &lt;userPrincipalName&gt;
[...]
2026/01/24 15:33:49.990+00:00 Info -- &lt;serverHostname&gt;(&lt;thread#&gt;) -- Processing REAL_TIME_SYNC action [...] finished, (executionTime=00:00:03.4102496)
[...]
2026/01/24 15:33:50.688+00:00 Info -- &lt;serverHostname&gt;(&lt;thread#&gt;) -- Data post finished, (executionTime=00:00:00.6970180) 
   
 Review Windows Event Logs 
 Windows Event Viewer may record service interruptions, connectivity problems, or hardware resource issues. 
 Open Event Viewer and go to Windows Logs , and then select Application . Select Filter Current Log . Select the Event sources dropdown menu, and then choose Okta AD Agent . 
 
 NOTE: If the Okta AD Agent does not appear in this list, the server has not generated any logs. 
 
 Select OK to apply the filter and view logs related to the Okta AD Agent. 
   
 The following event log example occurred when an agent server lacked sufficient memory to operate normally: 
 
 Application: OktaAgentService.exe
Framework Version: v4.0.30319
Description: The process was terminated due to an unhandled exception.
Exception Info: System.OutOfMemoryException
at Okta.DirectoryServices.ActiveDirectoryAdapter.FindExceptionInChain[[System.__Canon, mscorlib, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089]](System.Exception)

Reference: Troubleshoot Okta Delegated Authentication Timeouts. More info: https://support.okta.com/help/s/article/troubleshooting-delegated-authentication-timeouts"""
        },
    },
    {
        "inputs": {
            "question": "I need help with MFA. I am having an issue described in the article 'Okta Verify Does Not Work on New or Restored Mobile Device'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How does a user set up Okta Verify on a new device? 
 The following video demonstrates the Okta Verify setup process on a new device. 
   
 
   
 NOTE: If the user cannot sign in or access their settings because the organization requires Okta Verify, the user must contact their Information Technology (IT) team to request a multifactor authentication reset. 
   
 If the original device is available, use the following steps to add an existing Okta Verify account to a new device using Bluetooth: 
 Open Okta Verify on the original device. Select the account. Choose Add account to another device and follow the instructions. Install Okta Verify on the new device. Open the application and select Add Account from Another Device . Scan the QR code displayed on the original device. Enter the 6-digit PIN displayed in Okta Verify on the new device into Okta Verify on the original device to confirm the pairing. Follow the instructions to complete the setup. 
 If the original device is unavailable, use the following steps to add a new device from the Okta End-User Dashboard: 
 Sign in to Okta using a different factor. Select the Name dropdown menu in the Okta End-User Dashboard. Choose Settings . Navigate to Extra Verification or Security Methods . 
   
 NOTE: This section appears only if the organization configures it as an option. If it is not present, the user must contact their IT team. 
   
 Use the following steps to configure a new device if Okta Verify resides under Security Methods : 
 Select Set up another . Confirm the identity when Okta prompts. Select Set up to confirm setting up Okta Verify. This action displays a QR code to scan for setting up the new device. 
 Use the following steps to configure a new device if Okta Verify resides under Extra Verification : 
 Select Remove . Choose Yes to confirm the removal when prompted by Okta. Follow the on-screen instructions. Confirm the identity with a security method, if required. Select Set up in the Okta Verify row. Choose Set up again to confirm configuring a new Okta Verify. Select the device type (Android, iOS) and select Next . This action displays the QR code to scan for setting up the new device. 
   
 Scanning the Okta Verify enrollment QR code securely links the new device to the user account. Ensure the user selects the correct device type (iPhone or Android) when enrolling in Okta Verify. Selecting the incorrect device type causes Okta to return the following error: 
   
 Unrecognized QR code. 
   
 To resolve this error, the user must request a multifactor authentication reset and clear the browser cache and cookies. 
   
 NOTE: If a user restores Okta Verify on the device from a backup, they might need to remove the existing accounts from the Okta Verify application, then re-enroll them using the steps above. 
   
 Complete the following steps to remove an account on iOS devices: 
 Open the Okta Verify application on the device. Select Edit . Choose the &quot;Red icon&quot; next to the account. Tap Delete . 
   
 Complete the following steps to remove an account on Android devices: 
 Open the Okta Verify application on the device. Tap the three dots to the right of the account. Tap Delete . 
   
 Related References 
 
 Add your existing Okta Verify account to an iOS device by using Bluetooth

Reference: Okta Verify Does Not Work on New or Restored Mobile Device. More info: https://support.okta.com/help/s/article/okta-verify-does-not-work-on-new-or-restored-mobile-device"""
        },
    },
    {
        "inputs": {
            "question": "I need help with MFA. I am having an issue described in the article 'How to Generate the MFA Enrollment Report'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Follow the steps below to generate an MFA Enrollment Report: 
 In the Okta Admin Console , navigate to  Reports &gt; Reports . In the Multifactor Authentication section, click MFA enrollment by user report. 
 
   
 By default (without any configured filters), the report shows all users and their enrollments. The chart below is only applicable to OIE tenants.  
 
   
 Administrators can apply filters using the Edit Filters button to obtain more specific details. 
 For example, to see users with a telephony enrollment, a filter may be configured with:
 Field : Authenticator type. Operator : Includes any of. Value : Phone. Click Apply to save the filter. 
 
 
   
 With this filter set, the list of Users is narrowed to only those who have enrolled in a phone-based authenticator. 
 
   
 This report may also be exported by selecting the CSV Export button. 
 
   
 Related References 
 For additional details, refer to  MFA Enrollment by User report .

Reference: How to Generate the MFA Enrollment Report. More info: https://support.okta.com/help/s/article/how-to-generate-the-mfa-enrollment-report"""
        },
    },
    {
        "inputs": {
            "question": "I need help with MFA. I am having an issue described in the article 'Download the Okta Verify Installer Programmatically'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How is the Okta Verify installer downloaded programmatically? 
 Call the artifact download endpoint using the GET method, replacing the &lt;Okta Domain&gt; parameter in the URL with the specific Okta domain for the organization. 
   
 To download the Windows GA version, execute the following request:
 GET https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=GA&amp;packageType=EXE 
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 To download the Windows EA version, execute the following request:
 GET https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=EA&amp;packageType=EXE 
 
 
 
 
 
 
 
 
 
 To download the macOS version, execute the following request using the required &lt;version&gt; and &lt;revision&gt; numbers:
 GET https://&lt;Okta Domain&gt;.okta.com/artifacts/OKTA_VERIFY_MACOS/&lt;version&gt;/&lt;revision&gt;.pkg 
 
 
 
 
 
 
 
 
 
 
 
 
 
 To automate the download using cURL, enable redirects with the  -L flag and specify an output file with -o by executing the following command:
 cURL -L &quot;https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=GA&amp;packageType=EXE&quot; \\
-o &lt;filename&gt;.exe 
 
 
 
 
 
 
 
 
 
 
 Related References 
 Rate Limit on /api/v1/artifacts* Endpoint

Reference: Download the Okta Verify Installer Programmatically. More info: https://support.okta.com/help/s/article/download-the-okta-verify-installer-programmatically"""
        },
    },
    {
        "inputs": {
            "question": "I need help with MFA. I am having an issue described in the article 'Multi-Factor Authentication (MFA) on the Okta Support Center'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How do I log in to the Okta Support Center as a customer? 
 The login process varies depending on whether your organization uses Okta Identity Engine (OIE) or Okta Classic.  Follow the specific instructions for your environment: 
 Accessing the Support Center via Okta Identity Engine (OIE) 
 Navigate to support.okta.com and click Log In . Click the button labeled Continue with Okta Workforce Identity Cloud . Enter your Organization URL (e.g., company.okta.com) and click Continue . Complete the MFA prompt as required by your organization&#39;s security policy.
 If using FastPass, you will be authenticated and redirected to the Support Center. If FastPass is not used, you will be asked for a password or to use another authenticator ( Google Authenticator or another time-based one-time passcode (TOTP), or Auth0 Guardian App ) depending on your organization’s authentication policy. 
 
 Accessing the Support Center via Okta Classic 
 Navigate to support.okta.com and click Log In . Click the button labeled Continue with Okta Workforce Identity Cloud . Enter your Organization URL (e.g., company.okta.com) and click Continue . Enter your Username and Password . Provide your additional factor depending on your organization’s authentication policy ( Google Authenticator or another time-based one-time passcode (TOTP), or Auth0 Guardian App ). If you did not use at least 2 factors, one of which is strong, you will be requested to Keep Your Account Safe by adding another authentication method.  ( Google Authenticator or similar, or Auth0 Guardian App ). 
 Save the recovery key. Enroll a passkey for faster login. 
 
 What are the MFA configuration tips for Okta Admins? 
 Admins can ensure a seamless login experience for their users by configuring a global session policy that requires MFA and the Authentication Policy that applies to the Okta Dashboard requiring at least one strong authenticator. These strong factors are available to all customers with the exception of Okta Verify - Push, which requires the MFA or an MFA SKU.  The process varies depending on whether your organization uses Okta Identity Engine (OIE) or Okta Classic.  Follow the specific instructions for your environment: 
 Admin Tips for Okta Identity Engine (OIE) 
 Authentication Policy: Ensure the policy assigned to the Okta Dashboard app requires at least two authentication factors, one of which should be Okta Verify - FastPass, Okta Verify - Push, FIDO2/WebauthN Security Key, or Google Authenticator. Global Session Policy : Create a global session policy to require MFA. 
 Admin Tips for Okta Classic 
 Okta Sign-On Policy: Ensure at least one strong authenticator (like Okta Verify - push or FIDO2/WebauthN Security Key) is active for the Okta sign-on policy . Upgrade to OIE (Free) : Provides increased control over protecting your apps and resources. Learn more about how you can upgrade to OIE .  
 If you are a Federal customer or want to create an Okta Digital Experience account 
 Follow the process to create an Okta Support Center account .  
 What should I do if I am still unable to access my account? 
 If you are still experiencing login or account recovery issues, follow these recover procedures: 
 Okta users : Contact your internal IT team (Okta administrator) who will have the required access and permissions to assist further. Okta administrators who are the sole user administrator : Send an email to community@okta.com from the associated address.  
 Follow this 5-minute video on using MFA on the Okta Support Center. 
 
 
 
 Related References 
 Product Update - Upcoming Okta Security Enhancements How to Create a Community-Only Account on the Okta Help Center

Reference: Multi-Factor Authentication (MFA) on the Okta Support Center. More info: https://support.okta.com/help/s/article/multi-factor-authentication-mfa-on-the-okta-help-center"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Phishing Awareness. I am having an issue described in the article 'Understanding PIN Behavior: Why Okta Desktop MFA Requires a Security Key PIN Online, But Not Offline'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """This is not an issue requiring a fix; it is the intended design for Okta Desktop MFA. The solution is to understand and communicate the expected behavior: 
 Online Authentication : Always have the security key PIN ready, as the FIDO2 standard and Okta policies require it for user verification. Offline Authentication : Simply Insert and Tap the security key, as no PIN is required for the OATH-based offline factor.

Reference: Understanding PIN Behavior: Why Okta Desktop MFA Requires a Security Key PIN Online, But Not Offline. More info: https://support.okta.com/help/s/article/understanding-pin-behavior-why-desktop-mfa-requires-a-security-key-pin-online-but-not-offline"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Phishing Awareness. I am having an issue described in the article 'Windows Desktop MFA Users Unable to Login with FIDO2 Security Keys or Okta Verify Push or TOTP when UseDirectAuth is Enabled'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """If the Okta username assignment cannot be changed to match the required values detailed above, Okta Admins may configure multiple identifiers in the user profile policies to allow users to be identified by an additional attribute. This attribute should contain the username from Active Directory (AD) or Entra ID, depending on the environment (see Add identifiers to a user profile policy ). 
 
 Create New Profile Attribute 
 If the desired custom attributes are not in the user&#39;s profile, they may be created or added. Custom identifier attributes cannot be hidden or contain sensitive information. Be sure to set the Data type to string and the Restriction to Value must be unique for each user. 
  To Create a New Profile Attribute: 
 In the Okta Admin Console , navigate to Directory &gt; Profile Editor . Choose  Okta &gt; User (default) . 
 
 Select  Add Attribute . 
 
 Configure the values for:
 Data type : string . Display name : Enter a descriptive name to display for the attribute in the Okta Admin Console . Variable name : Enter a name for the attribute that can be referenced in mappings. Description : Enter a description of the attribute.
 This is optional, but consider adding a description to keep track of the attribute&#39;s purpose. 
 Select  Value must be unique for each user . 
 This requires the attribute to be unique for every user. 
 Keep user permissions as Read Only . 
 
 
 Select Save . 
 
 Mapping Value to Attribute  
 For Active Directory-joined devices, map the UPN to the custom attribute created above. For Entra ID-joined devices, map the Entra ID UPN to the attribute created above. 
 Navigate back to Directory &gt; Profile Editor in the Okta Admin Console . Choose the Active Directory integration. 
 
 Choose Mappings . Scroll to the bottom, and map UPN ( appuser.userName ) to the attribute created above (in this example, altUsername ).  Choose Save Mappings . 
 
 Choose Apply updates now . 
 
   
 Add Identifiers to a User Profile Policy 
 In the Okta Admin Console , go to  Security &gt; User Profile Policies . Click the  +Add user profile policy button. Enter a name for the policy, such as &quot;DesktopMFA&quot;. Locate the new policy, and then click its  Edit icon. 
 
 On the Identification tab, click Add identifier . 
 
 Search for and select an attribute in the dropdown menu. 
 
 Select Apps and Select + Add an App to This Policy . 
 
 Find the Desktop MFA application and select Close . If there are multiple Desktop MFA applications, they can all be added to this policy. 
 Click Save .

Reference: Windows Desktop MFA Users Unable to Login with FIDO2 Security Keys or Okta Verify Push or TOTP when UseDirectAuth is Enabled. More info: https://support.okta.com/help/s/article/windows-desktop-mfa-users-unable-to-login-with-fido2-security-keys-or-okta-verify-push-totp-when-usedirectauth-is-enabled"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Phishing Awareness. I am having an issue described in the article 'Passkey Management'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Okta Passkey Management feature 
 Feature Name: Block synced Passkeys for FIDO2 (WebAuthn) Authenticators 
 This Okta Passkeys Management feature,  Block synced Passkeys for FIDO2 (WebAuthn) Authenticators , allo ws admins to attempt blocking Passkeys for new enrollments at an organizational level. This Self-Service feature is available both in Okta Classic and the Okta Identity Engine and can be accessed from the Settings page in the Admin Dashboard. When enabled by an administrator, this feature will prohibit a user from enrolling with a multi-device FIDO credential, such as Passkeys, and preempt any potential risks of unmanaged and insecure devices accessing sensitive applications.   
 NOTE: 
 This does not affect existing enrollments, which will continue to work according to their previous configuration. Okta is working on enhancing this feature so it can also be applied to application sign-on policies in the future. When blocking the use of passkeys in the org, users running macOS Monterey cannot enroll in Touch ID using the Safari browser. When passkeys are blocked in the org, iPhone users running iOS 16 on their devices cannot use the FIDO2 (WebAuthn) authenticator. Okta recommends enabling Okta FastPass or security keys that support NFC or USB-C instead. Device enrollments running iOS 16 are supported after passkeys are blocked for non-passkey uses. 
   
   
 
 Frequently Asked Questions 
 Does this affect Classic or OIE? 
 This  Self-Service feature,  Block synced Passkeys for FIDO2 (WebAuthn) Authenticators, is available in Classic and OIE from the Settings page in the Admin Dashboard. It is also available in the MFA/AMFA SKU, just like WebAuthn . 
   
 What can users do now that they could not before? 
 With this feature, they can now block all WebAuthn Authenticators that are Multi-Device (for example, Passkeys) and also any authenticator that does not have any attestation (as they could also be multi-device). Please note that this means Safari TouchID on Monterey OS and Chrome on iOS 16 will be blocked for new enrollments as well. 
   
 Does this block FIDO2 WebAuthn Authenticator Enrollments or Authentication as well? 
 For now, this FF specifically blocks new enrollments of FIDO2 WebAuthn Authenticator only. This does not impact existing enrollments. In the future, Okta plans to block on Authentication as well as on App Sign On Policy. 
   
 What happens to end users who are currently using WebAuthn? 
 This feature only impacts new enrollments. Thus existing WebAuthn enrollments are not impacted. Users can continue to use their current WebAuthn authenticators without any change. This also means that, just in case they were enrolled in WebAuthn Passkeys, those will not be blocked. In the future, Okta will be enhancing this so that Passkey blocking can be controlled by ASOP using the h/w protected checkbox. Once that is clicked, Okta expects all multi-device credentials like passkeys to be filtered out from sign-on. The date for this work is TBD.   
   
 Is it possible to use the current way of authentication and Mac/iOS devices? 
 Customers will be forced to make choices if they rely on WebAuthn with Touch ID/Face ID as their core solution to MFA. The self-service EA feature will not solve the dilemma of allowing keys or preventing these devices from using the platform authenticator going forward. For desktop, it may be OK to require Chrome and not support Safari. This is not feasible for iOS devices. 
   
 What about other browsers, such as Chrome, etc? 
 For new enrollments, all browsers (including Chrome) on iOS 16 will be blocked. There should be no impact on other operating systems. 
   
 How does an Admin know if a user has enrolled a passkey? 
 At this point, there is no way to figure this out. The best approach is to block Passkeys altogether, and if on OIE, FastPass may be a better alternative. 
   
 Should this feature be used to block passkeys? 
 Passkeys are a type of FIDO2 credential; hence, they are phishing-resistant and thus still better than passwords. However, if the enterprise has policies around using hardware-protected and device-bound credentials, then block Passkeys as they are multi-device credentials and can be exported from one device to another. 
   
 What are the potential disadvantages of allowing users to enroll in Passkeys? 
 Passkeys are multi-device and can be exported from secure, managed devices to potentially insecure, unmanaged devices. If the organization has access policies based on hardware-protected and device-bound credentials, then it runs the risk of exposing sensitive applications to unmanaged devices that might not conform to the device security posture specified by the administrator. This can lead to security breaches.   
  
 Related References 
 Okta&#39;s Passkey Primer Passkeys on the FIDO Alliance&#39;s Website How to block or allow passkeys - Okta Classic Engine Configure the FIDO2 (WebAuthn) authenticator  - Okta Identity Engine iOS 16 and watchOS 9  ​

Reference: Passkey Management. More info: https://support.okta.com/help/s/article/Passkey-Management"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Phishing Awareness. I am having an issue described in the article 'Error  \"Unexpected error while fetching the org metadata: CANCELLED\" in the Okta Verify Logs When Trying to Register Okta FastPass (Okta Verify)'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """The organization&#39;s tenant URL (for example,  https://example.oktapreview.com ) should be excluded from SSL inspection.

Reference: Error  "Unexpected error while fetching the org metadata: CANCELLED" in the Okta Verify Logs When Trying to Register Okta FastPass (Okta Verify). More info: https://support.okta.com/help/s/article/error-unexpected-error-while-fetching-the-org-metadata-cancelled-in-the-okta-verify-logs-when-trying-to-register-okta-fastpass-okta-verify"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Phishing Awareness. I am having an issue described in the article 'Okta Passkey Registration Errors with \"Invalid data in the WebAuthn enrollment request. attestedRpIdHash in authData did not match SHA256 hash of any trusted hostnames.\"'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """To resolve this issue, applications should not override the RP ID returned by Okta. 
 If the application&#39;s root domain is different from the RP root domain, then the /.well-known/webauthn endpoint associated with the RP domain should return the applications domain as an allowed origin. If the application shares the same root domain as the RP root domain, then nothing needs to be done. 
   
 Related References 
 Associated Domains Passkey Custom RP ID Setup

Reference: Okta Passkey Registration Errors with "Invalid data in the WebAuthn enrollment request. attestedRpIdHash in authData did not match SHA256 hash of any trusted hostnames.". More info: https://support.okta.com/help/s/article/okta-passkey-registration-is-returning-invalid-data-in-the-webauthn-enrollment-request-attestedrpidhash-in-authdata-did-not-match-sha256-hash-of-any-trusted-hostnames"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Endpoint Security. I am having an issue described in the article 'Okta Verify Does Not Work on New or Restored Mobile Device'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How does a user set up Okta Verify on a new device? 
 The following video demonstrates the Okta Verify setup process on a new device. 
   
 
   
 NOTE: If the user cannot sign in or access their settings because the organization requires Okta Verify, the user must contact their Information Technology (IT) team to request a multifactor authentication reset. 
   
 If the original device is available, use the following steps to add an existing Okta Verify account to a new device using Bluetooth: 
 Open Okta Verify on the original device. Select the account. Choose Add account to another device and follow the instructions. Install Okta Verify on the new device. Open the application and select Add Account from Another Device . Scan the QR code displayed on the original device. Enter the 6-digit PIN displayed in Okta Verify on the new device into Okta Verify on the original device to confirm the pairing. Follow the instructions to complete the setup. 
 If the original device is unavailable, use the following steps to add a new device from the Okta End-User Dashboard: 
 Sign in to Okta using a different factor. Select the Name dropdown menu in the Okta End-User Dashboard. Choose Settings . Navigate to Extra Verification or Security Methods . 
   
 NOTE: This section appears only if the organization configures it as an option. If it is not present, the user must contact their IT team. 
   
 Use the following steps to configure a new device if Okta Verify resides under Security Methods : 
 Select Set up another . Confirm the identity when Okta prompts. Select Set up to confirm setting up Okta Verify. This action displays a QR code to scan for setting up the new device. 
 Use the following steps to configure a new device if Okta Verify resides under Extra Verification : 
 Select Remove . Choose Yes to confirm the removal when prompted by Okta. Follow the on-screen instructions. Confirm the identity with a security method, if required. Select Set up in the Okta Verify row. Choose Set up again to confirm configuring a new Okta Verify. Select the device type (Android, iOS) and select Next . This action displays the QR code to scan for setting up the new device. 
   
 Scanning the Okta Verify enrollment QR code securely links the new device to the user account. Ensure the user selects the correct device type (iPhone or Android) when enrolling in Okta Verify. Selecting the incorrect device type causes Okta to return the following error: 
   
 Unrecognized QR code. 
   
 To resolve this error, the user must request a multifactor authentication reset and clear the browser cache and cookies. 
   
 NOTE: If a user restores Okta Verify on the device from a backup, they might need to remove the existing accounts from the Okta Verify application, then re-enroll them using the steps above. 
   
 Complete the following steps to remove an account on iOS devices: 
 Open the Okta Verify application on the device. Select Edit . Choose the &quot;Red icon&quot; next to the account. Tap Delete . 
   
 Complete the following steps to remove an account on Android devices: 
 Open the Okta Verify application on the device. Tap the three dots to the right of the account. Tap Delete . 
   
 Related References 
 
 Add your existing Okta Verify account to an iOS device by using Bluetooth

Reference: Okta Verify Does Not Work on New or Restored Mobile Device. More info: https://support.okta.com/help/s/article/okta-verify-does-not-work-on-new-or-restored-mobile-device"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Endpoint Security. I am having an issue described in the article 'Download the Okta Verify Installer Programmatically'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How is the Okta Verify installer downloaded programmatically? 
 Call the artifact download endpoint using the GET method, replacing the &lt;Okta Domain&gt; parameter in the URL with the specific Okta domain for the organization. 
   
 To download the Windows GA version, execute the following request:
 GET https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=GA&amp;packageType=EXE 
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 To download the Windows EA version, execute the following request:
 GET https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=EA&amp;packageType=EXE 
 
 
 
 
 
 
 
 
 
 To download the macOS version, execute the following request using the required &lt;version&gt; and &lt;revision&gt; numbers:
 GET https://&lt;Okta Domain&gt;.okta.com/artifacts/OKTA_VERIFY_MACOS/&lt;version&gt;/&lt;revision&gt;.pkg 
 
 
 
 
 
 
 
 
 
 
 
 
 
 To automate the download using cURL, enable redirects with the  -L flag and specify an output file with -o by executing the following command:
 cURL -L &quot;https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=GA&amp;packageType=EXE&quot; \\
-o &lt;filename&gt;.exe 
 
 
 
 
 
 
 
 
 
 
 Related References 
 Rate Limit on /api/v1/artifacts* Endpoint

Reference: Download the Okta Verify Installer Programmatically. More info: https://support.okta.com/help/s/article/download-the-okta-verify-installer-programmatically"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Endpoint Security. I am having an issue described in the article 'User Rate Limited Errors in Okta System Log'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How do administrators resolve the user rate limited error? 
 To investigate and resolve the rate limit error, investigate the authentication source to determine why the user authenticates and creates more than four calls per second. 
 NOTE: This rate limit applies to only one user at a time. It does not affect different users because it is a per-user rate limit. 
 
 Related References 
 Per-user limits Getting Started with the Okta System Log How to Refine a System Log Search Based on an Existing Event

Reference: User Rate Limited Errors in Okta System Log. More info: https://support.okta.com/help/s/article/user-rate-limited-errors-in-okta-system-log"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Endpoint Security. I am having an issue described in the article 'Automatically Send Push Notifications for Okta Verify'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Please follow the steps below or the video.   
  The Okta Verify Auto Push feature is a General Availability (GA) feature for MFA and Adaptive MFA SKUs. If this feature is not enabled, a case must be opened with Okta Support. 
 The required steps differ between the Okta Classic Engine and the Okta Identity Engine. 
 Okta Classic Engine 
 
 Go to the Okta Admin Console and select Security &gt; Multifactor . 
 
 Select the Factor Types tab. 
 
 In the Okta Verify section, click Edit . 
 
 Select the Enable Push Notification checkbox. 
 
 Okta Identity Engine 
 
 Go to the Okta Admin Console and select Security &gt; Authenticators . 
 
 Select the Setup tab. 
 
 On the Okta Verify authenticator, select Actions &gt; Edit . 
 
 Select the Push Notification (Android and iOS only) checkbox. 
 
 After this feature is enabled, users must select Send push automatically during their next login. Subsequent logins will not prompt for the Send Push action. 
 NOTE: Okta Verify must be enabled as an MFA factor for the organization and enrolled on the user&#39;s device. 
 NOTE: If users are behind a firewall that restricts internet traffic, Okta Verify push notifications may fail. To allow connectivity with Google Firebase Cloud Messaging, open ports 5228, 5229, and 5230 on the firewalls. The firewall must accept outgoing connections to all IP addresses in the IP blocks listed in Google&#39;s ASN of 15169. 
 NOTE: If the Push Notification option is not available in the Edit section for Okta Verify, certain feature flags are not enabled for the organization. To resolve this issue, open a case with Okta Support.   
 Related References 
 Configure Okta Verify Options on Okta Identity Engine Configure Okta Verify on Classic Engine

Reference: Automatically Send Push Notifications for Okta Verify. More info: https://support.okta.com/help/s/article/How-to-send-Push-Notification-for-MFA-on-users-phones-automatically"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Endpoint Security. I am having an issue described in the article 'Okta Verify Does Not Satisfy \"Hardware Protected\" Constraint in Non-Persistent Environments'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Understanding the &quot;Hardware Protected&quot; Constraint 
 When configuring an app sign-on policy in Okta, administrators can enforce phishing-resistant and hardware-backed authentication by enabling the Hardware protected condition. This constraint verifies that the authentication factor is securely stored in a hardware-backed key store, such as: 
 Apple Secure Enclave (iOS/macOS). Android StrongBox. Windows TPM (Trusted Platform Module). Reference:  Possession factor constraints . 
 Authentication factors that typically satisfy this constraint 
 WebAuthn (FIDO2). Platform or roaming security keys (like YubiKey). Okta Verify, only when installed and registered on a supported hardware-backed device. 
   
 Okta Verify Behavior in Persistent vs. Non-Persistent Environments 
 
 Persistent Environments 
 (for example, personal laptops, mobile phones) 
 
 Non-Persistent Environments   
 (for example, VDI, ephemeral containers) 
 
 Okta Verify can satisfy the hardware-protected constraint if installed on a device with a secure enclave (for example, an iPhone with Secure Enclave or an Android device with StrongBox). The factor registration is persistent and securely bound to device hardware. 
 
 Secure storage and device context are not retained across sessions. The operating system image is typically reset or re-cloned during each login. Okta Verify installations may be deleted, reinitialized, or disconnected from the original device registration. These environments often lack TPM or equivalent hardware-backed secure storage. 
 
 As a result, Okta Verify fails to meet the hardware-protected condition in these scenarios. 
   
 Conclusion 
 In non-persistent virtual environments, Okta Verify should not be relied upon to fulfill the Hardware protected policy constraint. For compliance with hardware-backed or phishing-resistant requirements, organizations should consider alternative authentication methods such as: 
 WebAuthn with security keys. Okta FastPass on physical devices with TPM/Secure Enclave. Biometric WebAuthn on supported devices. 
   
 Recommendations 
 Avoid assigning Hardware protected policy requirements to users accessing applications via VDI or ephemeral desktops. Use group-based or device-based conditional policies to differentiate between persistent and non-persistent environments. Educate end users and IT admins on the limitations of Okta Verify in virtualized platforms.

Reference: Okta Verify Does Not Satisfy "Hardware Protected" Constraint in Non-Persistent Environments. More info: https://support.okta.com/help/s/article/okta-verify-does-not-satisfy-hardware-protected-constraint-in-non-persistent-environments"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Zero Trust Architecture. I am having an issue described in the article 'Add More Than 20 Identity Providers to an Okta Global Session Policy Rule'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How are more than 20 Identity Providers added to a Global Session Policy rule? 
 Perform the following steps to locate and select an Identity Provider that is not on the initial list. 
 Navigate to the Okta Admin Console . Go to Security &gt; Global Session Policy . Select an existing policy and edit or create a rule. Locate the Identity Providers section. Enter the specific name or a partial character string of the Identity Provider in the search field. 
 Okta populates the list with the relevant results matching the search query. The following examples illustrate how the search functionality filters Identity Provider (IdP) results in an environment with 22 providers named  IDP1 through IDP22 . 
 Searching for IDP displays only the first 20 created providers. Searching for 3 displays IDP3 and IDP13 . Searching for IDP2 displays IDP2 , IDP20 , IDP21 , and IDP22 .

Reference: Add More Than 20 Identity Providers to an Okta Global Session Policy Rule. More info: https://support.okta.com/help/s/article/how-to-add-more-than-20-idps-to-a-global-session-policy-rule"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Zero Trust Architecture. I am having an issue described in the article 'JWT Not Respecting Session Lifetime Configured in the Okta Sign On Policy'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """To modify the JWT validity/lifetime, the access policy/rule must be modified in the  Authorization Server  settings. To do this, navigate to the Okta Admin Console &gt;  Security  &gt;  API  &gt;  Authorization Server  &gt;  Access Policy  &gt;  Rule .  
 More details on how to modify  Access Policies  and  Rules  can be found in Create access policies documentation.

Reference: JWT Not Respecting Session Lifetime Configured in the Okta Sign On Policy. More info: https://support.okta.com/help/s/article/JWT-not-respecting-Session-Lifetime-configured-in-the-Sign-On-Policy"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Zero Trust Architecture. I am having an issue described in the article 'Okta Verify Does Not Satisfy \"Hardware Protected\" Constraint in Non-Persistent Environments'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Understanding the &quot;Hardware Protected&quot; Constraint 
 When configuring an app sign-on policy in Okta, administrators can enforce phishing-resistant and hardware-backed authentication by enabling the Hardware protected condition. This constraint verifies that the authentication factor is securely stored in a hardware-backed key store, such as: 
 Apple Secure Enclave (iOS/macOS). Android StrongBox. Windows TPM (Trusted Platform Module). Reference:  Possession factor constraints . 
 Authentication factors that typically satisfy this constraint 
 WebAuthn (FIDO2). Platform or roaming security keys (like YubiKey). Okta Verify, only when installed and registered on a supported hardware-backed device. 
   
 Okta Verify Behavior in Persistent vs. Non-Persistent Environments 
 
 Persistent Environments 
 (for example, personal laptops, mobile phones) 
 
 Non-Persistent Environments   
 (for example, VDI, ephemeral containers) 
 
 Okta Verify can satisfy the hardware-protected constraint if installed on a device with a secure enclave (for example, an iPhone with Secure Enclave or an Android device with StrongBox). The factor registration is persistent and securely bound to device hardware. 
 
 Secure storage and device context are not retained across sessions. The operating system image is typically reset or re-cloned during each login. Okta Verify installations may be deleted, reinitialized, or disconnected from the original device registration. These environments often lack TPM or equivalent hardware-backed secure storage. 
 
 As a result, Okta Verify fails to meet the hardware-protected condition in these scenarios. 
   
 Conclusion 
 In non-persistent virtual environments, Okta Verify should not be relied upon to fulfill the Hardware protected policy constraint. For compliance with hardware-backed or phishing-resistant requirements, organizations should consider alternative authentication methods such as: 
 WebAuthn with security keys. Okta FastPass on physical devices with TPM/Secure Enclave. Biometric WebAuthn on supported devices. 
   
 Recommendations 
 Avoid assigning Hardware protected policy requirements to users accessing applications via VDI or ephemeral desktops. Use group-based or device-based conditional policies to differentiate between persistent and non-persistent environments. Educate end users and IT admins on the limitations of Okta Verify in virtualized platforms.

Reference: Okta Verify Does Not Satisfy "Hardware Protected" Constraint in Non-Persistent Environments. More info: https://support.okta.com/help/s/article/okta-verify-does-not-satisfy-hardware-protected-constraint-in-non-persistent-environments"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Zero Trust Architecture. I am having an issue described in the article 'Password Updates in Active Directory when the Password does not Meet Okta Requirements'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How to avoid issues due to differences between the Okta password policy and the password policy within Active Directory? 
 Configure the Okta Password Policy for Active Directory to match the requirements set by the Password Group Policy Object (GPO) in AD. The settings in the Okta AD password policy must mirror the AD policy to ensure the end user sees the correct criteria on the Okta password reset page. 
 Review the following image to see the end-user view of the Okta Password Policy that applies to AD users: 
     
 Review the following image to see the view of the Password Policy in the Okta Admin Console : 
 
 NOTE: If the options are selected, Okta enforces &quot;Common password check&quot; and &quot;Use an OEL statement to block restricted content&quot; before passing the request to the Okta AD Agent. Okta enforces the Password age settings unless the corresponding AD setting contains a value of 0. If the AD setting contains a 0, Okta ignores the setting and omits enforcement of the password age. 
 
 Related References 
 Password policies Configure a password policy

Reference: Password Updates in Active Directory when the Password does not Meet Okta Requirements. More info: https://support.okta.com/help/s/article/password-updating-in-active-directory-even-though-the-password-does-not-meet-the-okta-requirements"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Zero Trust Architecture. I am having an issue described in the article 'Okta Automatic Session Termination on Privilege Change'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """When a user is assigned to multiple policies for a single resource, any active session must be terminated if a new connection requires a different policy context with elevated permissions.

Reference: Okta Automatic Session Termination on Privilege Change. More info: https://support.okta.com/help/s/article/okta-automatic-session-termination-on-privilege-change"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Ransomware Protection. I am having an issue described in the article 'User Rate Limited Errors in Okta System Log'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How do administrators resolve the user rate limited error? 
 To investigate and resolve the rate limit error, investigate the authentication source to determine why the user authenticates and creates more than four calls per second. 
 NOTE: This rate limit applies to only one user at a time. It does not affect different users because it is a per-user rate limit. 
 
 Related References 
 Per-user limits Getting Started with the Okta System Log How to Refine a System Log Search Based on an Existing Event

Reference: User Rate Limited Errors in Okta System Log. More info: https://support.okta.com/help/s/article/user-rate-limited-errors-in-okta-system-log"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Ransomware Protection. I am having an issue described in the article 'Understanding PIN Behavior: Why Okta Desktop MFA Requires a Security Key PIN Online, But Not Offline'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """This is not an issue requiring a fix; it is the intended design for Okta Desktop MFA. The solution is to understand and communicate the expected behavior: 
 Online Authentication : Always have the security key PIN ready, as the FIDO2 standard and Okta policies require it for user verification. Offline Authentication : Simply Insert and Tap the security key, as no PIN is required for the OATH-based offline factor.

Reference: Understanding PIN Behavior: Why Okta Desktop MFA Requires a Security Key PIN Online, But Not Offline. More info: https://support.okta.com/help/s/article/understanding-pin-behavior-why-desktop-mfa-requires-a-security-key-pin-online-but-not-offline"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Ransomware Protection. I am having an issue described in the article 'Okta Device Access \"Authentication Failed\" Message After Trying to Sign In with Password and MFA'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """This behavior is an intentional security measure. From a security standpoint, providing highly specific error messages (for example, Invalid Password or Invalid MFA Code ) could inadvertently assist malicious actors in &quot;brute-forcing&quot; or otherwise guessing credentials. By returning a generic Authentication Failed  message, ODA prevents an attacker from accurately pinpointing which specific factor (password or MFA) was incorrect. This makes it more difficult for unauthorized individuals to determine if they have correctly guessed one part of the authentication process while failing on another. 
   
 This is the expected and intended behavior of Okta Device Access (ODA). No action is required to &quot;fix&quot; this, as it is a built-in security feature.

Reference: Okta Device Access "Authentication Failed" Message After Trying to Sign In with Password and MFA. More info: https://support.okta.com/help/s/article/oda-authentication-failed-message-after-trying-to-sign-in-with-password-and-mfa"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Ransomware Protection. I am having an issue described in the article 'Windows Desktop MFA Users Unable to Login with FIDO2 Security Keys or Okta Verify Push or TOTP when UseDirectAuth is Enabled'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """If the Okta username assignment cannot be changed to match the required values detailed above, Okta Admins may configure multiple identifiers in the user profile policies to allow users to be identified by an additional attribute. This attribute should contain the username from Active Directory (AD) or Entra ID, depending on the environment (see Add identifiers to a user profile policy ). 
 
 Create New Profile Attribute 
 If the desired custom attributes are not in the user&#39;s profile, they may be created or added. Custom identifier attributes cannot be hidden or contain sensitive information. Be sure to set the Data type to string and the Restriction to Value must be unique for each user. 
  To Create a New Profile Attribute: 
 In the Okta Admin Console , navigate to Directory &gt; Profile Editor . Choose  Okta &gt; User (default) . 
 
 Select  Add Attribute . 
 
 Configure the values for:
 Data type : string . Display name : Enter a descriptive name to display for the attribute in the Okta Admin Console . Variable name : Enter a name for the attribute that can be referenced in mappings. Description : Enter a description of the attribute.
 This is optional, but consider adding a description to keep track of the attribute&#39;s purpose. 
 Select  Value must be unique for each user . 
 This requires the attribute to be unique for every user. 
 Keep user permissions as Read Only . 
 
 
 Select Save . 
 
 Mapping Value to Attribute  
 For Active Directory-joined devices, map the UPN to the custom attribute created above. For Entra ID-joined devices, map the Entra ID UPN to the attribute created above. 
 Navigate back to Directory &gt; Profile Editor in the Okta Admin Console . Choose the Active Directory integration. 
 
 Choose Mappings . Scroll to the bottom, and map UPN ( appuser.userName ) to the attribute created above (in this example, altUsername ).  Choose Save Mappings . 
 
 Choose Apply updates now . 
 
   
 Add Identifiers to a User Profile Policy 
 In the Okta Admin Console , go to  Security &gt; User Profile Policies . Click the  +Add user profile policy button. Enter a name for the policy, such as &quot;DesktopMFA&quot;. Locate the new policy, and then click its  Edit icon. 
 
 On the Identification tab, click Add identifier . 
 
 Search for and select an attribute in the dropdown menu. 
 
 Select Apps and Select + Add an App to This Policy . 
 
 Find the Desktop MFA application and select Close . If there are multiple Desktop MFA applications, they can all be added to this policy. 
 Click Save .

Reference: Windows Desktop MFA Users Unable to Login with FIDO2 Security Keys or Okta Verify Push or TOTP when UseDirectAuth is Enabled. More info: https://support.okta.com/help/s/article/windows-desktop-mfa-users-unable-to-login-with-fido2-security-keys-or-okta-verify-push-totp-when-usedirectauth-is-enabled"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Ransomware Protection. I am having an issue described in the article 'Hosted Sign-In Widget Version Prior to 5.11 Blocks Okta Identity Engine Upgrade'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """The Okta-hosted Sign-In Widget must be upgraded to the latest release, and any deprecated JavaScript methods must be removed before the upgrade. 
 The widget upgrade process for a redirect sign-in flow depends on whether a custom URL domain is configured: 
 If a custom URL Domain is not configured and there are no customizations beyond simple branding styles, the widget automatically upgrades to the latest version when it loads from the content delivery network (CDN). If a custom URL domain is configured with other customizations, an administrator must update the widget version in the Admin Console. 
 Update the Widget 
 Navigate to  Customizations  &gt;  Brands in the Okta Admin Console . Select the brand that uses the custom domain. Select the  Pages  tab. Click  Configure  under the  Sign-in Page  section. Select the  Settings  tab. In the  Okta Sign-In Widget Version  section, click  Edit and select the latest version available (for example, ^7 ). Click  Save  at the bottom of the page. Test the application&#39;s supported authentication, sign-up, and recovery flows to ensure they function correctly. Verify that any custom Cascading Style Sheets (CSS) and localization changes are reflected in the new version. 
   
 NOTE: Pinning the instructions to a specific version of the Sign-In Widget is not recommended, as this prevents access to the latest capabilities and bug fixes available at the time of the upgrade. 
 Resolve Invalid Version Reporting with Multi-Brand Customizations 
 A known issue can cause the widget version to be detected incorrectly when the multi-brand customization feature is active and the original default brand was not updated. To resolve this, perform the following steps: 
 Disable the multi-brand customization feature in  Feature Manager . Navigate to  Branding . Edit the  Sign-in Page . Enable the  Code Editor . Click  Save Draft  without making changes. Navigate to  Settings . Update the widget to the latest version. Click  Save Draft  without making other changes. Click  Save and Publish . Re-enable the multi-brand customization feature. 
   
 Related References 
 Upgrade process for a redirect sign-in flow  Deprecated JavaScript methods in the widget

Reference: Hosted Sign-In Widget Version Prior to 5.11 Blocks Okta Identity Engine Upgrade. More info: https://support.okta.com/help/s/article/Sign-In-Widget-Widget-Version-Prior-to-511"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Incident Response. I am having an issue described in the article 'User Rate Limited Errors in Okta System Log'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How do administrators resolve the user rate limited error? 
 To investigate and resolve the rate limit error, investigate the authentication source to determine why the user authenticates and creates more than four calls per second. 
 NOTE: This rate limit applies to only one user at a time. It does not affect different users because it is a per-user rate limit. 
 
 Related References 
 Per-user limits Getting Started with the Okta System Log How to Refine a System Log Search Based on an Existing Event

Reference: User Rate Limited Errors in Okta System Log. More info: https://support.okta.com/help/s/article/user-rate-limited-errors-in-okta-system-log"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Incident Response. I am having an issue described in the article 'Unable to Delete Custom Okta Profiles'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """This issue requires intervention from the Okta Support team to complete the deletion. 
 
 Identify the name of the custom profile type that failed to delete. 
 Access the profile in question. Check the page URL and look for an ID starting with &quot;oty&quot; at the end. Copy the entire ID. 
 
 Open a case with the Okta Support.  NOTE: Reference this article in the support case for faster resolution.

Reference: Unable to Delete Custom Okta Profiles. More info: https://support.okta.com/help/s/article/unable-to-delete-custom-okta-profiles"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Incident Response. I am having an issue described in the article 'Troubleshooting Okta Email Delivery Issues'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """This 5-minute video explains how to track email delivery status in the Okta System Log and how to clear email bounces using the Okta API.  
   
 How to track email delivery events in the Okta System Log 
 The following steps explain how to use the Okta System Log to monitor email delivery for a specific user. 
 To identify all email delivery events for a specific user, use the following filter in the System Log: 
 target.id eq &quot;user@domain.com&quot; and eventType eq &quot;system.email.delivery&quot; 
 To identify failed email delivery events, use the following filter: 
 target.id eq &quot;user@domain.com&quot; and eventType eq &quot;system.email.delivery&quot; and outcome.result eq &quot;FAILURE&quot; 
 How to identify bounces in the Okta System Log 
 To identify a potential bounce, access the System Log and use the following filter: 
 target.id eq &quot;user@domain.com&quot; and eventType eq &quot;system.email.delivery&quot; and outcome.result eq &quot;FAILURE&quot; 
 
 Expand the event details down to  DebugData to check for a Provider Message. A Provider Message is typically present for bounces and provides additional details on why the message is considered bounced. 
 
 How to clear email bounces using an Okta API call 
 The following steps explain how to examine bounce details and clear the bounce using the Okta API. 
 Examine the Provider Message in the Debug Data . This message shows the exact reason the email is listed as bounced and may indicate an error with the recipient&#39;s email server that requires resolution to address broader delivery issues. Once the error or condition is cleared from the recipient&#39;s email server, clear the bounce from SendGrid using one of the following resources: 
 
 Unblocking an Email Address From the Okta Email Address Bounce List Using the API Remove bounced emails 
 
 NOTE: If the API call cannot be completed, contact Okta Support and include the email address that requires clearing. 
 Related References 
 Active Directory Activation Emails Not Sending Emails using custom email sender are not being received by gmail accounts Delivered, Bounced, Blocked, and Deferred Emails: What Does It All Mean? Unblocking an Email Address From the Okta Email Address Bounce List Using the API List of IP Addresses that Should be Allowlisted for Processing Email Delivery Email Delivery FAILURE: Bounce Due to &quot;451 Internal resource temporarily unavailable&quot;

Reference: Troubleshooting Okta Email Delivery Issues. More info: https://support.okta.com/help/s/article/Troubleshooting-EMail-Deliverability"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Incident Response. I am having an issue described in the article 'User Sign-in and Recovery Events in the Okta System Log'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Work with the System Log 
 Access the System Log 
 To access the System Log in both OCE and OIE, go to  Reports  &gt;  System Log .   
 View Events in the System Log 
 To view events in the System Log, type or paste a query into the  Search  field on the  System Log  page, and press  Enter . 
 To view sign-in events for a specific user, use the following query as an example. Replace the &lt;enter user id&gt; in this example with a user ID. 
 (actor . id eq &quot;&lt;enter user id&gt;&quot; or target . id eq &quot;&lt;enter user id&gt;&quot;) and ( (eventType eq &quot;user.session.start&quot;) or (eventType eq &quot;policy.evaluate_sign_on&quot;) or (eventType eq &quot;user.authentication.verify&quot;) or (eventType eq &quot;application.policy.sign_on.deny_access&quot;) or (eventType eq &quot;user.authentication.sso&quot;) or (eventType eq &quot;user.authentication.auth_via_mfa&quot;) or (eventType eq &quot;user.mfa.factor.activate&quot;) or (eventType eq &quot;system.push.send_factor_verify_push&quot;) or (eventType eq &quot;system.email.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_phone_verification_message&quot;) or (eventType eq &quot;system.voice.send_mfa_challenge_call&quot;) or (eventType eq &quot;system.voice.send_phone_verification_call&quot;) or (eventType eq &quot;system.email.password_reset.sent_message&quot;) or (eventType eq &quot;system.sms.send_password_reset_message&quot;) or (eventType eq &quot;system.voice.send_password_reset_call&quot;) or (eventType eq &quot;user.account.reset_password&quot;) or (eventType eq &quot;user.account.update_password&quot;) or (eventType eq &quot;system.email.account_unlock.sent_message&quot;) or (eventType eq &quot;system.sms.send_account_unlock_message&quot;) or (eventType eq &quot;system.voice.send_account_unlock_call&quot;) or (eventType eq &quot;user.account.unlock_token&quot;) or (eventType eq &quot;user.account.unlock&quot;) ) 
 To learn more about each event in this query, refer to the  Definitions  table below for more information.   
 Search for events by IP address 
 To view user sign-in events associated with a particular IP address, replace &lt;enter IP address here&gt; with an IP address. 
 (client.ipAddress eq &quot;&lt;enter ip address here&gt;&quot;) and ( (eventType eq &quot;user.session.start&quot;) or (eventType eq &quot;policy.evaluate_sign_on&quot;) or (eventType eq &quot;user.authentication.verify&quot;) or (eventType eq &quot;application.policy.sign_on.deny_access&quot;) or (eventType eq &quot;user.authentication.sso&quot;) or (eventType eq &quot;user.authentication.auth_via_mfa&quot;) or (eventType eq &quot;user.mfa.factor.activate&quot;) or (eventType eq &quot;system.push.send_factor_verify_push&quot;) or (eventType eq &quot;system.email.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_phone_verification_message&quot;) or (eventType eq &quot;system.voice.send_mfa_challenge_call&quot;) or (eventType eq &quot;system.voice.send_phone_verification_call&quot;) or (eventType eq &quot;system.email.password_reset.sent_message&quot;) or (eventType eq &quot;system.sms.send_password_reset_message&quot;) or (eventType eq &quot;system.voice.send_password_reset_call&quot;) or (eventType eq &quot;user.account.reset_password&quot;) or (eventType eq &quot;user.account.update_password&quot;) or (eventType eq &quot;system.email.account_unlock.sent_message&quot;) or (eventType eq &quot;system.sms.send_account_unlock_message&quot;) or (eventType eq &quot;system.voice.send_account_unlock_call&quot;) or (eventType eq &quot;user.account.unlock_token&quot;) or (eventType eq &quot;user.account.unlock&quot;) )   
 Search for user sign-in events by external session ID 
 To view user sign-in events associated with a particular user session, replace &lt;enter external session id here&gt; with an external session ID. 
 (authenticationContext.externalSessionId eq &quot;&lt;enter external session id here&gt;&quot;) and ( (eventType eq &quot;user.session.start&quot;) or (eventType eq &quot;policy.evaluate_sign_on&quot;) or (eventType eq &quot;user.authentication.verify&quot;) or (eventType eq &quot;application.policy.sign_on.deny_access&quot;) or (eventType eq &quot;user.authentication.sso&quot;) or (eventType eq &quot;user.authentication.auth_via_mfa&quot;) or (eventType eq &quot;user.mfa.factor.activate&quot;) or (eventType eq &quot;system.push.send_factor_verify_push&quot;) or (eventType eq &quot;system.email.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_phone_verification_message&quot;) or (eventType eq &quot;system.voice.send_mfa_challenge_call&quot;) or (eventType eq &quot;system.voice.send_phone_verification_call&quot;) or (eventType eq &quot;system.email.password_reset.sent_message&quot;) or (eventType eq &quot;system.sms.send_password_reset_message&quot;) or (eventType eq &quot;system.voice.send_password_reset_call&quot;) or (eventType eq &quot;user.account.reset_password&quot;) or (eventType eq &quot;user.account.update_password&quot;) or (eventType eq &quot;system.email.account_unlock.sent_message&quot;) or (eventType eq &quot;system.sms.send_account_unlock_message&quot;) or (eventType eq &quot;system.voice.send_account_unlock_call&quot;) or (eventType eq &quot;user.account.unlock_token&quot;) or (eventType eq &quot;user.account.unlock&quot;) )   
 Search for All Events Associated with an External Session ID 
 To view all events associated with a particular user session, replace &lt;enter external session id here&gt; with an external session ID. 
 (authenticationContext.externalSessionId eq &quot;&lt;enter external session id here&gt;&quot;) 
 View Logout Events for a User 
 To view user sign-out events associated with a particular user, replace &lt;enter user id&gt; with a user ID. 
 (actor . id eq &quot;&lt;enter user id&gt;&quot; or target . id eq &quot;&lt;enter user id&gt;&quot;) and ( (eventType eq &quot;user.session.end&quot;) or (eventType eq &quot;user.authentication.slo&quot;) )   
 View Events for Account Management 
 To identify any changes to authenticators associated with a particular user, replace &lt;enter user id&gt; with a user ID. 
 (actor . id eq &quot;&lt;enter user id&gt;&quot; or target . id eq &quot;&lt;enter user id&gt;&quot;) and ( (eventType eq &quot;user.mfa.factor.activate&quot;) or (eventType eq &quot;user.mfa.factor.deactivate&quot;) or (eventType eq &quot;user.mfa.factor.reset_all&quot;) or (eventType eq &quot;user.mfa.factor.suspend&quot;) or (eventType eq &quot;user.mfa.factor.unsuspend&quot;) or (eventType eq &quot;user.mfa.factor.update&quot;) )   
 Share a Link to System Log Reports 
 A link to a System Log query can be shared with team members for them to view the events in the System Log. 
 After running a query and viewing the events in the System Log, the link from the URL field of the browser can be copied and pasted into a message for team members. Here is an example of a link to the System Log. Replace the &lt;Okta org URL&gt; text with the organization&#39;s URL, and &lt;userID&gt; with the ID of the user being queried. 
 https : //&lt;Okta org URL&gt;/report/system_log_2?search=(actor . id+eq+&quot;&lt;userID&gt;&quot;)+and+(+ (eventType+eq+&quot;user.session.start&quot;)+or+(eventType+eq+&quot;policy.evaluate_sign_on&quot;)+or+ (eventType+eq+&quot;user.authentication.verify&quot;)+or+ (eventType+eq+&quot;application.policy.sign_on.deny_access&quot;)+or+ (eventType+eq+&quot;user.authentication.sso&quot;)+or+ (eventType+eq+&quot;user.authentication.auth_via_mfa&quot;)+or+ (eventType+eq+&quot;user.mfa.factor.activate&quot;)+or+ (eventType+eq+&quot;system.push.send_factor_verify_push&quot;)+or+ (eventType+eq+&quot;system.email.send_factor_verify_message&quot;)+or+ (eventType+eq+&quot;system.sms.send_factor_verify_message&quot;)+or+ (eventType+eq+&quot;system.sms.send_phone_verification_message&quot;)+or+ (eventType+eq+&quot;system.voice.send_mfa_challenge_call&quot;)+or+ (eventType+eq+&quot;system.voice.send_phone_verification_call&quot;)+or+ (eventType+eq+&quot;system.email.password_reset.sent_message&quot;)+or+ (eventType+eq+&quot;system.sms.send_password_reset_message&quot;)+or+ (eventType+eq+&quot;system.voice.send_password_reset_call&quot;)+or+ (eventType+eq+&quot;user.account.reset_password&quot;)+or+ (eventType+eq+&quot;user.account.update_password&quot;)+or+ (eventType+eq+&quot;system.email.account_unlock.sent_message&quot;)+or+ (eventType+eq+&quot;system.sms.send_account_unlock_message&quot;)+or+ (eventType+eq+&quot;system.voice.send_account_unlock_call&quot;)+or+ (eventType+eq+&quot;user.account.unlock_token&quot;)+or+ (eventType+eq+&quot;user.account.unlock&quot;)+)&amp;fromTime=2022-08-02T00%3A00%3A00Z&amp;toTime=2022-08-09T23%3A59%3A59Z&amp;locale=America%2FToronto&amp;limit=20&amp;view=list&amp;topLeftLongitude=-174.375&amp;topLeftLatitude=77.23507365492469&amp;bottomRightLongitude=177.18749999999997&amp;bottomRightLatitude=-44.84029065139799&amp;mapZoom=2 
 Event Scenarios 
 Troubleshoot Sign-ons 
 Sign in to Okta 
 Use this query to uncover issues with user sign-in attempts to Okta. 
 When a user signs in to Okta, the following sequence of events is observed: 
 Order Event Description 1 user.session.start This event is fired after the first authentication method is verified. 2 policy.evaluate_sign_on This event is fired after the Okta Sign-On Policy/Global Session Policy is evaluated and contains the result of the policy evaluation. 3 MFA events Optional. If a policy requires Multi-Factor Authentication (MFA), various MFA enrollment or verification-related events will be observed. See the Multi-Factor Authentication section for details on those events. 4 user.authentication.verify This event is fired after the user has successfully completed the sign-in flow. At this point, a valid session should have been established for the user. 
 Sample query 
 (actor . id eq &quot;&lt;enter user id&gt;&quot; or target . id eq &quot;&lt;enter user id&gt;&quot;) and ( (eventType eq &quot;user.session.start&quot;) or (eventType eq &quot;policy.evaluate_sign_on&quot;) or (eventType eq &quot;system.push.send_factor_verify_push&quot;) or (eventType eq &quot;system.email.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_phone_verification_message&quot;) or (eventType eq &quot;system.voice.send_mfa_challenge_call&quot;) or (eventType eq &quot;system.voice.send_phone_verification_call&quot;) or (eventType eq &quot;user.authentication.auth_via_mfa&quot;) or (eventType eq &quot;user.mfa.factor.activate&quot;) or (eventType eq &quot;user.authentication.verify&quot;) ) 
 Results 
 Here is a screenshot of the sample query results. The first event is at the bottom, and the last event is at the top. 
 
 Sign in to an app 
 Use this query to uncover issues with user sign-in attempts to apps. 
 There is no System Log event for when a user clicks an app tile to start the sign-in to that app. Instead, two sequences of events fire based on whether the sign-in to the app was successful or not. 
   
 Success In successful app sign-in attempts, the following events are triggered.   
 Order Event Description 1 All events in  Multifactor authentication Optional. If a policy requires MFA, various MFA enrollment or verification-related events will be observed. See the  Multifactor authentication  section for details on those events. 2 user.authentication.sso This event is fired after the user meets all the requirements to access the app. 
 Deny In unsuccessful app sign-in attempts, the following event is triggered. 
 Order Event Description 1 application.policy.sign_on.deny_access This event is fired if the user does not meet the requirements to access the app. 
 Sample query 
 (actor . id eq &quot;&lt;enter user id&gt;&quot; or target . id eq &quot;&lt;enter user id&gt;&quot;) and ( (eventType eq &quot;application.policy.sign_on.deny_access&quot;) or (eventType eq &quot;system.push.send_factor_verify_push&quot;) or (eventType eq &quot;system.email.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_phone_verification_message&quot;) or (eventType eq &quot;system.voice.send_mfa_challenge_call&quot;) or (eventType eq &quot;system.voice.send_phone_verification_call&quot;) or (eventType eq &quot;user.authentication.auth_via_mfa&quot;) or (eventType eq &quot;user.mfa.factor.activate&quot;) or (eventType eq &quot;user.authentication.sso&quot;) )   
 Results Here is a screenshot of the sample query&#39;s results. The first event is at the bottom, and the last event is at the top. 
 
   
 Review Multi-Factor Authentication Usage 
 Multi-Factor Authentication 
 Review these events to uncover issues with multi-factor authentication. 
 When the Sign-On Policy/Global Session Policy or app sign-on policy requires MFA, various MFA enrollment or verification-related events will be observed. All MFA factors/authenticators fire these events: 
 Order Event Description 1 user.authentication.auth_via_mfa This event is fired after the user verifies themselves using an MFA factor/authenticator. 2 user.mfa.factor.activate If a user does not have any MFA factors/authenticators enrolled, or is missing a required MFA factor/authenticator, the sign-in flow will force the user to enroll them. This event is fired after the user successfully enrolls an MFA factor/authenticator. 
 Additionally, some MFA factors/authenticators fire additional events to indicate where they are in the verification flow:   
 Event Description system.push.send_factor_verify_push When using the Okta Verify Push MFA factor/authenticator, this event is fired after Okta sends the push notification to the user’s device. system.email.send_factor_verify_message When using the Email MFA factor/authenticator, this event is fired after Okta sends the message with the one-time password (OTP) code by email. system.sms.send_factor_verify_message When authenticating with the Phone MFA factor/authenticator in SMS mode, this event is fired after Okta sends the message containing the OTP code by SMS. system.sms.send_phone_verification_message When enrolling the Phone MFA factor/authenticator in SMS mode, this event is fired after Okta sends the message containing the OTP code by SMS. system.voice.send_mfa_challenge_call When authenticating with the Phone MFA factor/authenticator in Voice Call mode, this event is fired after Okta sends the message containing the OTP code in a voice call. system.voice.send_phone_verification_call When enrolling Phone MFA factor/authenticator in Voice Call mode, this event is fired after Okta sends the message containing the OTP code in a voice call. 
 
 Review Account Changes 
 Self-service Password Reset 
 Review these events to uncover issues with user-initiated password resets. 
 When the user performs a self-service password reset (SSPR), the following sequence of events will be observed: 
 Order Event Description 1 One of the following: These events are fired after the email, SMS message, or voice call is sent to the user to initiate the SSPR flow. 2 user.account.reset_password This event is fired after Okta resets the user&#39;s password, after the email, SMS message or voice call are verified. The user’s password is reset to allow the user to change it. 3 user.account.update_password This event is fired after the user has successfully changed their password. 
 When the user completes the SSPR, they start a normal Okta sign-on flow. See the  Sign in to Okta  section for information about those events. 
 Sample query 
 (actor . id eq &quot;&lt;enter user id&gt;&quot; or target . id eq &quot;&lt;enter user id&gt;&quot;) and ( (eventType eq &quot;system.email.password_reset.sent_message&quot;) or (eventType eq &quot;system.sms.send_password_reset_message&quot;) or (eventType eq &quot;system.voice.send_password_reset_call&quot;) or (eventType eq &quot;system.push.send_factor_verify_push&quot;) or (eventType eq &quot;system.email.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_phone_verification_message&quot;) or (eventType eq &quot;system.voice.send_mfa_challenge_call&quot;) or (eventType eq &quot;system.voice.send_phone_verification_call&quot;) or (eventType eq &quot;user.authentication.auth_via_mfa&quot;) or (eventType eq &quot;user.account.reset_password&quot;) or (eventType eq &quot;user.account.update_password&quot;) )   
 Results 
 Here is a screenshot of the sample query&#39;s results. The first event is at the bottom, and the last event is at the top. 
 
   
 Self-service unlock 
 Review these events to uncover issues with user-initiated account unlock attempts. 
 When the user performs self-service unlock (SSU), the following sequence of events will be observed: 
 Order Event Description 1 One of the following: These events are fired after the email, SMS message, or voice call is sent to the user to initiate the SSU flow. 2 user.account.unlock_token This event is fired after Okta grants a recovery token to the user. The recovery token is used as part of the request that verifies the user’s security question. 3 user.account.unlock This event is fired after the user has successfully unlocked their account. 
 Sample query 
 (actor . id eq &quot;&lt;enter user id&gt;&quot; or target . id eq &quot;&lt;enter user id&gt;&quot;) and ( (eventType eq &quot;system.email.account_unlock.sent_message&quot;) or (eventType eq &quot;system.sms.send_account_unlock_message&quot;) or (eventType eq &quot;system.voice.send_account_unlock_call&quot;) or (eventType eq &quot;system.push.send_factor_verify_push&quot;) or (eventType eq &quot;system.email.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_factor_verify_message&quot;) or (eventType eq &quot;system.sms.send_phone_verification_message&quot;) or (eventType eq &quot;system.voice.send_mfa_challenge_call&quot;) or (eventType eq &quot;system.voice.send_phone_verification_call&quot;) or (eventType eq &quot;user.authentication.auth_via_mfa&quot;) or (eventType eq &quot;user.account.unlock_token&quot;) or (eventType eq &quot;user.account.unlock&quot;) )   
 Results 
 Here is a screenshot of the sample query&#39;s results. The first event is at the bottom, and the last event is at the top. 
 
   
 Definitions 
   
 Event Description actor . id Events that are published with a specific actor ID. application.policy.sign_on.deny_access A user is denied access to an application. policy.evaluate_sign_on Provides context on the values that are used and evaluated in the context of the Global Session Policy. system.email.account_unlock.sent_message Okta sends a system-generated account unlock email to the user when they request account unlocking. system.email.password_reset.sent_message Okta sends a system-generated password reset email to the user when they request a password reset. system.email.send_factor_verify_message Okta sends a system-generated verification email to the user when they sign in. system.push.send_factor_verify_push Okta sends a push notification to the user. system.sms.send_account_unlock_message Okta sends a system-generated account unlock text message to the user when they request account unlocking. system.sms.send_factor_verify_message Okta sends a system-generated verification text message to the user when they sign in. system.sms.send_password_reset_message Okta sends a system-generated password reset text message to the user when they request a password reset. system.sms.send_phone_verification_message Okta sends a system-generated one-time password text message to the user when they select the Phone authenticator and the SMS mode. system.voice.send_account_unlock_call Okta triggers a phone call to the user containing a one-time password when they request account unlocking. system.voice.send_mfa_challenge_call Okta triggers a phone call to the user containing a one-time password when they select the Phone authenticator and the Voice mode. system.voice.send_password_reset_call Okta triggers a phone call to the user containing a one-time password when they request a password reset. system.voice.send_phone_verification_call Okta triggers a phone call to the user containing a one-time password when they select the Phone authenticator and the Voice mode. user.account.reset_password The user reset their password. user.account.unlock The user’s account was unlocked. user.account.unlock_token The token that was issued for unlocking the user’s account. user.account.update_password The user updated their password. user.authentication.auth_via_mfa The user performed authentication with a multifactor authentication method. user.authentication.sso A user attempts a Single Sign-On (SSO) to an application managed in Okta. This event does not capture whether the SSO attempt is successful or has failed, because Okta cannot collect the subsequent authentication attempt status from the third-party service. user.authentication.verify The user was successfully verified. user.mfa.factor.activate An MFA factor/authenticator was activated. user.session.start Okta issues a session to a user who is authenticating. 
   
 Related References 
 For more information about the System Log, refer to the online help for the respective version of Okta: 
 Okta Classic Engine Okta Identity Engine

Reference: User Sign-in and Recovery Events in the Okta System Log. More info: https://support.okta.com/help/s/article/User-Signin-and-Recovery-Events-in-the-Okta-System-Log"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Incident Response. I am having an issue described in the article 'Determine When an Administrator Updated a Custom Email Template in Okta'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How is the custom email template update time determined? 
 Follow these steps to search the System Log for custom email template updates: 
 
 Navigate to the Okta Admin Console . 
 
 Go to Reports &gt; System Log . 
 
 Enter the following query into the search bar: 
 
 
 
 
 eventType eq &quot;system.email.template.update&quot;
 
 
 
 
 
 Press Enter or select the magnifying glass icon to search. 
 
 Review the search results to see the specific update events, as shown in the following image: 
 
 
 Related References 
 Event Types

Reference: Determine When an Administrator Updated a Custom Email Template in Okta. More info: https://support.okta.com/help/s/article/determine-when-an-administrator-updated-a-custom-email-template-in-okta"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Password Management. I am having an issue described in the article '''404 Page Not Found'' Error when Logging Out of the MuleSoft Anypoint Platform'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Access the MuleSoft admin portal. Navigate to  Access Management . 
 
 Locate the SAML settings and click  Edit . Locate the  SLO (Single Logout) field, type the full org name without any IDs, and save (for example, https://mycompany.okta.com ). Validate the log-out flow. It should now log users out and redirect them to the Okta dashboard. 
   
 Related References 
 How to Configure SAML 2.0 for MuleSoft - Anypoint Platform

Reference: ''404 Page Not Found'' Error when Logging Out of the MuleSoft Anypoint Platform. More info: https://support.okta.com/help/s/article/404-error-when-logging-out-of-MuleSoft-Anypoint-Platform"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Password Management. I am having an issue described in the article 'Authenticate to Okta Using a Matching Email or samAccountName'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How can users authenticate to Okta using a matching email or samAccountName? 
   
 Follow these steps to allow users to authenticate to Okta using an email or samAccountName when the values match in Active Directory(AD): 
 Go to Directory &gt; Directory Integrations in the Okta Admin Console and select the Active Directory integration. Select Provisioning &gt; To Okta and select Edit . 
 
 Change the Okta username format to Custom and enter the following expression:
 appuser.samAccountName+&quot;@&lt;domain.com&gt;&quot; 
 
 NOTE: Replace &lt;domain.com&gt; with the actual email domain. 
 
 If the UPN prefix does not match the email prefix or  samAccountName in Active Directory (AD), enable Just-In-Time (JIT) provisioning to allow users to log in using the UPN or UPN prefix.

Reference: Authenticate to Okta Using a Matching Email or samAccountName. More info: https://support.okta.com/help/s/article/authenticate-to-okta-using-a-matching-email-or-samaccountname"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Password Management. I am having an issue described in the article 'Add More Than 20 Identity Providers to an Okta Global Session Policy Rule'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How are more than 20 Identity Providers added to a Global Session Policy rule? 
 Perform the following steps to locate and select an Identity Provider that is not on the initial list. 
 Navigate to the Okta Admin Console . Go to Security &gt; Global Session Policy . Select an existing policy and edit or create a rule. Locate the Identity Providers section. Enter the specific name or a partial character string of the Identity Provider in the search field. 
 Okta populates the list with the relevant results matching the search query. The following examples illustrate how the search functionality filters Identity Provider (IdP) results in an environment with 22 providers named  IDP1 through IDP22 . 
 Searching for IDP displays only the first 20 created providers. Searching for 3 displays IDP3 and IDP13 . Searching for IDP2 displays IDP2 , IDP20 , IDP21 , and IDP22 .

Reference: Add More Than 20 Identity Providers to an Okta Global Session Policy Rule. More info: https://support.okta.com/help/s/article/how-to-add-more-than-20-idps-to-a-global-session-policy-rule"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Password Management. I am having an issue described in the article 'Download the Okta Verify Installer Programmatically'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How is the Okta Verify installer downloaded programmatically? 
 Call the artifact download endpoint using the GET method, replacing the &lt;Okta Domain&gt; parameter in the URL with the specific Okta domain for the organization. 
   
 To download the Windows GA version, execute the following request:
 GET https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=GA&amp;packageType=EXE 
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 To download the Windows EA version, execute the following request:
 GET https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=EA&amp;packageType=EXE 
 
 
 
 
 
 
 
 
 
 To download the macOS version, execute the following request using the required &lt;version&gt; and &lt;revision&gt; numbers:
 GET https://&lt;Okta Domain&gt;.okta.com/artifacts/OKTA_VERIFY_MACOS/&lt;version&gt;/&lt;revision&gt;.pkg 
 
 
 
 
 
 
 
 
 
 
 
 
 
 To automate the download using cURL, enable redirects with the  -L flag and specify an output file with -o by executing the following command:
 cURL -L &quot;https://&lt;Okta Domain&gt;.okta.com/api/v1/artifacts/WINDOWS_OKTA_VERIFY/download?releaseChannel=GA&amp;packageType=EXE&quot; \\
-o &lt;filename&gt;.exe 
 
 
 
 
 
 
 
 
 
 
 Related References 
 Rate Limit on /api/v1/artifacts* Endpoint

Reference: Download the Okta Verify Installer Programmatically. More info: https://support.okta.com/help/s/article/download-the-okta-verify-installer-programmatically"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Password Management. I am having an issue described in the article 'Force Sync Updates from Active Directory or LDAP to Okta'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How is a Force Sync performed to resolve profile update issues? 
   
 Before initiating a sync, verify that the application user profile contains the updated information from the directory. The following steps describe how to verify the attributes and trigger the synchronization.
 Navigate to the user profile. Locate the Additional Active Directory Attributes or Additional LDAP Attributes section. Find the associated attribute. If the attribute contains the updated information, proceed to the Force Sync steps. 
 
 NOTE: If the attribute in the  Additional Attributes section is not updated, a Force Sync will not resolve the issue. 
   
 The following steps outline how to trigger the update from the Okta Admin Console :
 Navigate to Directory &gt; Directory Integrations . Select the Active Directory or LDAP instance. Choose Provisioning &gt; To Okta . Scroll to the Okta Attribute Mappings section. Select Force Sync . 
 
 
 
 Allow several minutes for the process to complete, then check the user&#39;s Okta profile to verify that the attribute has been updated as expected. 
 
   
 NOTE: If  Force Sync does not resolve the issue, please open a Support Case for further troubleshooting.

Reference: Force Sync Updates from Active Directory or LDAP to Okta. More info: https://support.okta.com/help/s/article/force-updates-from-active-directory-to-okta"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Data Encryption. I am having an issue described in the article 'Enabling Org2Org Claims Sharing Encrypts SAML Responses for Okta Org2Org Applications'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Since the encryption of SAML responses when Claims Sharing is enabled is an  intentional security feature , there is no action to take to disable it. This behavior is designed to enhance the security of data exchanged between Okta organizations.

Reference: Enabling Org2Org Claims Sharing Encrypts SAML Responses for Okta Org2Org Applications. More info: https://support.okta.com/help/s/article/enabling-org2org-claims-sharing-encrypts-saml-responses-for-okta-org2org-applications"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Data Encryption. I am having an issue described in the article 'Changes to SAML App Vendor's SSO Certificate and Its Impact on Okta'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """When Does a Service Provider Certificate Replacement Require Changes in Okta? 
   
 The following scenarios require uploading the new SP certificate in Okta: 
 OIN apps that explicitly detail SP certificate upload requirements in their Setup Instructions Custom SAML apps configured for encrypted assertions, signed requests, or Single Logout (SLO). 
   
 
 Uploading a certificate to a custom SAML application 
 The following steps describe how to update a certificate for a custom SAML application. 
 Navigate to Applications &gt; Applications and select the application. Go to the General tab. Choose Edit in the SAML Settings section. Select Next to proceed to the Configure SAML page. In the SAML Settings section, click Show Advanced Settings . Locate the Signature Certificate field under SAML Request and upload the new file provided by the Service Provider. Select Next and then Finish . 
 NOTE: If the impact of a certificate replacement is unclear, contact Okta Support for further assistance. 
 
   
 The following image shows an example of an OIN application (Salesforce) that supports the SLO feature. 
 
   
 
 
   
 The following image shows an example of a custom SAML application&#39;s advanced settings that allow the upload of a Service Provider certificate. 
   
 
   
 Related References 
 Create SAML app integrations

Reference: Changes to SAML App Vendor's SSO Certificate and Its Impact on Okta. More info: https://support.okta.com/help/s/article/changes-to-saml-app-vendor-s-sso-certificate-and-its-impact-on-okta"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Data Encryption. I am having an issue described in the article 'How to Download Okta Identity Provider Metadata and SAML Signing Certificates'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """How are the IdP metadata and SAML signing certificate downloaded for a SAML app integration? 
   
 The following video and procedures describe three distinct methods for retrieving SAML configuration data tailored to the service provider&#39;s specific requirements. 
   
 
   
 Download metadata or the SAML signing certificate 
 This method allows for the direct download of the metadata file or the active signing certificate. 
 Navigate to the Sign On tab of the SAML application. In the SAML Signing Certificates section, select Actions for the active certificate. 
 
 Select Download certificate to save the file. Select View IdP metadata to open the metadata file in a new tab. Save the metadata page as an XML file from the browser. 
 NOTE: Right-click and save the metadata page as an XML file to avoid formatting issues that occur when copying and pasting into a text editor. 
   
 Obtain IdP details via View SAML setup instructions 
 This method provides a formatted page containing the Identity Provider Single Sign-On URL , Identity Provider Issuer , and the X.509 Certificate text for manual application configuration. 
 Navigate to the Sign On tab of the SAML application. Locate and select the View SAML setup instructions option on the right side of the page. Copy the Identity Provider Single Sign-On URL , Identity Provider Issuer , and the X.509 Certificate from the displayed page. 
 NOTE: The metadata can also be copied from the Optional section. 
 
 
   
 Obtain IdP details via the Sign On tab 
 Okta also displays the Identity Provider Single Sign-On URL ( Sign on URL ), the Identity Provider Issuer ( Issuer ), and the X.509 Certificate ( Signing Certificate ) on the  Sign On tab of the SAML application in the SAML 2.0 section under Metadata details .

Reference: How to Download Okta Identity Provider Metadata and SAML Signing Certificates. More info: https://support.okta.com/help/s/article/how-to-download-okta-identity-provider-metadata-and-saml-signing-certificates"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Data Encryption. I am having an issue described in the article 'Reasons An Okta Device Status May Change To Unmanaged'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Why do devices become unmanaged? 
 The management status of a device can change for several reasons. Administrators must review the following list to determine the exact cause of the unmanaged device status:  
   
 Potential Cause Action to Take 
 The end user did not log in with Fastpass after renewing the certificate. 
 
 Have the end user authenticate using Fastpass on the affected device. 
 For more information, see: FastPass Login is Required for Device to Show as Managed . 
 
 The end user&#39;s client certificate has expired, was revoked, or is no longer valid. 
 
 
 Remove the existing client certificate and issue a new one. 
 For more information, see:  Client certificates . 
 
 The end user has registered two devices with the exact same certificate in the same Okta organization. Certificates require a unique identifier per device within the same organization, as the certificate ID is bound to the device within the Universal Directory; this prevents users from reusing a given certificate on another device. 
 
 Remove the client certificate from one of the affected devices and issue a new one. 
 For more information, see: Client certificates . 
 
 Clock drift/time skew has caused the machine&#39;s time to fall out of sync with Okta&#39;s servers. 
 
 Ensure that the user&#39;s machine is synced to the correct Network Time Protocol (NTP) server, and that the device is set to automatically set the date and time. 
 For more information, see: Okta Verify Logs Showing the Error &quot;Authorization Error: ID Token expired&quot; . 
 
 When using Bring Your Own Certificate Authority (BYOCA), the certificate chain may become invalid, be revoked, or expire. 
 
 Upload a new certificate chain in the Admin Dashboard. 
 For detailed instructions, see: Use your own certificate authority for managed devices 
 
 The device&#39;s activation status has changed: 
 An administrator deactivates or deletes a user&#39;s device, and the end user does not re-register the device. An administrator changes the device status to Suspended or Deactivated in the Okta Admin Console by navigating to Directory &gt; Devices . 
 
 Correct the device&#39;s activation status: 
 If the device has been deactivated and subsequently deleted, the user can correct the management status by authenticating with Okta Verify on the device, using the managementHint or a client certificate. If the device has been deactivated or suspended but not deleted, the user cannot re-register it; it must be reactivated or fully deleted by an administrator. 
 For more information, see: Okta Verify Invalidated Device or Illegal Device Errors . 
 
 The authentication policy rules are misconfigured. 
 
 
 The Application Sign-On Policy (ASOP) requires additional configuration to effectively leverage a device&#39;s management status.  
 A comprehensive guide to the necessary configurations may be found here: How to Configure Authentication Policies for Device Management . 
 
 The user has not authenticated at least once with Okta Verify Push or Fastpass.  
   
 At least one Fastpass authentication (or Okta Verify Push, if using a mobile device) is required to bring the device into the Registered state. Once the device is registered, the Sign-In Widget (SIW) will silently probe the device for its Okta Verify installation, along with the client certificate or managementHint if the authentication policy requires device management. This probing cannot take place if the device is not yet registered. The device fails to meet the security requirements defined in the Device Assurance Policy. If an authentication policy leverages a Device Assurance Policy, users may not authenticate with it until they bring the device into compliance. 
 For BYOCA configurations, the Certificate Revocation List (CRL) cannot be reached. 
 
 If the client certificate cannot be identified as active in the CRL during the management attestation evaluation, Okta marks the device as not managed. The CRL must be publicly accessible. 
 For more information, see: How does the CA affect client certificate binding? . 
 
 After being issued a client certificate, the user does not complete a Fastpass authentication within 90 days. 
   
 When using Okta as a Certificate Authority (CA), Okta revokes the client certificate on the 91st day after issuance if the user fails to complete a successful Okta FastPass flow. 
 For more information, see:  Okta CA Client Certificate is Revoked after 90 Day of Issuance . 
   
 The Okta Verify application fails to run in the background on Android. 
 
 Okta Verify must maintain a persistent local web server. This requires additional configuration for Android. 
 For more information, see: 
 Okta Verify authentication issues when users sign in from WebView Okta Verify on Android Devices Error &quot;You do not have permission to perform the requested action&quot; 
 
 The Client Secret Keys for the Dynamic Simple Certificate Enrollment Protocol (SCEP) URL have expired. 
 
 Client certificates cannot be issued if the Client Secret Keys have expired. 
 For more information, see: Okta System Logs Showing the Error &quot;FAILURE: Error while issuing a ClientCertificate via delegated SCEP&quot; . 
 
 When using BYOCA, the end user&#39;s client certificate fails to match the private key on Windows devices. Okta Verify logs show the error: &quot; Failed to acquire private key for certificate [Thumbprint Value]: Error: 0x80090016 &quot; 
 Deploy a new client certificate to the machine. 
 An administrator deletes a managed device from the user profile in Okta, which invalidates the device management certificate. 
 
 A new certificate must be issued to the device before it can be recognized as Managed again.  
 For more information, see: How to Make a Device Managed Again . 
 
   
   
   
 Related References 
 Management attestation FAQ How to Get a List of All Managed and Unmanaged Devices in Okta System Logs How to Get a List of All Managed and Unmanaged Devices in Okta (via API) 
 Troubleshooting Management Attestation for Desktop Devices (OIE)

Reference: Reasons An Okta Device Status May Change To Unmanaged. More info: https://support.okta.com/help/s/article/causes-why-a-device-become-unmanaged"""
        },
    },
    {
        "inputs": {
            "question": "I need help with Data Encryption. I am having an issue described in the article 'Create a CA-Signed Certificate for Okta Palo Alto Networks SAML Applications'. What are the resolution steps?"
        },
        "outputs": {
            "answer": """Please follow the steps detailed at the following Palo Alto link to create a CA-signed certificate: Steps to configure CA-issued certificate and enable Validate Identity Provider Certificate on PAN-OS .   
 NOTE: Okta has created a script that performs the steps outlined in the above link.  The script can be found on this  GitHub page. Please note that the CSR still needs to be signed by a certificate authority; the script cannot automate this operation. 
   
 Related References 
 Configure a Certificate Authority

Reference: Create a CA-Signed Certificate for Okta Palo Alto Networks SAML Applications. More info: https://support.okta.com/help/s/article/How-to-create-a-CA-signed-certificate-for-Palo-Alto-Networks-SAML-Applications"""
        },
    },
]


def test_create_kba_dataset():
    """Create or update the KBA LangSmith dataset."""
    client = Client()

    existing = list(client.list_datasets(dataset_name=DATASET_NAME))
    if existing:
        dataset = existing[0]
        print(f"Dataset already exists: {DATASET_NAME} (id={dataset.id})")
    else:
        dataset = client.create_dataset(
            dataset_name=DATASET_NAME,
            description=DATASET_DESCRIPTION,
        )
        print(f"Created dataset: {DATASET_NAME} (id={dataset.id})")

    client.create_examples(
        dataset_id=dataset.id,
        examples=EXAMPLES,
    )
    print(f"Added {len(EXAMPLES)} examples to the dataset.")


if __name__ == "__main__":
    test_create_kba_dataset()
