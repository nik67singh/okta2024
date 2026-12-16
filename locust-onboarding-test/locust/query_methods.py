# Fill out combined_send_query to define how test users will query the agent.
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

# To support sending queries in RPS simple and stress modes (not in the
# default deployment), uncomment the method signatures below. The same 
# general rules apply, except RPS simple also needs
# collector.record(response.elapsed.total_seconds() * 1000, success) # after a request

import requests

def combined_send_query(
    client: requests.Session,
    config: dict,      # Full config file
    query: dict,       # Selected query
    logged: int,       # Number of users sending logs
    spoofed_ip: str,   # Spoofed IP of the user, if IP spoofing is enabled
    metadata: dict,    # Metadata to attach to the payload: {"metadata": metadata}
) -> None:
    """Sends queries to the agent."""
    payload = {
        "message": query["query"],
        "metadata": metadata,
    }
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        **({"X-Forwarded-For": spoofed_ip} if spoofed_ip else {}),
    }
    with client.post(
        config["endpoints"]["chat"],
        json=payload,
        headers=headers,
        catch_response=True,
        name=config["endpoints"]["chat"],
    ) as response:
        success = response.status_code == 201
        if not success:
            response.failure(f"HTTP {response.status_code}")
        else:
            response.success()

# ---- NOT needed if running only the default deployment ----

# def stress_send_query(
#     client: requests.Session,
#     config: dict,      # Full config file
#     query: dict,       # Selected query
#     endpoint: str,     # Overridden endpoint
#     spoofed_ip: str,   # Spoofed IP of the user, if IP spoofing is enabled
#     metadata: dict,    # Metadata to attach to the payload: {"metadata": metadata}
# ) -> None:
#     """Called in stress mode."""
#     ...

# from tdi_ai_testing.locust.stage_stats import StageStatsCollector
# def rps_simple_send_query(
#     client: requests.Session,
#     config: dict,                    # Full config file
#     query: dict,                     # Selected query
#     collector: StageStatsCollector,  # Stats collector
#     metadata: dict,                  # Metadata to attach to the payload: {"metadata": metadata}
# ) -> None:
#     """Called in RPS simple mode. NOT needed if running only the default deployment."""
#     ...