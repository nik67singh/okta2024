"""Run two real, dev-only standalone Locust engines for the local portal.

Requires TDI_LOCUST_RUNNERS with loopback origins and dedicated secret ARNs.
Uses existing project profiles/query implementations; never starts a test itself.
"""

import argparse
import copy
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

import yaml

PROJECTS = ("external_cs", "okta_one")
TERMINAL = {"completed", "stopped", "failed", "cancelled"}
SAFE_ENV = (
    "HOME", "PATH", "TMPDIR", "LANG", "LC_ALL", "AWS_PROFILE", "AWS_REGION",
    "AWS_DEFAULT_REGION", "AWS_CONFIG_FILE", "AWS_SHARED_CREDENTIALS_FILE",
    "AWS_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "SSL_CERT_FILE",
)


def runner_settings(value: str) -> dict:
    """Only this machine's loopback listeners, with one control secret per project."""
    try:
        settings = json.loads(value)
        if set(settings) != set(PROJECTS):
            raise ValueError
        ports, arns = set(), set()
        for entry in settings.values():
            url = urlsplit(entry["url"])
            arn = entry["secret_arn"]
            if (entry["url"] != f"http://127.0.0.1:{url.port}"
                    or url.scheme != "http" or url.hostname != "127.0.0.1"
                    or not url.port or url.path or url.query or url.fragment
                    or url.username is not None or url.password is not None
                    or not isinstance(arn, str) or not arn.startswith("arn:aws:secretsmanager:")
                    or arn in arns or url.port in ports):
                raise ValueError
            ports.add(url.port)
            arns.add(arn)
        return settings
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ValueError(
            "TDI_LOCUST_RUNNERS must contain both projects, distinct secret ARNs "
            "and distinct http://127.0.0.1:<port> origins."
        ) from None


def dev_profile(source: Path, project: str) -> dict:
    """Resolve dev before engine initialization, not after its cookie refresher starts."""
    with source.open() as stream:
        profile = copy.deepcopy(yaml.safe_load(stream))
    if profile["agent"]["slug"].replace("-", "_") != project:
        raise ValueError(f"Profile identity does not match {project}.")
    dev = next((e for e in profile.get("environments", []) if e.get("name") == "dev"), None)
    if not dev or urlsplit(dev.get("host", "")).scheme != "https":
        raise ValueError(f"{project} needs an explicit HTTPS dev environment.")
    profile["agent"]["host"] = dev["host"]
    profile["environments"] = [dev]
    auth = profile.setdefault("auth", {})
    if auth.get("method", "none") != "none":
        if not dev.get("secret") or not dev.get("login_url"):
            raise ValueError(f"{project} needs explicit dev secret and login URL overrides.")
        if (urlsplit(dev["login_url"]).scheme != "https"
                or urlsplit(dev["host"]).netloc != urlsplit(dev["login_url"]).netloc):
            raise ValueError(f"{project} dev login must use its dev target host.")
        for field in ("cookie_name", "auth_base_url", "login_url", "login_flow"):
            if field in dev:
                auth[field] = dev[field]
        auth["secret_name"] = dev["secret"]
        auth["use_static_cookie"] = bool(dev.get("use_static_cookie", False))
    profile["test_mode"] = "stress"
    profile["one_shot"] = False
    profile["stress_stages"] = [{"duration": 30, "users": 1, "spawn_rate": 1}]
    profile["rps_stages"] = [{"target_rps": 1, "ramp_seconds": 1, "hold_seconds": 29}]
    profile.setdefault("ip_spoofing", {})["spoof"] = False
    pool = profile.setdefault("worker_pool", {})
    pool.update(expected_workers=1, max_users_per_worker=1)
    # Older samples put the total cap here; the current schema accepts it only in guardrails.
    pool.pop("max_total_users", None)
    profile.setdefault("distributed", {})["worker_replicas"] = 1
    profile.setdefault("guardrails", {}).update(max_duration=30, max_total_users=1)
    reporting = profile.setdefault("reporting", {})
    if not reporting.get("bucket"):
        raise ValueError(f"{project} needs an explicit report bucket.")
    reporting.update(prefix="test-results", generate_reports=True)
    reporting["slack"] = {"mode": "disabled", "send_on_start": False}
    return profile


def child_environment(source: Path, asset_dir: Path, profile: Path, arn: str) -> dict:
    """Do not inherit auto-start, target-auth or dotenv overrides from another run."""
    env = {key: os.environ[key] for key in SAFE_ENV if key in os.environ}
    if not env.get("AWS_REGION"):
        raise ValueError("Set AWS_REGION explicitly before starting local runners.")
    env.update(
        PYTHONPATH=str(source), PYTHON_DOTENV_DISABLED="1",
        TDI_LOCUST_LOCAL_CONFIG_ONLY="1", TDI_LOCUST_PORTAL_SECRET_ARN=arn,
        LOCUST_BASE_DIR=str(asset_dir), LOCUST_CONFIG_PATH=str(profile),
        QUERIES_PATH=str(asset_dir / "testdata" / "load_queries.json"),
        QUERY_METHODS_PATH=str(asset_dir / "query_methods.py"), AUTH_CACHE_FILE=os.devnull,
    )
    return env


def can_stop(children: dict, status) -> bool:
    """Never terminate an accepted run or report finalization just to close the helper."""
    for project, child in children.items():
        if child.poll() is not None:
            continue
        try:
            run = status(project).get("run")
        except Exception:
            print(f"Cannot confirm {project} is idle; leaving owned runners running.", flush=True)
            return False
        if run and run.get("state") not in TERMINAL:
            print(f"{project} is active/finalizing; stop it in the portal first.", flush=True)
            return False
    return True


def stop_children(children: dict) -> None:
    for child in children.values():
        if child.poll() is None:
            child.send_signal(signal.SIGINT)
    for child in children.values():
        try:
            child.wait(timeout=20)
        except subprocess.TimeoutExpired:
            print(f"Owned runner PID {child.pid} has not exited; not force-killing it.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--framework-source", required=True, type=Path)
    parser.add_argument("--runner-python", required=True, type=Path)
    parser.add_argument("--external-cs-profile", required=True, type=Path)
    parser.add_argument("--okta-one-profile", required=True, type=Path)
    args = parser.parse_args()
    source = args.framework_source.resolve()
    # Keep the venv symlink path: resolving it would select the system interpreter.
    python = args.runner_python.absolute()
    settings = runner_settings(os.getenv("TDI_LOCUST_RUNNERS", ""))
    profiles = {"external_cs": args.external_cs_profile.resolve(), "okta_one": args.okta_one_profile.resolve()}
    prepared = {project: dev_profile(path, project) for project, path in profiles.items()}
    if not (source / "tdi_ai_testing/locust/portal_api.py").is_file():
        raise ValueError("Select framework source containing the native portal API.")
    if not any(
        "TDI_LOCUST_LOCAL_CONFIG_ONLY" in (source / "tdi_ai_testing/locust" / name).read_text()
        for name in ("s3.py", "locustfile.py")
    ):
        raise ValueError("Select framework source supporting local-only configuration.")
    # Fail before launching either engine if a listener is already using a selected port.
    for entry in settings.values():
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", urlsplit(entry["url"]).port))
    runtime = Path(tempfile.mkdtemp(prefix="tdi-local-locust-"))
    children = {}
    try:
        for project, profile in prepared.items():
            directory = runtime / project
            directory.mkdir(mode=0o700)
            path = directory / "load_profile.yml"
            path.write_text(yaml.safe_dump(profile))
            env = child_environment(source, profiles[project].parent, path, settings[project]["secret_arn"])
            env["AGENT_NAME"] = project
            subprocess.run(
                [str(python), "-m", "tdi_ai_testing.locust.cli", "validate", str(path)],
                cwd=directory, env=env, check=True, timeout=30,
            )
        for project in PROJECTS:
            directory = runtime / project
            env = child_environment(source, profiles[project].parent, directory / "load_profile.yml", settings[project]["secret_arn"])
            env["AGENT_NAME"] = project
            with (directory / "runner.log").open("w") as log:
                children[project] = subprocess.Popen(
                    [str(python), "-m", "tdi_ai_testing.locust.cli", "run", "--web-host", "127.0.0.1",
                     "--web-port", str(urlsplit(settings[project]["url"]).port), "--stop-timeout", "10"],
                    cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            print(f"{project}: PID {children[project].pid}; private logs {directory / 'runner.log'}", flush=True)
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from tdi_portal import locust_runner
        print("Idle engines started; wait for readiness in the portal. No test was submitted.", flush=True)
        print("Ctrl+C stops only these children, after confirming they are idle/terminal.", flush=True)
        reported_exits = set()
        while True:
            try:
                time.sleep(1)
                for project, child in children.items():
                    if child.poll() is not None and project not in reported_exits:
                        reported_exits.add(project)
                        print(f"{project} exited; inspect its private runner.log.", flush=True)
                if len(reported_exits) == len(children):
                    raise RuntimeError("Both local runners exited; inspect the retained logs.")
            except KeyboardInterrupt:
                if can_stop(children, locust_runner.get_status):
                    stop_children(children)
                    break
    finally:
        print(f"Retaining private runner files and logs at {runtime}.", flush=True)


if __name__ == "__main__":
    main()
