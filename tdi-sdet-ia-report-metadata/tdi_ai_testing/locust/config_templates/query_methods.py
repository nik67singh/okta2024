# Fill out send_query to define how test users will query the agent.
# For best results, set catch_response=True on each request, and pass the
# metadata dict as part of the payload. For a successful response, call
# response.success(), and for a failure, call response.failure(details).
# To improve reporting, set the name of the request to the endpoint. Any
# extra reporting details should be placed in [].

# Example request:
# payload = {
#     "message": query["query"],
#     "metadata": metadata,
# }
# headers = {
#     "accept": "application/json",
#     "content-type": "application/json",
#     **({"X-Forwarded-For": spoofed_ip} if spoofed_ip else {}),
# }
# with client.post(
#     config["endpoints"]["your_endpoint"],
#     json=payload,
#     headers=headers,
#     catch_response=True,
#     name=config["endpoints"]["your_endpoint"],
# ) as response:
#       success = response.status_code == 201
#       if not success:
#           response.failure(f"HTTP {response.status_code}")
#       else:
#           response.success()

# For TTFT tracking, add a request following this format. Make sure it
# adheres to this template, or else reports may double-count requests:
# client.request_event.fire(
#     request_type="TTFT",
#     name=f"{config["endpoints"]["your_endpoint"]} [ttft]",
#     response_time=(first_token_ts - stream_start) * 1000.0,
#     response_length=0,
#     context={},
#     exception=None,
# )

import requests

def send_query(
    client: requests.Session,
    config: dict,      # Full config file
    query: dict,       # Selected query
    logged: int,       # Number of users sending logs
    spoofed_ip: str,   # Spoofed IP of the user, if IP spoofing is enabled
    metadata: dict,    # Metadata to attach to the payload: {"metadata": metadata}
) -> None:
    """Sends queries to the agent."""
    ...
