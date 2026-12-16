import asyncio

from okta.tdi.external.common.http import fetch_json, http_client


# all info below is fake and synthesized for testing purposes only, and does not correspond to any real person or entity
TEXT = """
Per your request, we have updated the staging validator to include IP addresses within the compliance schema. 
Furthermore, we isolated the underlying synchronization issue down to the integration layer connecting your legacy 
On-Premises Active Directory environment with the cloud. During the tenant rollover, 
the system encountered token format mismatches when passing claims from the Okta Identity Engine through to Auth0 endpoints using the SAML 2.0 protocol.
The token was sk_12345678900987654321, which did not conform to the expected JWT structure, causing the authentication flow to fail.
The core parser has now been updated to ensure that these federation metadata headers are properly normalized before the payload reaches the core database cluster.
The database successfully ingested the record for Jonathan R. Bennett, a representative of Horizon Logistics Global. 
His profile was processed under account number ACT-8829-10294, utilizing the contact email jbennett@horizonlog.example.com and telephone number +1 (555) 234-8901. 
For network and identity verification testing, his record included the assigned static IP address of 192.0.2.45, the social security number 900-12-8473, and the password string Tr4vel_B00k!99. 
The cryptographic layer successfully hashed the credential and logged the network origin without throwing an escape token error.
The pipeline immediately followed this by processing Elena Vance-Mendoza from Apex Financial Partners. 
Her staging profile was assigned account number ACT-4410-99281 and linked to the communication endpoints e.vance@apexfin.example.org and +1 (555) 876-5432. 
The system securely mapped her network connection from IP address 192.0.2.112, verified her simulated identity number 900-45-1192, 
and validated the temporary entry credential K33p_It_S3cur3# into the encrypted storage block.
"""


async def guard_mask(url: str):
    try:
        endpoint = f"{url}/v1/guard/mask"
        response = await fetch_json(endpoint, payload={
            "text": TEXT
        }, timeout=3600)
        print("Input Direction:")
        print(f"- Blocked: {response['is_input_blocked']}")
        print(f"- Text: {response['input_masked']}")
        print("Output Direction:")
        print(f"- Blocked: {response['is_output_blocked']}")
        print(f"- Text: {response['output_masked']}")
    finally:
        await http_client().close()


if __name__ == "__main__":
    asyncio.run(guard_mask("http://localhost:8082"))
