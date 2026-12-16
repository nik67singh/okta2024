from python_on_whales import docker
from python_on_whales.exceptions import DockerException
import boto3
from botocore.exceptions import ClientError, NoCredentialsError, ProfileNotFound
from pathlib import Path
from urllib.parse import urlparse

from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.console import print_error, print_success, print_warning

def status_main(args) -> None:
    has_failures = False
    agent_env_vars: dict[str, str] | None = None

    try:
        check_docker_connectivity()
    except Exception as e:
        print_error(f"Docker: FAILED - {e}")
        has_failures = True
    else:
        print_success("Docker: OK")

    try:
        agent_env_vars = get_agent_env_vars()
        check_aws_connectivity(agent_env_vars)
    except Exception as e:
        print_error(f"AWS: FAILED - {e}")
        has_failures = True
    else:
        print_success("AWS: OK")

    if agent_env_vars is None:
        print_warning("MCP Local Overrides: not checked - agent .env is unavailable.")
    elif has_local_mcp_url_overrides(agent_env_vars):
        print_success("MCP Local Overrides: OK")
    else:
        print_warning("MCP Local Overrides: not configured - remote MCP servers will be used. Configure the LOCAL_MCP_URL_OVERRIDES variable in the agent .env if you want to use local MCP servers.")

    if agent_env_vars is None:
        print_warning("DB Sync Source: not checked - agent .env is unavailable, so no syncing will be possible.")
    else:
        try:
            check_dev_db_url(agent_env_vars)
        except Exception as e:
            print_warning(f"DB Sync Source: {e} No syncing will be possible.")
        else:
            print_success("DB Sync Source: OK")

    try:
        check_vscode_debug_config()
    except Exception as e:
        print_warning(f"VS Code Debugger: not configured - {e}")
    else:
        print_success("VS Code Debugger: OK")

    try:
        last_sync = check_db_sync_status()
    except Exception as e:
        print_error(f"DB Sync: FAILED - {e}")
        has_failures = True
    else:
        print_success(f"DB Sync: OK - last synced at {last_sync}")

    if has_failures:
        return


def check_docker_connectivity() -> None:
    try:
        docker.ps()
    except DockerException:
        raise Exception("Failed to connect to Docker. Please ensure Docker is running.")


def get_agent_env_vars() -> dict[str, str]:
    env_path = OktaOneConfig().get_agent_env_path()
    if not env_path or not env_path.is_file():
        raise Exception("Agent .env not found. Run 'okta-one dev bootstrap' first.")

    return OktaOneConfig.read_env_file(env_path)


def check_aws_connectivity(env_vars: dict[str, str]) -> None:
    aws_profile = env_vars.get("AWS_PROFILE")
    aws_region = env_vars.get("AWS_REGION")
    if not aws_profile or not aws_region:
        raise Exception("Missing AWS_PROFILE or AWS_REGION in the agent .env.")

    try:
        session = boto3.Session(profile_name=aws_profile, region_name=aws_region)
        session.client("sts").get_caller_identity()
    except ProfileNotFound:
        raise Exception(f"AWS profile '{aws_profile}' was not found.")
    except NoCredentialsError:
        raise Exception("No AWS credentials found. Run 'aws sso login' and try again.")
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "Unknown")
        raise Exception(f"Could not validate AWS credentials ({code}). Run 'aws sso login' and try again.")


def has_local_mcp_url_overrides(env_vars: dict[str, str]) -> bool:
    return bool((env_vars.get("LOCAL_MCP_URL_OVERRIDES") or "").strip())


def check_dev_db_url(env_vars: dict[str, str]) -> None:
    dev_db_url = (env_vars.get("DEV_DB_URL") or "").strip()
    if not dev_db_url:
        raise Exception("DEV_DB_URL is not set in the agent .env.")

    parsed = urlparse(dev_db_url)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise Exception("DEV_DB_URL must use a postgresql:// connection string.")

    if not parsed.hostname or not parsed.username or not parsed.password:
        raise Exception("DEV_DB_URL is invalid; it must include a host, user, and password.")


def check_vscode_debug_config() -> None:
    # status.py lives at <workspace>/okta_one_cli/src/okta_one_cli/commands/dev_commands/status.py,
    # so the workspace root (which holds .vscode/) is 5 levels up.
    launch_config_path = Path(__file__).resolve().parents[5] / ".vscode" / "launch.json"
    if not launch_config_path.is_file():
        raise Exception(
            "workspace .vscode/launch.json was not found. Add the debug launch configurations from okta_one_cli/README.md."
        )

    try:
        launch_config = launch_config_path.read_text(encoding="utf-8")
    except OSError as e:
        raise Exception(f"could not read .vscode/launch.json ({e}).")

    required_config_names = (
        '"name": "Docker: Attach to Agent"',
        '"name": "Docker: Attach to API"',
    )
    missing_configs = [config_name for config_name in required_config_names if config_name not in launch_config]
    if missing_configs:
        raise Exception(
            "missing Docker: Attach to Agent and/or Docker: Attach to API in .vscode/launch.json. "
            "Add them from okta_one_cli/vscode_config/launch.json as described in okta_one_cli/README.md."
        )


def check_db_sync_status() -> str:
    config_data = OktaOneConfig().load()
    last_sync = config_data.get("db_last_sync") or config_data.get("db_last_sync ")
    if not last_sync:
        raise Exception("Local database has not been synced yet. Run 'okta-one dev launch --db-sync'.")

    return str(last_sync)


