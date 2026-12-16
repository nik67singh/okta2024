"""
Console-script entry point for running Locust load tests from an installed
tdi_ai_testing package.

`locust -f tdi_ai_testing/locust/locustfile.py` only works from a source
checkout — once installed via pip, the locustfiles live in site-packages and
that source-tree-relative path no longer exists on disk. This resolves each
locustfile's actual installed location and delegates to locust's own CLI.

Usage:
    tdi-locust run      [locust args...]
    tdi-locust deploy   [deploy args...]
    tdi-locust validate [path/to/load_profile.yml]
    tdi-locust refresh-cookie [--env ENV_NAME]
    tdi-locust generate-files
"""
import os
import subprocess
import sys
import shutil
from pathlib import Path

_LOCUST_DIR = Path(__file__).parent

_MODES = ["run", "deploy", "validate", "refresh-cookie", "generate-files", "help"]

_HELP = {
    "run": """\
tdi-locust run [locust args...]

Launches the Locust instance locally. Tests can be executed from the resulting
web UI.

If .env.locust isn't provided, `AGENT_NAME=<agent_name>` must be passed.

By default, this launches in standalone mode (no separate master and workers).
This differs from the instance deployed to ECS, which is always distributed.

To run locally in distributed mode (Docker Compose):
    tdi-locust run --distributed up [docker compose args...]
""",
    "deploy": """\
tdi-locust deploy [deploy args...]

Deploys the Locust instance to ECS. Automatically provisions infrastructure 
and builds the image.

If .env.locust isn't provided, `--agent <AGENT_NAME>` must be passed.

This can also be done through the locust-deploy.yml GitHub action, which is 
added by running:
    tdi-locust generate-files
""",
    "validate": """\
tdi-locust validate [path/to/load_profile.yml]

Validates the load profile against the schema. An explicit path is not needed
if .env.locust is provided with the correct LOCUST_BASE_DIR/LOCUST_CONFIG_PATH.
""",
    "refresh-cookie": """\
tdi-locust refresh-cookie [--env ENV_NAME]

Refreshes the session cookie for an agent. This is usually done automatically,
but may be necessary if test users are blocked by the agent.

If .env.locust isn't provided, `--agent <AGENT_NAME>` must be passed.
""",
    "generate-files": """\
tdi-locust generate-files

Generates template files for setting up the Locust framework:
locust/
├── load_profile.yml
├── query_methods.py
└── testdata/
    └── load_queries.json
.github/
 └── workflows/
     └── locust-deploy.yml
.env.locust.example
"""
}


def _run_help(args: list) -> None:
    if args:
        command = args[0]
        if command not in _MODES:
            sys.exit(f"✗ unknown command {command!r} — usage: tdi-locust {{{'|'.join(_MODES)}}} [args...]")
        text = _HELP.get(command)
        if text is None:
            sys.exit(f"tdi-locust {command}: no detailed help written yet.")
        print(text)
        sys.exit(0)

    print(f"Usage: tdi-locust {{{'|'.join(_MODES)}}} [args...]")
    print("Run `tdi-locust help <command>` for details on a specific command.")
    sys.exit(0)


def _run_locust(args: list) -> None:
    locustfile = _LOCUST_DIR / "locustfile.py"

    from locust.main import main as locust_main

    sys.argv = ["locust", "-f", str(locustfile), *args]
    locust_main()


def _run_deploy(args: list) -> None:
    script = _LOCUST_DIR / "deploy-locust.sh"
    result = subprocess.run(["bash", str(script), *args])
    sys.exit(result.returncode)


def _resolve_config_path(explicit: str | None) -> str:
    if explicit:
        return explicit
    agent_name = os.environ.get("AGENT_NAME", "external_cs")
    locust_base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust")
    return os.environ.get("LOCUST_CONFIG_PATH", f"{locust_base_dir}/load_profile.yml")


def _run_validate(args: list) -> None:
    from jsonschema.exceptions import ValidationError
    import yaml
    from .config_loader import load_profile

    config_path = _resolve_config_path(args[0] if args else None)
    try:
        profile = load_profile(config_path)
    except FileNotFoundError:
        sys.exit(f"✗ {config_path}: file not found")
    except yaml.YAMLError as exc:
        sys.exit(f"✗ {config_path}: invalid YAML — {exc}")
    except ValidationError as exc:
        path = ".".join(str(p) for p in exc.absolute_path) or "<root>"
        sys.exit(f"✗ {config_path}: schema error at {path} — {exc.message}")
    except ValueError as exc:
        sys.exit(f"✗ {config_path}: {exc}")

    print(f"✓ {config_path} is valid")
    print(f"  mode={profile['test_mode']}  environments={len(profile.get('environments', []))}  "
          f"rps_stages={len(profile.get('rps_stages', []))}  stress_stages={len(profile.get('stress_stages', []))}")


def _load_environment(config_path: str, env_name: str) -> dict:
    """Look up `env_name` in `config_path`'s `environments:` list."""
    import yaml

    with open(config_path) as f:
        profile = yaml.safe_load(f) or {}
    environments = profile.get("environments", []) or []
    env = next((e for e in environments if e.get("name") == env_name), None)
    if env is None:
        available = ", ".join(e.get("name", "") for e in environments) or "none configured"
        sys.exit(f"✗ environment {env_name!r} not found in {config_path} (available: {available})")
    return env


def _run_refresh_cookie(args: list) -> None:
    env_name = None
    if "--env" in args:
        idx = args.index("--env")
        try:
            env_name = args[idx + 1]
        except IndexError:
            sys.exit("✗ --env requires a value")
        args = args[:idx] + args[idx + 2:]

    config_path = os.environ.get("PROFILE_PATH") or _resolve_config_path(False)
    os.environ.setdefault("PROFILE_PATH", config_path)

    if env_name:
        env = _load_environment(config_path, env_name)
        # Mirrors refresh_cookie.py's own SECRET_NAME/COOKIE_NAME/AUTH_BASE_URL/
        # LOGIN_URL/LOGIN_FLOW overrides — each replaces the matching auth.* field for
        # this run only, falling back to it (the "default auth fields") when the
        # environment has no override.
        for env_key, override_var in (
            ("secret", "SECRET_NAME"),
            ("cookie_name", "COOKIE_NAME"),
            ("auth_base_url", "AUTH_BASE_URL"),
            ("login_url", "LOGIN_URL"),
            ("login_flow", "LOGIN_FLOW"),
        ):
            value = env.get(env_key)
            if value:
                os.environ[override_var] = value

    script = _LOCUST_DIR / "refresh_cookie.py"
    result = subprocess.run([sys.executable, str(script), *args])
    sys.exit(result.returncode)


def _run_generate_files(args: list) -> None:
    if not Path(".github/workflows").is_dir():
        print("✗ directory .github/workflows not found")
        sys.exit(1)

    try:
        shutil.copy(_LOCUST_DIR / "locust-deploy-hook.yml", ".github/workflows/locust-deploy.yml")
    except Exception as e:
        print(f"✗ could not create deploy hook: {e}")
        sys.exit(1)

    try:
        shutil.copytree(_LOCUST_DIR / "config_templates", "locust")
    except Exception as e:
        print(f"✗ could not create template files: {e}")
        sys.exit(1)

    try:
        shutil.copy(_LOCUST_DIR / ".env.locust.example", ".env.locust")
    except Exception as e:
        print(f"✗ could not create .env.locust: {e}")
        sys.exit(1)

    sys.exit(0)


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in _MODES:
        sys.exit(f"Usage: tdi-locust {{{'|'.join(_MODES)}}} [args...]")

    mode, args = sys.argv[1], sys.argv[2:]

    if mode == "help":
        _run_help(args)
    elif mode == "deploy":
        _run_deploy(args)
    elif mode == "validate":
        _run_validate(args)
    elif mode == "refresh-cookie":
        _run_refresh_cookie(args)
    elif mode == "generate-files":
        _run_generate_files(args)
    else:
        _run_locust(args)


if __name__ == "__main__":
    main()
