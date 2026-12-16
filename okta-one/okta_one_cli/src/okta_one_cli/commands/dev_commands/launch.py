import readline  # noqa: F401  # enables arrow-key/line editing for console.input()
from python_on_whales import docker
from python_on_whales.exceptions import NoSuchContainer, DockerException
import boto3
from botocore.exceptions import ClientError, NoCredentialsError, ProfileNotFound
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.console import console, print_dim, print_error, print_success, print_warning, prompt_yes_no
from okta_one_cli.helpers.token import load_access_token
import subprocess
import psycopg
import json
import httpx
from urllib.parse import urlparse


API_CONTAINER_NAME = "okta-one-api"
AGENT_CONTAINER_NAME = "okta-one-agent"
REDIS_CONTAINER_NAME = "okta-one-redis"
POSTGRES_CONTAINER_NAME = "okta-one-postgresql"
FRONTEND_CONTAINER_NAME = "okta-one-frontend"
DOCKER_DESKTOP_HOST = "host.docker.internal"

RUNTIME_CONFIG_DIR = "dev-launch-runtime"

AGENT_BASE_IMAGE = "python:3.12-slim"
API_BBASE_IMAGE = "python:3.12-slim"
POSTGRES_MAJOR_VERSION = "17"
POSTGRES_IMAGE = f"pgvector/pgvector:pg{POSTGRES_MAJOR_VERSION}"
POSTGRES_VOLUME = "okta-one-pgdata-pg17"
REDIS_IMAGE = "redis:alpine"
FRONTEND_IMAGE = "node:22.23.4-alpine"

# Named volumes and images created by `dev launch`, used by `stop --clean` to fully reset local state.
MANAGED_VOLUMES = [
    POSTGRES_VOLUME,
    "okta-one-pip-cache",
    "okta-one-langgraph-api",
    "okta-one-agent-aws-cache",
    "okta-one-uv-cache",
    "okta-one-api-venv",
    "okta-one-root-node-modules",
    "okta-one-frontend-node-modules",
]
MANAGED_IMAGES = [AGENT_BASE_IMAGE, API_BBASE_IMAGE, POSTGRES_IMAGE, REDIS_IMAGE, FRONTEND_IMAGE]

# LangGraph runtime tables — these hold checkpoints/threads/runs/cron state that
# belong to the dev environment's live agent runtime, not the skills/tool config
# seed data we want locally. Excluded from the RDS -> local Postgres dump.
DB_SYNC_EXCLUDED_TABLES = [
    "alembic_version",
    "assistant",
    "assistant_versions",
    "checkpoint_blobs",
    "checkpoint_delete_queue",
    "checkpoint_writes",
    "checkpoints",
    "cron",
    "run",
    "schema_migrations",
    "thread",
    "thread_ttl",
]

FASTEMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
SPACY_MODEL_NAME = "en_core_web_md"

# Env vars that are entirely determined by the docker network topology managed
# by this script. Bootstrap must not prompt for or store these — their values
# are injected directly when launching containers.
AGENT_DOCKER_ENV: dict[str, str] = {
    "LOCAL_DB_HOST": DOCKER_DESKTOP_HOST,
    "LOCAL_DB_PORT": "5433",
    "LOCAL_DB_USER": "agent",
    "LOCAL_DB_PASS": "localdev",
    "LOCAL_DB_NAME": "agent",
    "IDGW_BASE_URL": f"http://{DOCKER_DESKTOP_HOST}:8000",
    "LANGGRAPH_DEV_URL": "http://localhost:2024",
}

API_DOCKER_ENV: dict[str, str] = {
    "REDIS_HOST": DOCKER_DESKTOP_HOST,
    "REDIS_PORT": "6379",
    "REDIS_SSL": "false",
    "REDIS_DB": "0",
    "LANGGRAPH_API_URL": f"http://{DOCKER_DESKTOP_HOST}:2024/",
    "DEBUG": "true",
    "ENABLE_DOCS": "true",
    "LOG_JSON": "false",
    "CORS_ORIGINS": '["http://localhost:3000","http://127.0.0.1:3000"]',
    "FRONTEND_URL": "http://localhost:3000",
}

DOCKER_MANAGED_VARS: frozenset[str] = frozenset(AGENT_DOCKER_ENV) | frozenset(API_DOCKER_ENV)
LAUNCH_TARGETS = ("agent", "api", "frontend")


def _resolve_root_dir():
    # launch.py lives at <repo>/okta_one_cli/src/okta_one_cli/commands/dev_commands/launch.py — root is 5 levels up
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".."))


def _resolve_runtime_config_dir() -> str:
    return os.path.join(str(OktaOneConfig().path.parent), RUNTIME_CONFIG_DIR)


def _agent_env_vars() -> dict[str, str]:
    path = OktaOneConfig().get_agent_env_path()
    if not path or not path.is_file():
        raise Exception("Agent .env not found. Run 'okta-one dev bootstrap' to set its path.")
    return OktaOneConfig.read_env_file(path)


def _api_env_vars() -> dict[str, str]:
    path = OktaOneConfig().get_api_env_path()
    if not path or not path.is_file():
        raise Exception("API .env not found. Run 'okta-one dev bootstrap' to set its path.")
    return OktaOneConfig.read_env_file(path)


def verify_aws_session(env_vars: dict[str, str] | None = None) -> boto3.Session:
    """Validate AWS SSO credentials/session, raising a clear error if invalid."""
    env_vars = env_vars if env_vars is not None else _agent_env_vars()
    aws_profile = env_vars.get("AWS_PROFILE")
    aws_region = env_vars.get("AWS_REGION")
    if not aws_profile or not aws_region:
        raise Exception("Missing AWS_PROFILE or AWS_REGION in the agent .env.")

    try:
        session = boto3.Session(profile_name=aws_profile, region_name=aws_region)
    except ProfileNotFound:
        raise Exception(f"AWS profile '{aws_profile}' was not found. Configure it or re-run 'okta-one dev bootstrap'.")

    try:
        session.client("sts").get_caller_identity()
    except NoCredentialsError:
        raise Exception(f"AWS credentials were not found. Run 'aws sso login' and try again.")
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "Unknown")
        raise Exception(f"Failed to validate AWS credentials ({code}). Run 'aws sso login' and try again.")
    except Exception as e:
        raise Exception(f"Failed to connect to AWS. Run 'aws sso login' and try again. Error: {e}")

    return session

def _check_required_files(target: str | None = None):
    root_dir = _resolve_root_dir()
    langgraph_json = os.path.join(root_dir, "backend", "agent", "langgraph.json")
    api_main = os.path.join(root_dir, "api", "src", "app", "main.py")
    missing = []
    if target in (None, "agent") and not os.path.isfile(langgraph_json):
        missing.append(f"  - {langgraph_json}")
    if target in (None, "api") and not os.path.isfile(api_main):
        missing.append(f"  - {api_main}")
    if missing:
        raise FileNotFoundError(
            "Cannot launch locally — required files not found:\n" + "\n".join(missing)
        )


def launch_main(args):
    if getattr(args, "clean_queue", False):
        clean_queue_main(args)
        return

    target = getattr(args, "target", None)
    if target not in LAUNCH_TARGETS and target is not None:
        raise Exception(f"Unsupported launch target: {target}")

    _check_required_files(target)
    db_mode = getattr(args, "db", "local") or "local"
    no_terminal_logs = getattr(args, "no_terminal_logs", False)

    if getattr(args, "db_sync", False):
        console.print("Preparing to sync AWS RDS into the local database...")
    elif target == "agent":
        console.print("Launching the Okta One agent locally...")
    elif target == "api":
        console.print("Launching the Okta One API locally...")
    elif target == "frontend":
        console.print("Launching the Okta One frontend locally...")
    else:
        console.print("Launching the Okta One agent and API locally...")
    try:
        console.print("Connecting to Docker...")
        docker.ps()
        print_success("Connected to Docker successfully.")
    except Exception:
        raise Exception("Failed to connect to Docker. Please ensure Docker is running.")

    should_verify_aws = getattr(args, "db_sync", False) or target in (None, "agent")
    if should_verify_aws:
        try:
            console.print("Verifying AWS credentials...")
            verify_aws_session()
            print_success("AWS credentials verified successfully.")
        except Exception as e:
            raise Exception(f"AWS credential verification failed: {e}")

    if getattr(args, "db_sync", False):
        console.print("Syncing AWS RDS into the local database (--db-sync).")
        try:
            console.print("Launching Postgres container...")
            lauch_postgres_container()
            wait_for_healthy(POSTGRES_CONTAINER_NAME, timeout=120, interval=5)
            print_success("Postgres container launched successfully.")
        except Exception as e:
            raise e
        maybe_sync_local_db(force=True)
        return

    if target in (None, "api"):
        try:
            console.print("Launching Redis container...")
            launch_redis_container()
            wait_for_healthy(REDIS_CONTAINER_NAME, timeout=60, interval=5)
            print_success("Redis container launched successfully.")
        except Exception as e:
            raise e

    if target in (None, "agent"):
        try:
            console.print(f"Checking database configuration (--db={db_mode})...")
            if db_mode == "local":
                console.print("Using local database configuration. Launching Postgres container...")
                lauch_postgres_container()
                wait_for_healthy(POSTGRES_CONTAINER_NAME, timeout=120, interval=5)
                print_success("Postgres container launched successfully.")
                maybe_sync_local_db(force=False)
            else:
                console.print("Using AWS database configuration. Skipping local Postgres container launch.")
                check_aws_db_connectivity()
                print_success("Successfully connected to AWS database with provided configuration.")
        except Exception as e:
            raise e

    if target in (None, "agent"):
        try:
            console.print("Building and launching Agent container from Dockerfile...")
            launch_agent(db_mode, no_terminal_logs=no_terminal_logs)
            wait_for_healthy(AGENT_CONTAINER_NAME, timeout=300, interval=15)
            print_success("Agent container launched successfully.")
        except Exception as e:
            raise e

    if target in (None, "api"):
        try:
            console.print("Building and launching API container from Dockerfile...")
            lauch_api(no_terminal_logs=no_terminal_logs)
            wait_for_healthy(API_CONTAINER_NAME, timeout=120, interval=15)
            print_success("API container launched successfully.")
        except Exception as e:
            raise e

    if target is None and prompt_yes_no("Would you like to launch the frontend service as well?", default=False):
        console.print("Launching frontend service...")
        try:
            launch_frontend(no_terminal_logs=no_terminal_logs)
            wait_for_healthy(FRONTEND_CONTAINER_NAME, timeout=600, interval=5)
            print_success("Frontend service launched successfully.")
        except Exception as e:
            raise e

    if target == "frontend":
        console.print("Launching frontend service...")
        try:
            launch_frontend(no_terminal_logs=no_terminal_logs)
            wait_for_healthy(FRONTEND_CONTAINER_NAME, timeout=600, interval=5)
            print_success("Frontend service launched successfully.")
        except Exception as e:
            raise e

    if target in (None, "api"):
        local_url = "http://localhost:8000"
        cfg_obj = OktaOneConfig()
        config_data = cfg_obj.load()
        config_data["local_url"] = local_url
        cfg_obj.save(config_data)

        if target == "api":
            print_success("API launched successfully.")
        else:
            print_success("Environment launched successfully! The Okta One agent should be running locally now.")
        console.print(f"Local URL ({local_url}) saved. Run 'okta-one connect' to make it the active URL.")
        return

    if target == "agent":
        print_success("Agent launched successfully.")
    elif target == "frontend":
        print_success("Frontend launched successfully.")

def wait_for_healthy(container_name: str, timeout: int = 300, interval: int = 5):
    console.print(f"Waiting for '{container_name}' to become healthy...")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            container = docker.container.inspect(container_name)
            health = container.state.health
            status = health.status if health else None
            if status == "healthy":
                print_success(f"'{container_name}' is healthy.")
                return
            elif status == "unhealthy":
                raise Exception(f"Container '{container_name}' reported unhealthy.")
        except NoSuchContainer:
            raise Exception(f"Container '{container_name}' disappeared while waiting for health.")
        time.sleep(interval)
    raise Exception(f"Timed out waiting for '{container_name}' to become healthy after {timeout}s.")

def _warn_sync_failure_and_confirm(reason: str) -> bool:
    print_warning("Warning: local database sync was not performed.")
    print_warning(f"Reason: {reason}")
    if not prompt_yes_no("Proceed without a synced local database?", default=False):
        raise Exception("Aborted: local database sync failed and the user chose not to proceed.")
    return False


def _parse_db_url(url: str) -> dict[str, str]:
    """Parse a postgresql:// connection string (e.g. DEV_DB_URL) into connect() kwargs."""
    parsed = urlparse(url)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ValueError(f"unsupported scheme '{parsed.scheme}' (expected postgresql://)")
    return {
        "host": parsed.hostname or "",
        "port": str(parsed.port or 5432),
        "user": parsed.username or "",
        "password": parsed.password or "",
        "dbname": (parsed.path or "").lstrip("/") or "postgres",
    }


def maybe_sync_local_db(force: bool = False) -> bool:
    cfg_obj = OktaOneConfig()
    config_data = cfg_obj.load()

    last_sync = config_data.get("db_last_sync")
    if last_sync and not force:
        console.print(f"Local database was last synced at {last_sync}; skipping automatic sync.")
        return True

    console.print("Starting local database sync..." if force else "No db_last_sync found; attempting one-time local database sync...")

    try:
        env_vars = _agent_env_vars()
    except Exception as e:
        return _warn_sync_failure_and_confirm(str(e))

    # The old dev RDS + Secrets Manager (DB_SECRET_NAME/DB_HOST) sync path is
    # deprecated and unreachable since the Aurora migration. DEV_DB_URL (a plain
    # postgresql:// connection string to the dev Aurora cluster) is the only
    # supported source now. It's optional — leave it unset/empty to skip sync.
    dev_db_url = (env_vars.get("DEV_DB_URL") or "").strip()
    if not dev_db_url:
        return _warn_sync_failure_and_confirm(
            "DEV_DB_URL is not set in the agent .env. Set it to a postgresql:// connection "
            "string for the dev Aurora DB to sync seed data, or leave it empty to skip sync."
        )

    try:
        db_info = _parse_db_url(dev_db_url)
    except Exception as e:
        return _warn_sync_failure_and_confirm(f"failed to parse DEV_DB_URL: {e}")

    db_user = db_info["user"]
    db_pass = db_info["password"]
    db_name = db_info["dbname"]
    db_host = db_info["host"]
    db_port = db_info["port"]
    if not db_user or not db_pass or not db_host:
        return _warn_sync_failure_and_confirm("DEV_DB_URL is missing a user, password, or host.")

    try:
        conn = psycopg.connect(
            host="127.0.0.1",
            port=5433,
            dbname="agent",
            user="agent",
            password="localdev",
            connect_timeout=10,
        )
        conn.execute("SELECT 1;")
        conn.close()
    except Exception as e:
        return _warn_sync_failure_and_confirm(f"local Postgres is not reachable on localhost:5433. Error: {e}")

    try:
        conn = psycopg.connect(
            host=db_host,
            port=db_port,
            dbname=db_name,
            user=db_user,
            password=db_pass,
            connect_timeout=10,
        )
        conn.execute("SELECT 1;")
        conn.close()
    except Exception as e:
        return _warn_sync_failure_and_confirm(
            f"failed to connect to AWS RDS. Check VPN/network access and the DEV_DB_URL credentials. Detail: {e}"
        )

    console.print("Copying AWS RDS into local Postgres...")
    exclude_table_args = " ".join(
        f"--exclude-table=public.{table}" for table in DB_SYNC_EXCLUDED_TABLES
    )
    sync_command = f"""
set -euo pipefail
PGPASSWORD="$DST_PASSWORD" psql --host=127.0.0.1 --port=5432 --username="$DST_USER" --dbname="$DST_DB" -v ON_ERROR_STOP=1 --quiet --command="DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public; CREATE EXTENSION IF NOT EXISTS vector;"
PGPASSWORD="$SRC_PASSWORD" pg_dump --host="$SRC_HOST" --port="$SRC_PORT" --username="$SRC_USER" --dbname="$SRC_DB" --no-owner --no-privileges {exclude_table_args} | PGPASSWORD="$DST_PASSWORD" psql --host=127.0.0.1 --port=5432 --username="$DST_USER" --dbname="$DST_DB" -v ON_ERROR_STOP=1 --quiet
""".strip()
    try:
        docker.container.execute(
            POSTGRES_CONTAINER_NAME,
            ["bash", "-lc", sync_command],
            envs={
                "SRC_HOST": db_host,
                "SRC_PORT": db_port,
                "SRC_DB": db_name,
                "SRC_USER": db_user,
                "SRC_PASSWORD": db_pass,
                "DST_DB": "agent",
                "DST_USER": "agent",
                "DST_PASSWORD": "localdev",
            },
        )
    except DockerException as e:
        return _warn_sync_failure_and_confirm(f"failed to dump/restore the database with pg_dump and psql. Error: {e}")

    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    config_data.pop("db_last_sync ", None)
    config_data["db_last_sync"] = timestamp
    cfg_obj.save(config_data)
    print_success(f"Local database sync completed successfully at {timestamp}.")
    return True

def resolve_dockerfile_paths():
    root_dir = _resolve_root_dir()
    agent_dir = os.path.join(root_dir, "backend", "agent")
    api_dir = os.path.join(root_dir, "api")
    return agent_dir, api_dir


def ensure_agent_runtime_dirs(agent_dir: str):
    os.makedirs(os.path.join(agent_dir, ".langgraph_api"), exist_ok=True)


def resolve_container_host(host: str) -> str:
    if host in {"localhost", "127.0.0.1"}:
        return DOCKER_DESKTOP_HOST
    return host


def resolve_container_url(url: str) -> str:
    if url.startswith("http://localhost"):
        return url.replace("http://localhost", f"http://{DOCKER_DESKTOP_HOST}", 1)
    if url.startswith("https://localhost"):
        return url.replace("https://localhost", f"https://{DOCKER_DESKTOP_HOST}", 1)
    if url.startswith("http://127.0.0.1"):
        return url.replace("http://127.0.0.1", f"http://{DOCKER_DESKTOP_HOST}", 1)
    if url.startswith("https://127.0.0.1"):
        return url.replace("https://127.0.0.1", f"https://{DOCKER_DESKTOP_HOST}", 1)
    return url


def launch_redis_container():
    container_name = REDIS_CONTAINER_NAME

    try:
        container = docker.container.inspect(container_name)
        console.print(f"Found existing container '{container_name}'.")

        if container.state.status == 'running':
            console.print(f"Good news! '{container_name}' is already running.")
        else:
            console.print(f"Container '{container_name}' is currently '{container.state.status}'. Restarting it now...")
            container.start()
            print_success(f"Success! Container '{container_name}' has been restarted.")

    except NoSuchContainer:
        console.print(f"Container '{container_name}' not found. Creating a brand new one...")
        container = docker.run(
            REDIS_IMAGE,
            name=container_name,
            detach=True,
            publish=[(6379, 6379)],
            health_cmd="redis-cli ping",
            health_interval=timedelta(seconds=10),
            health_timeout=timedelta(seconds=5),
            health_retries=5,
        )
        print_success(f"Success! New container created and running with ID: {container.id[:12]}")

    except DockerException as e:
        raise Exception(f"Failed to start '{container_name}' container. Error: {e}")
    except Exception as e:
        raise Exception(f"An unexpected error occurred while launching '{container_name}' container. Error: {e}")

def _build_corp_ca_bundle(bundle_path: str = "/tmp/okta-one-corp-ca.pem") -> str:
    """Build a CA bundle from macOS keychains + certifi, mirroring dev-local.sh step 5."""
    if os.path.exists(bundle_path) and os.path.getsize(bundle_path) > 0:
        return bundle_path
    with open(bundle_path, "wb") as f:
        for keychain in [
            "/System/Library/Keychains/SystemRootCertificates.keychain",
            "/Library/Keychains/System.keychain",
        ]:
            try:
                result = subprocess.run(
                    ["security", "find-certificate", "-a", "-p", keychain],
                    capture_output=True,
                )
                if result.returncode == 0:
                    f.write(result.stdout)
            except Exception:
                pass
        try:
            import certifi
            with open(certifi.where(), "rb") as cf:
                f.write(b"\n")
                f.write(cf.read())
        except ImportError:
            pass
    return bundle_path


def _ensure_fastembed_model_cached(cache_dir: str, ca_bundle: str | None = None):
    if os.path.isdir(cache_dir) and any(os.scandir(cache_dir)):
        return

    console.print(f"Fastembed model not found in cache. Downloading '{FASTEMBED_MODEL}' (this may take a minute)...")
    os.makedirs(cache_dir, exist_ok=True)
    try:
        envs = {"FASTEMBED_CACHE_PATH": "/fastembed-cache"}
        volumes = [(cache_dir, "/fastembed-cache", "rw")]
        if ca_bundle and os.path.isfile(ca_bundle):
            envs["SSL_CERT_FILE"] = "/etc/ssl/corp-ca.pem"
            envs["REQUESTS_CA_BUNDLE"] = "/etc/ssl/corp-ca.pem"
            volumes.append((ca_bundle, "/etc/ssl/corp-ca.pem", "ro"))
        docker.run(
            AGENT_BASE_IMAGE,
            ["sh", "-c",
             "pip install --quiet --no-cache-dir fastembed && "
             f"python -c \"from fastembed import TextEmbedding; TextEmbedding(model_name='{FASTEMBED_MODEL}')\""],
            envs=envs,
            volumes=volumes,
            remove=True,
        )
    except Exception as e:
        raise Exception(
            f"Failed to pre-download fastembed model '{FASTEMBED_MODEL}': {e}\n\n"
            "You can download it manually then retry:\n"
            f"  FASTEMBED_CACHE_PATH={cache_dir} python -c "
            f"\"from fastembed import TextEmbedding; TextEmbedding(model_name='{FASTEMBED_MODEL}')\""
        )
    print_success(f"Fastembed model '{FASTEMBED_MODEL}' cached successfully.")


def _ensure_spacy_model_cached(cache_dir: str, ca_bundle: str | None = None):
    model_dir = os.path.join(cache_dir, SPACY_MODEL_NAME)
    if os.path.isdir(model_dir):
        return

    console.print(f"spaCy model '{SPACY_MODEL_NAME}' not found in cache. Downloading (this may take a minute)...")
    os.makedirs(cache_dir, exist_ok=True)
    try:
        envs = {}
        volumes = [(cache_dir, "/spacy-cache", "rw")]
        if ca_bundle and os.path.isfile(ca_bundle):
            envs["SSL_CERT_FILE"] = "/etc/ssl/corp-ca.pem"
            envs["REQUESTS_CA_BUNDLE"] = "/etc/ssl/corp-ca.pem"
            volumes.append((ca_bundle, "/etc/ssl/corp-ca.pem", "ro"))
        docker.run(
            AGENT_BASE_IMAGE,
            ["sh", "-c",
             f"pip install --quiet --no-cache-dir spacy click && "
             f"python -m spacy download {SPACY_MODEL_NAME} --quiet && "
             f"python -c \"import {SPACY_MODEL_NAME}, pathlib, shutil; "
             f"pkg = pathlib.Path({SPACY_MODEL_NAME}.__file__).parent; "
             f"model_dir = next(d for d in pkg.iterdir() if d.is_dir() and (d / 'config.cfg').exists()); "
             f"shutil.copytree(str(model_dir), '/spacy-cache/{SPACY_MODEL_NAME}')\""],
            envs=envs,
            volumes=volumes,
            remove=True,
        )
    except Exception as e:
        raise Exception(
            f"Failed to pre-download spaCy model '{SPACY_MODEL_NAME}': {e}\n\n"
            "You can download it manually then retry:\n"
            f"  python -m spacy download {SPACY_MODEL_NAME} && \\\n"
            f"  python -c \"import {SPACY_MODEL_NAME}, pathlib, shutil; "
            f"pkg = pathlib.Path({SPACY_MODEL_NAME}.__file__).parent; "
            f"model_dir = next(d for d in pkg.iterdir() if d.is_dir() and (d / 'config.cfg').exists()); "
            f"shutil.copytree(str(model_dir), '{model_dir}')\""
        )
    print_success(f"spaCy model '{SPACY_MODEL_NAME}' cached successfully.")


def launch_agent(db_mode: str = "local", no_terminal_logs: bool = False):
    agent_container_name = AGENT_CONTAINER_NAME
    debug = prompt_yes_no("Attach VS Code debugger to Agent?", default=False)

    agent_dir, _ = resolve_dockerfile_paths()
    ensure_agent_runtime_dirs(agent_dir)
    root_dir = os.path.abspath(os.path.join(agent_dir, "..", ".."))
    runtime_config_dir = _resolve_runtime_config_dir()
    os.makedirs(runtime_config_dir, exist_ok=True)
    source_env_vars = _agent_env_vars()
    fastembed_cache_host = os.path.expanduser(
        source_env_vars.get("FASTEMBED_CACHE_PATH", os.path.join("~", ".cache", "fastembed"))
    )
    ca_bundle = _build_corp_ca_bundle()
    _ensure_fastembed_model_cached(fastembed_cache_host, ca_bundle=ca_bundle)
    spacy_cache_host = os.path.expanduser(os.path.join("~", ".cache", "spacy"))
    _ensure_spacy_model_cached(spacy_cache_host, ca_bundle=ca_bundle)
    aws_config_host = os.path.expanduser("~/.aws")
    env_vars = source_env_vars.copy()
    env_vars.setdefault("SERVICE_NAME", "okta-one")
    env_vars.setdefault("ENVIRONMENT", "local")
    env_vars["FASTEMBED_CACHE_PATH"] = "/root/.cache/fastembed"
    env_vars["HF_HUB_OFFLINE"] = "1"
    env_vars["SPACY_MODEL_PATH"] = "/root/.cache/spacy/en_core_web_md"
    env_vars["PYTHONDONTWRITEBYTECODE"] = "1"
    env_vars["PYTHON_DOTENV_DISABLED"] = "1"
    env_vars.update(AGENT_DOCKER_ENV)
    env_vars["USE_LOCAL_DB"] = "1" if db_mode == "local" else "0"

    runtime_langgraph_config = os.path.join(runtime_config_dir, "agent.langgraph.json")
    with open(os.path.join(agent_dir, "langgraph.json"), "r", encoding="utf-8") as source_file:
        config = json.load(source_file)
    config.pop("env", None)
    with open(runtime_langgraph_config, "w", encoding="utf-8") as runtime_file:
        json.dump(config, runtime_file, indent=2)
        runtime_file.write("\n")

    volumes = [
        (root_dir, "/workspace", "ro"),
        (runtime_langgraph_config, "/bootstrap/agent.langgraph.json", "ro"),
        ("okta-one-pip-cache", "/root/.cache/pip", "rw"),
        ("okta-one-langgraph-api", "/workspace/backend/agent/.langgraph_api", "rw"),
        ("okta-one-agent-aws-cache", "/root/.aws", "rw"),
    ]
    if os.path.isdir(fastembed_cache_host):
        volumes.append((fastembed_cache_host, "/root/.cache/fastembed", "rw"))
    if os.path.isdir(spacy_cache_host):
        volumes.append((spacy_cache_host, "/root/.cache/spacy", "ro"))
    if os.path.isdir(aws_config_host):
        volumes.append((aws_config_host, "/host-aws", "ro"))
    if ca_bundle and os.path.isfile(ca_bundle):
        env_vars["SSL_CERT_FILE"] = "/etc/ssl/corp-ca.pem"
        env_vars["REQUESTS_CA_BUNDLE"] = "/etc/ssl/corp-ca.pem"
        volumes.append((ca_bundle, "/etc/ssl/corp-ca.pem", "ro"))

    debug_flags = " --debug-port 5679 --wait-for-client" if debug else ""
    install_debugpy = "python -m pip install debugpy && " if debug else ""
    langgraph_common_flags = (
        f"--n-jobs-per-worker 5 --allow-blocking "
        f"--config /workspace/backend/agent/.langgraph_api/langgraph.json "
        f"--host 0.0.0.0 --port 2024 --no-browser{debug_flags}"
    )
    langgraph_invocation = f"langgraph dev --no-reload {langgraph_common_flags}"
    agent_command = (
        "mkdir -p /root/.aws && "
        "if [ -d /host-aws ]; then cp -R /host-aws/. /root/.aws/; fi && "
        "cp /bootstrap/agent.langgraph.json /workspace/backend/agent/.langgraph_api/langgraph.json && "
        f"{install_debugpy}"
        "python -m pip install 'langgraph-cli[inmem]' 'langgraph-api==0.10.0' "
        "-r /workspace/backend/agent/requirements.txt "
        "/workspace/libs/python/observability && "
        "cd /workspace/backend/agent && "
        f"{langgraph_invocation}"
    )
    console.print(f"Launching Agent container inline from path: {agent_dir}...")

    ports = [(2024, 2024)]
    if debug:
        ports.append((5679, 5679))

    try:
        if not docker.image.exists(AGENT_BASE_IMAGE):
            console.print(f"Downloading base image '{AGENT_BASE_IMAGE}' if not present locally...")
            docker.pull(AGENT_BASE_IMAGE)
        console.print("Base image ready.")

        if docker.container.exists(agent_container_name):
            existing_container = docker.container.inspect(agent_container_name)
            existing_container.remove(force=True)
            console.print(f"Removed existing '{agent_container_name}' container.")

        container = docker.run(
            "python:3.12-slim",
            ["sh", "-lc", agent_command],
            name=agent_container_name,
            workdir="/workspace/backend/agent",
            detach=True,
            envs=env_vars,
            volumes=volumes,
            publish=ports,
            health_cmd="python -c 'import urllib.request; urllib.request.urlopen(\"http://127.0.0.1:2024/openapi.json\")'",
            health_interval=timedelta(seconds=15),
            health_timeout=timedelta(seconds=10),
            health_retries=20,
            health_start_period=timedelta(seconds=180),
        )

        def stream_logs_in_new_terminal(container_name: str):
            if sys.platform != "darwin":
                print_dim(f"Note: auto-opening a terminal window is only supported on macOS. Run 'docker logs -f {container_name}' to follow logs.")
                return
            try:
                script = f'tell application "Terminal" to do script "docker logs -f {container_name}"'
                subprocess.Popen(["osascript", "-e", script])
            except OSError:
                print_dim(f"Note: could not open a terminal window. Run 'docker logs -f {container_name}' to follow logs.")

        if not no_terminal_logs:
            stream_logs_in_new_terminal(container.name)
        print_success(f"Success! Container '{container.name}' is running with ID: {container.id[:12]}")
        if debug:
            print_dim("*Debug mode enabled for Agent (port 5679). In VS Code, open Run and Debug (⇧⌘D) and select 'Docker: Attach to Agent'.")
            print_dim("  If you haven't set up the launch config yet, see 'VS Code debugger setup' in okta_one_cli/README.md.")
            if no_terminal_logs:
                print_dim("**--no-terminal-logs is active. Run 'docker logs -f okta-one-agent' to follow logs and determine when the Agent is ready for the debugger to attach.")
            else:
                print_dim("**Watch the container logs in the new terminal window — the Agent will pause and wait for the debugger to attach before starting.")

    except DockerException as e:
        print_error(f"Failed to build or start container. Error: {e}")
    except Exception as e:
        raise Exception(f"An unexpected error occurred while launching Agent container. Error: {e}")

def lauch_api(no_terminal_logs: bool = False):
    api_container_name = API_CONTAINER_NAME
    debug = prompt_yes_no("Attach VS Code debugger to API?", default=False)

    _, api_dir = resolve_dockerfile_paths()
    root_dir = os.path.abspath(os.path.join(api_dir, ".."))
    aws_config_host = os.path.expanduser("~/.aws")
    runtime_root = "/app"
    runtime_api_dir = f"{runtime_root}/api"
    runtime_libs_dir = f"{runtime_root}/libs/python"
    runtime_config_dir = _resolve_runtime_config_dir()
    os.makedirs(runtime_config_dir, exist_ok=True)
    env_vars = _api_env_vars()
    environment = env_vars.get("ENVIRONMENT", "local")
    env_vars["ENVIRONMENT"] = "development" if environment == "local" else environment
    runtime_src_dir = f"{runtime_api_dir}/src"
    env_vars["PYTHONPATH"] = runtime_src_dir
    env_vars["PYTHONDONTWRITEBYTECODE"] = "1"
    env_vars["PYTHONUNBUFFERED"] = "1"
    env_vars["UV_LINK_MODE"] = "copy"
    env_vars.update(API_DOCKER_ENV)

    runtime_env_file = os.path.join(runtime_config_dir, "api.env")
    with open(runtime_env_file, "w", encoding="utf-8") as env_file:
        for key in sorted(env_vars):
            value = env_vars[key]
            if value == "":
                serialized_value = '""'
            elif any(char.isspace() for char in value) or any(char in value for char in '#"\\'):
                serialized_value = json.dumps(value)
            else:
                serialized_value = value
            env_file.write(f"{key}={serialized_value}\n")

    volumes = [
        (root_dir, "/workspace-src", "ro"),
        (runtime_env_file, "/bootstrap/api.env", "ro"),
        ("okta-one-pip-cache", "/root/.cache/pip", "rw"),
        ("okta-one-uv-cache", "/root/.cache/uv", "rw"),
        ("okta-one-api-venv", "/opt/api-venv", "rw"),
    ]
    if os.path.isdir(aws_config_host):
        volumes.append((aws_config_host, "/root/.aws", "ro"))

    ca_bundle = _build_corp_ca_bundle()
    if ca_bundle and os.path.isfile(ca_bundle):
        env_vars["SSL_CERT_FILE"] = "/etc/ssl/corp-ca.pem"
        env_vars["REQUESTS_CA_BUNDLE"] = "/etc/ssl/corp-ca.pem"
        volumes.append((ca_bundle, "/etc/ssl/corp-ca.pem", "ro"))

    sync_command = (
        "python -m pip install --quiet --root-user-action=ignore uv && "
        f"rm -rf {runtime_root} && "
        f"mkdir -p {runtime_libs_dir} && "
        f"cp -R /workspace-src/api {runtime_api_dir} && "
        f"cp -R /workspace-src/libs/python/observability {runtime_libs_dir}/observability && "
        # api/pyproject.toml declares TWO local path dependencies (observability
        # and feature-flags) and uv.lock pins both, so `uv sync --frozen` fails
        # with "Distribution not found at: file:///app/libs/python/feature-flags"
        # unless both are present on disk. Keep this list in step with the
        # [tool.uv.sources] block in api/pyproject.toml.
        f"cp -R /workspace-src/libs/python/feature-flags {runtime_libs_dir}/feature-flags && "
        f"cp /bootstrap/api.env {runtime_api_dir}/.env && "
        f"rm -f {runtime_api_dir}/.env.local && "
        f"rm -rf {runtime_api_dir}/.venv {runtime_api_dir}/.pytest_cache {runtime_api_dir}/.coverage {runtime_api_dir}/coverage.xml && "
        f"cd {runtime_api_dir} && "
        "UV_PROJECT_ENVIRONMENT=/opt/api-venv uv sync --frozen --no-cache --no-dev --python /usr/local/bin/python"
    )

    if debug:
        api_command = (
            f"{sync_command} && "
            "uv pip install --quiet --python /opt/api-venv/bin/python debugpy && "
            "/opt/api-venv/bin/python -m debugpy --listen 0.0.0.0:5678 --wait-for-client "
            "-m uvicorn app.main:app --host 0.0.0.0 --port 8000"
        )
    else:
        api_command = (
            f"{sync_command} && "
            "/opt/api-venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"
        )

    console.print(f"Launching API container inline from path: {api_dir}...")

    ports = [(8000, 8000)]
    if debug:
        ports.append((5678, 5678))

    try:
        if not docker.image.exists(API_BBASE_IMAGE):
            console.print(f"Downloading base image '{API_BBASE_IMAGE}' if not present locally...")
            docker.pull(API_BBASE_IMAGE)
        console.print("Base image ready.")

        if docker.container.exists(api_container_name):
            existing_container = docker.container.inspect(api_container_name)
            existing_container.remove(force=True)
            console.print(f"Removed existing '{api_container_name}' container.")

        container = docker.run(
            "python:3.12-slim",
            ["sh", "-lc", api_command],
            name=api_container_name,
            workdir=runtime_api_dir,
            detach=True,
            envs=env_vars,
            volumes=volumes,
            publish=ports,
            health_cmd="python -c 'import urllib.request; urllib.request.urlopen(\"http://127.0.0.1:8000/api/v1/health\")'",
            health_interval=timedelta(seconds=15),
            health_timeout=timedelta(seconds=5),
            health_retries=20,
            health_start_period=timedelta(seconds=30),
        )

        def stream_logs_in_new_terminal(container_name: str):
            if sys.platform != "darwin":
                print_dim(f"Note: auto-opening a terminal window is only supported on macOS. Run 'docker logs -f {container_name}' to follow logs.")
                return
            try:
                script = f'tell application "Terminal" to do script "docker logs -f {container_name}"'
                subprocess.Popen(["osascript", "-e", script])
            except OSError:
                print_dim(f"Note: could not open a terminal window. Run 'docker logs -f {container_name}' to follow logs.")

        if not no_terminal_logs:
            stream_logs_in_new_terminal(container.name)
        print_success(f"Success! Container '{container.name}' is running with ID: {container.id[:12]}")

        if debug:
            print_dim("*Debug mode enabled for API (port 5678). In VS Code, open Run and Debug (⇧⌘D) and select 'Docker: Attach to API'.")
            print_dim("  If you haven't set up the launch config yet, see 'VS Code debugger setup' in okta_one_cli/README.md.")
            if no_terminal_logs:
                print_dim("**--no-terminal-logs is active. Run 'docker logs -f okta-one-api' to follow logs and determine when the API is ready for the debugger to attach.")
            else:
                print_dim("**Watch the container logs in the new terminal window — the API will pause and wait for the debugger to attach before starting.")

    except Exception as e:
        raise Exception(f"Failed to build or start container. Error: {e}")


def _resolve_agent_auth_header() -> str:
    """Build the Authorization header needed to call the local Agent directly.

    The agent always validates a real Okta-issued JWT, so this reuses the
    access token saved by 'okta-one login'.
    """
    access_token = load_access_token()
    if not access_token:
        raise Exception(
            "A real access token is required to call the local Agent. Run "
            "'okta-one login' first, then retry '--clean-queue'."
        )
    return f"Bearer {access_token}"


def clean_queue_main(args):
    """Cancel all running/pending runs on the local Agent's langgraph server."""
    url = "http://localhost:2024/runs/cancel"
    console.print(f"Cancelling all runs on {url}...")
    auth_header = _resolve_agent_auth_header()
    try:
        response = httpx.post(
            url,
            headers={"Authorization": auth_header},
            json={"status": "all"},
            timeout=10,
        )
        response.raise_for_status()
    except httpx.ConnectError:
        raise Exception(f"Could not connect to {url}. Is the Agent container running? (see 'okta-one dev launch')")
    except httpx.HTTPStatusError as e:
        if e.response.status_code in (401, 403):
            raise Exception(
                f"Failed to clean the run queue ({e.response.status_code}): {e.response.text}. "
                "Your access token may be expired or invalid — run 'okta-one login' and try again."
            )
        raise Exception(f"Failed to clean the run queue ({e.response.status_code}): {e.response.text}")

    print_success("Run queue cleaned successfully.")

def lauch_postgres_container():
    container_name = POSTGRES_CONTAINER_NAME

    try:
        container = docker.container.inspect(container_name)
        console.print(f"Found existing container '{container_name}'.")
        image_name = str(container.config.image).replace("docker.io/", "")
        if POSTGRES_IMAGE not in image_name:
            console.print(f"Existing '{container_name}' uses image '{container.config.image}', but sync requires '{POSTGRES_IMAGE}'. Recreating it...")
            container.remove(force=True)
            raise NoSuchContainer([], 1)

        if container.state.status == 'running':
            console.print(f"Good news! '{container_name}' is already running.")
        else:
            console.print(f"Container '{container_name}' is currently '{container.state.status}'. Restarting it now...")
            container.start()
            print_success(f"Success! Container '{container_name}' has been restarted.")

    except NoSuchContainer:
        console.print(f"Container '{container_name}' not found. Creating a brand new one...")
        container = docker.run(
            POSTGRES_IMAGE,
            name=container_name,
            detach=True,
            publish=[(5433, 5432)],
            envs={
                "POSTGRES_PASSWORD": "localdev",
                "POSTGRES_USER": "agent",
                "POSTGRES_DB": "agent"
            },
            volumes=[
                (POSTGRES_VOLUME, "/var/lib/postgresql/data", "rw"),
            ],
            health_cmd="pg_isready -U agent -d agent",
            health_interval=timedelta(seconds=5),
            health_timeout=timedelta(seconds=3),
            health_retries=10,
        )
        print_success(f"Success! New container created and running with ID: {container.id[:12]}")

    except DockerException as e:
        raise Exception(f"Failed to start Postgres container. Error: {e}")

def check_aws_db_connectivity():
    env = _agent_env_vars()
    session = verify_aws_session(env)

    secrets_manager = session.client('secretsmanager')
    try:
        secrets = secrets_manager.get_secret_value(SecretId=env.get("DB_SECRET_NAME"))
    except Exception as e:
        raise Exception(f"Failed to retrieve database secret. Error: {e}")

    secrets_dict = json.loads(secrets.get("SecretString", "{}"))
    db_user = secrets_dict.get("username")
    db_pass = secrets_dict.get("password")
    db_name = secrets_dict.get("dbname", "postgres")  # default to 'postgres' if dbname is not provided
    db_host = env.get("DB_HOST")
    db_port = env.get("DB_PORT") or "5432"

    try:
        conn = psycopg.connect(
            host=db_host,
            port=db_port,
            dbname=db_name,
            user=db_user,
            password=db_pass,
            connect_timeout=10,
        )
        conn.execute("SELECT 1;")
        conn.close()
    except Exception as e:
        raise Exception(f"Failed to connect to the database with the retrieved credentials. Error: {e}")


def launch_frontend(no_terminal_logs: bool = False):
    frontend_container_name = FRONTEND_CONTAINER_NAME
    root_dir = _resolve_root_dir()

    frontend_package_json = os.path.join(root_dir, "frontend", "package.json")
    if not os.path.isfile(frontend_package_json):
        raise FileNotFoundError(
            f"Cannot launch frontend — required file not found: {frontend_package_json}"
        )

    frontend_command = (
        "npm install --no-audit --no-fund --no-save && "
        "npm run dev --workspace=frontend -- --hostname 0.0.0.0"
    )

    environment = {
        "NODE_ENV": "development",
        "NEXT_TELEMETRY_DISABLED": "1",
        "WATCHPACK_POLLING": "true",
        "CHOKIDAR_USEPOLLING": "true",
        "API_INTERNAL_URL": f"http://{DOCKER_DESKTOP_HOST}:8000",
        "NEXT_PUBLIC_BASE_URL": "http://localhost:3000",
    }

    volumes = [
        (root_dir, "/workspace", "rw"),
        ("okta-one-root-node-modules", "/workspace/node_modules", "rw"),
        ("okta-one-frontend-node-modules", "/workspace/frontend/node_modules", "rw"),
    ]

    console.print(f"Launching Frontend container from: {root_dir}/frontend...")

    try:
        if not docker.image.exists(FRONTEND_IMAGE):
            docker.pull(FRONTEND_IMAGE)
        console.print("Base image ready.")

        if docker.container.exists(frontend_container_name):
            existing_container = docker.container.inspect(frontend_container_name)
            existing_container.remove(force=True)
            console.print(f"Removed existing '{frontend_container_name}' container.")

        container = docker.run(
            FRONTEND_IMAGE,
            ["sh", "-lc", frontend_command],
            name=frontend_container_name,
            workdir="/workspace",
            detach=True,
            envs=environment,
            volumes=volumes,
            publish=[(3000, 3000)],
            health_cmd="wget -q -O /dev/null http://127.0.0.1:3000/login || exit 1",
            health_interval=timedelta(seconds=15),
            health_timeout=timedelta(seconds=30),
            health_retries=30,
            health_start_period=timedelta(seconds=120),
        )

        def stream_logs_in_new_terminal(container_name: str):
            if sys.platform != "darwin":
                print_dim(
                    f"Note: auto-opening a terminal window is only supported on macOS. Run 'docker logs -f {container_name}' to follow logs."
                )
                return
            try:
                script = f'tell application "Terminal" to do script "docker logs -f {container_name}"'
                subprocess.Popen(["osascript", "-e", script])
            except OSError:
                print_dim(
                    f"Note: could not open a terminal window. Run 'docker logs -f {container_name}' to follow logs."
                )
        if not no_terminal_logs:
            stream_logs_in_new_terminal(container.name)
        print_success(f"Success! Container '{container.name}' is running with ID: {container.id[:12]}")

    except Exception as e:
        raise Exception(f"Failed to build or start container. Error: {e}")
