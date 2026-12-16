"""
Generic Locust load test for any chat agent.

Staged stress test: 10 → 50 → 100 concurrent users, 5 minutes per stage.

Run locally (web UI at http://localhost:8089):
    locust -f sample_agent_tests/performance/locustfile.py \
           --host https://your-agent-api.example.com

Headless:
    locust -f sample_agent_tests/performance/locustfile.py \
           --host https://your-agent-api.example.com \
           --headless --users 20 --spawn-rate 2 --run-time 2m

Dynamic endpoint and message can be set via the web UI start-test form
or via environment variables LOCUST_ENDPOINT and LOCUST_MESSAGE.
"""

import random
import uuid

from locust import HttpUser, between, events, task
from locust import LoadTestShape

# ---------------------------------------------------------------------------
# Default queries — replace with prompts relevant to your agent
# ---------------------------------------------------------------------------
QUERIES = [
    "How do I reset my password?",
    "What is single sign-on?",
    "How do I add a new application?",
    "What browsers are supported?",
    "How do I contact support?",
]

RATE_LIMIT_PHRASES = [
    "rate limit",
    "too many requests",
    "try again later",
    "quota exceeded",
]


# ---------------------------------------------------------------------------
# Custom args — appear in the web UI start-test modal
# ---------------------------------------------------------------------------

@events.init_command_line_parser.add_listener
def _(parser, **_):
    parser.add_argument(
        "--endpoint",
        type=str,
        default="/v1/chat/wait",
        help="API path to POST to (e.g. /v1/chat/wait)",
        env_var="LOCUST_ENDPOINT",
        include_in_web_ui=True,
    )
    parser.add_argument(
        "--message",
        type=str,
        default="",
        help="Fixed message (blank = pick randomly from QUERIES list)",
        env_var="LOCUST_MESSAGE",
        include_in_web_ui=True,
    )


# ---------------------------------------------------------------------------
# Hide Locust Cloud tab from the web UI
# ---------------------------------------------------------------------------

_HIDE_CLOUD_SCRIPT = """<script>
(function(){
  function _hide(){
    document.querySelectorAll('a[href*="locust.cloud"]').forEach(function(a){
      var p = a.closest('li') || a.closest('[class*="nav"]') || a.parentElement;
      (p || a).style.display = 'none';
    });
  }
  _hide();
  new MutationObserver(_hide).observe(document.documentElement,{childList:true,subtree:true});
})();
</script>"""


@events.init.add_listener
def on_locust_init(environment, **_):
    if environment.web_ui is None:
        return

    @environment.web_ui.app.after_request
    def _remove_cloud_tab(response):
        if "text/html" in (response.content_type or ""):
            body = response.get_data(as_text=True)
            if "</body>" in body:
                response.set_data(body.replace("</body>", f"{_HIDE_CLOUD_SCRIPT}</body>", 1))
        return response


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------

class ChatUser(HttpUser):
    wait_time = between(1, 3)

    @task
    def send_chat_message(self):
        opts = self.environment.parsed_options
        endpoint = getattr(opts, "endpoint", "/v1/chat/wait") or "/v1/chat/wait"
        custom_msg = getattr(opts, "message", "")
        query = custom_msg if custom_msg else random.choice(QUERIES)

        payload = {
            "message": query,
            "conversation_id": str(uuid.uuid4()),
        }
        headers = {"Content-Type": "application/json"}

        with self.client.post(endpoint, json=payload, headers=headers, name=endpoint, catch_response=True) as resp:
            text = resp.text.lower()
            if any(phrase in text for phrase in RATE_LIMIT_PHRASES):
                resp.failure(f"Rate limited: {resp.text[:120]}")
            elif resp.status_code >= 500:
                resp.failure(f"Server error {resp.status_code}: {resp.text[:120]}")
            else:
                resp.success()


# ---------------------------------------------------------------------------
# Load shape
# ---------------------------------------------------------------------------

class StressTestShape(LoadTestShape):
    """Staged ramp: low → medium → high, then hold."""

    stages = [
        {"duration": 60,  "users": 10,  "spawn_rate": 2},
        {"duration": 180, "users": 50,  "spawn_rate": 5},
        {"duration": 480, "users": 100, "spawn_rate": 10},
        {"duration": 780, "users": 100, "spawn_rate": 10},
    ]

    def tick(self):
        run_time = self.get_run_time()
        for stage in self.stages:
            if run_time <= stage["duration"]:
                return stage["users"], stage["spawn_rate"]
        return None
