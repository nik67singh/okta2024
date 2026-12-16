"""Run tests tab: the test repo's tests, which of them to run, and a run's live
progress. Plain boto3, no Reflex.

The portal's GitHub App can't read the test repo's files (no Contents: read),
so it can't list the tests itself. The test repo publishes the list instead
(its portal-test-index.yml workflow, scripts/portal/test_index.py) to the
reports bucket, which the portal can read:

    _portal/test_index.json                the default branch's tests
    _portal/test_index/<branch>.json       a pushed branch's

Each test has its pytest node id, project, labels (markers), first docstring
line and number of parametrized cases. Where the published index isn't there
(not yet run, or a branch nobody pushed since), it's built from GitHub through
the portal's App (Contents: read): the branch's test files and pytest.ini
files, indexed by the same script the workflow runs (vendor/test_index.py).
Locally, a checkout of the test repo next to this one is used first
(TDI_TEST_REPO_PATH overrides where).

A run is the test repo's run-selected-tests.yml, dispatched with the selection
(dispatch_inputs). While it runs, its pytest plugin writes each result to
_portal/runs/<run id>/progress.json (read_progress), since GitHub only serves a
job's log once the job has finished.

The selection rules are the ones run-selected-tests.yml checks again before it
runs anything (scripts/portal/check_selection.py): node ids under the
project's folder, labels combined with and/or/not only, and the environments
the project has a test user for. PROD runs only tests not labelled
changes_data.
"""

import gzip
import importlib.util
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from tdi_portal import s3_reports

WORKFLOW = "run-selected-tests.yml"
INDEX_KEY = "_portal/test_index.json"
BRANCH_INDEX_KEY = "_portal/test_index/{branch}.json"
PROGRESS_KEY = "_portal/runs/{run_id}/progress.json"
INDEX_TTL_SECONDS = 300
# A local checkout changes as someone edits it: re-read it more often.
LOCAL_INDEX_TTL_SECONDS = 20
MAX_INDEX_BYTES = 5_000_000
MAX_PROGRESS_BYTES = 2_000_000
# What the workflow accepts (check_selection.py).
MAX_PATHS = 300
MAX_MARKER_EXPR = 300
# Labels that mark a test as changing data: never run on PROD.
CHANGES_DATA = "changes_data"

# The test user each project runs as, per environment: the Secrets Manager
# secret's name (never its values; the run reads it in CI). An environment
# missing here can't be run for that project. Same table as the workflow's.
SECRETS = {
    "okta_one": {"dev": "Okta_One_DEV_Credentials", "uat": "Okta_One_UAT_Credentials"},
    "okta_one_studio": {"dev": "Okta_One_Studio_DEV_Credentials", "uat": "Okta_One_Studio_UAT_Credentials"},
    "okta_one_udp": {"dev": "Okta_One_UDP_DEV_Credentials", "uat": "Okta_One_UDP_UAT_Credentials"},
    "external_cs": {"dev": "External_CS_DEV_Credentials", "uat": "External_CS_UAT_Credentials",
                    "prod": "External_CS_PROD_Credentials"},
}
TARGETS = {
    "okta_one": {"dev": "https://one.dev.atko.ai/", "uat": "https://one.uat.atko.ai/"},
    "okta_one_studio": {"dev": "https://studio.one.dev.atko.ai", "uat": "https://studio.one.uat.atko.ai"},
    "okta_one_udp": {"dev": "https://studio.one.dev.atko.ai", "uat": "https://studio.one.uat.atko.ai"},
    "external_cs": {"dev": "https://support.clouditude.com", "uat": "https://support.trexcloud.com",
                    "prod": "https://support.okta.com"},
}
ENVS = ("dev", "uat", "prod")
WORKER_CHOICES = ("0", "4", "8")

_NODE = re.compile(r"bot_tests/[A-Za-z0-9_./-]+?(\.py)?(::[A-Za-z_][A-Za-z0-9_]*){0,2}(\[[A-Za-z0-9_.,:=+/@#%-]{0,200}\])?")
_BRANCH = re.compile(r"[A-Za-z0-9._/-]{1,200}")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class SelectionError(ValueError):
    """The selection can't be run; the message says why, for the user."""


class IndexUnavailable(Exception):
    """Neither S3 nor a local checkout has the test index."""


# ---- the index ----

_index_cache: dict[str, tuple[float, dict]] = {}
_index_lock = threading.Lock()


def _local_repo() -> Path | None:
    configured = os.environ.get("TDI_TEST_REPO_PATH", "").strip()
    path = Path(configured) if configured else Path(__file__).resolve().parents[2] / "tdi-regression-tests-ai-agents"
    return path if (path / "scripts/portal/test_index.py").is_file() and (path / "bot_tests").is_dir() else None


def _build_local(repo: Path) -> dict:
    """The index from a local checkout, with the test repo's own script, so
    it's exactly what CI would publish."""
    spec = importlib.util.spec_from_file_location("_tdi_test_index", repo / "scripts/portal/test_index.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(repo)


MAX_GITHUB_FILES = 600


def _build_from_github(ref: str) -> dict:
    """The index of a branch, from its files on GitHub: the test files and
    pytest.ini files are written to a temp folder and indexed by the test
    repo's own script. One call for the tree plus one per file (cached by
    commit, so a re-read after the TTL costs only the tree)."""
    import tempfile
    from concurrent.futures import ThreadPoolExecutor

    from tdi_portal import github_actions as gh
    from tdi_portal.vendor import test_index

    tree = gh.repo_tree(gh.REPOS[0], ref)
    if not tree["files"]:
        raise ValueError("no files")
    wanted = [p for p in tree["files"] if p == "pytest.ini" or p.startswith("bot_tests/") and (
        p.endswith("/pytest.ini") or p.rsplit("/", 1)[-1].startswith(("test_", "smoke_")) and p.endswith(".py"))]
    if len(wanted) > MAX_GITHUB_FILES:
        raise ValueError("too many files")
    with ThreadPoolExecutor(max_workers=8) as pool:
        texts = list(pool.map(lambda p: gh.read_file(gh.REPOS[0], p, tree["sha"]), wanted))
    with tempfile.TemporaryDirectory(prefix="tdi-index-") as tmp:
        root = Path(tmp)
        for path, text in zip(wanted, texts):
            if text is not None:
                dest = root / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(text, encoding="utf-8")
        index = test_index.build(root)
    index["commit"] = tree["sha"]
    return index


def _read_s3(key: str, max_bytes: int) -> bytes:
    resp = s3_reports._client().get_object(Bucket=s3_reports.BUCKET, Key=key)
    data = resp["Body"].read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("too large")
    # Stored gzip-encoded; boto3 hands back the bytes as stored.
    return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data


def _valid_index(index) -> dict:
    if not isinstance(index, dict) or not isinstance(index.get("tests"), list):
        raise ValueError("not a test index")
    tests = []
    for t in index["tests"]:
        if not isinstance(t, dict) or not isinstance(t.get("id"), str) or not _NODE.fullmatch(t["id"]):
            continue
        tests.append({
            "id": t["id"], "project": str(t.get("project", "")), "file": str(t.get("file", t["id"].split("::")[0])),
            "cls": str(t.get("cls", "")), "name": str(t.get("name", "")), "doc": str(t.get("doc", ""))[:200],
            "markers": [str(m) for m in t.get("markers", []) if isinstance(m, str) and _WORD.fullmatch(m)],
            "params": int(t.get("params", 1) or 1), "skip": bool(t.get("skip")),
        })
    markers = {str(k): str(v)[:200] for k, v in (index.get("markers") or {}).items() if _WORD.fullmatch(str(k))}
    return {"tests": tests, "markers": markers, "commit": str(index.get("commit", ""))[:40],
            "generated_at": float(index.get("generated_at", 0) or 0)}


def get_index(branch: str = "", force: bool = False) -> dict:
    """{"tests", "markers", "commit", "generated_at", "source"} for a branch
    ("" for the default one). Shared by every user; re-read every
    INDEX_TTL_SECONDS. A branch without its own index falls back to the
    default branch's (source says so). Raises IndexUnavailable."""
    if branch and not _BRANCH.fullmatch(branch):
        raise IndexUnavailable("That branch name isn't valid.")
    with _index_lock:
        hit = _index_cache.get(branch)
        ttl = LOCAL_INDEX_TTL_SECONDS if hit and hit[1].get("source") == "local" else INDEX_TTL_SECONDS
        if hit and not force and time.time() - hit[0] < ttl:
            return hit[1]
    index = None
    keys = ([(BRANCH_INDEX_KEY.format(branch=branch), "branch")] if branch else []) + [(INDEX_KEY, "default")]
    for key, source in keys:
        try:
            index = {**_valid_index(json.loads(_read_s3(key, MAX_INDEX_BYTES))), "source": source}
            break
        except (BotoCoreError, ClientError, ValueError, OSError):
            continue
    if index is None and (repo := _local_repo()):
        try:
            index = {**_valid_index(_build_local(repo)), "source": "local"}
        except Exception as e:  # noqa: BLE001 - a broken local checkout is "unavailable", not a crash
            raise IndexUnavailable(f"The local test repo couldn't be read ({type(e).__name__}).") from None
    if index is None:
        try:
            index = {**_valid_index(_build_from_github(branch or "main")), "source": "github"}
        except Exception:  # noqa: BLE001 - GitHub unreachable or no access: fall through to "unavailable"
            index = None
    if index is None:
        raise IndexUnavailable("The list of tests hasn't been published yet (the test repo's "
                               "portal-test-index.yml workflow).")
    with _index_lock:
        _index_cache[branch] = (time.time(), index)
    return index


# ---- the tree ----

@dataclass
class Node:
    """A folder, file or test in the tree. key is its path (folders end in /)
    or node id; tests lists the node ids of every test under it."""
    key: str
    kind: str          # folder | file | test
    label: str
    depth: int
    parent: str = ""
    children: list[str] = field(default_factory=list)
    tests: list[str] = field(default_factory=list)
    # A file pytest.ini doesn't collect (smoke_*.py): its folder can't be run by path.
    uncollected: bool = False


def build_tree(tests: list[dict], project: str) -> dict[str, Node]:
    """Folders, files and tests of one project, keyed by key. The root is
    "bot_tests/<project>/"."""
    root = f"bot_tests/{project}/"
    nodes = {root: Node(root, "folder", project, -1)}
    for t in tests:
        if t["project"] != project:
            continue
        parts = t["file"].split("/")[2:]
        parent = root
        for depth, part in enumerate(parts[:-1]):
            key = parent + part + "/"
            if key not in nodes:
                nodes[key] = Node(key, "folder", part, depth, parent)
                nodes[parent].children.append(key)
            parent = key
        file_key = t["file"]
        if file_key not in nodes:
            nodes[file_key] = Node(file_key, "file", parts[-1], len(parts) - 1, parent,
                                   uncollected=not parts[-1].startswith("test_"))
            nodes[parent].children.append(file_key)
        label = f"{t['cls']}.{t['name']}" if t["cls"] else t["name"]
        nodes[t["id"]] = Node(t["id"], "test", label, len(parts), file_key, tests=[t["id"]])
        nodes[file_key].children.append(t["id"])
    for key in sorted(nodes, key=lambda k: -nodes[k].depth):
        n = nodes[key]
        if n.kind != "test":
            n.tests = [i for c in n.children for i in nodes[c].tests]
            if n.kind == "folder":
                n.uncollected = any(nodes[c].uncollected for c in n.children)
    for n in nodes.values():
        # Folders first, then files, then tests; each alphabetically.
        n.children.sort(key=lambda c: (nodes[c].kind != "folder", nodes[c].kind != "file", nodes[c].label.lower()))
    return nodes


def paths_for(selected: set[str], nodes: dict[str, Node], root: str) -> list[str]:
    """The shortest list of pytest paths that runs exactly the selected tests:
    a folder or file when everything under it is picked, else its parts. A
    folder holding a smoke_*.py file is always split, since pytest only
    collects that file when given its path."""
    out = []

    def walk(key: str):
        n = nodes[key]
        picked = [t for t in n.tests if t in selected]
        if not picked:
            return
        if len(picked) == len(n.tests) and not (n.kind == "folder" and n.uncollected):
            out.append(key)
            return
        for c in n.children:
            walk(c)

    walk(root)
    return out


# ---- labels ----

def check_marker_expr(expr: str, known: set[str]) -> str:
    """The -m expression, tidied; SelectionError if it isn't one the workflow accepts."""
    expr = " ".join(expr.split())
    if len(expr) > MAX_MARKER_EXPR:
        raise SelectionError("The label expression is too long.")
    if not re.fullmatch(r"[A-Za-z0-9_() ]*", expr):
        raise SelectionError("Labels can only be combined with and, or, not and brackets.")
    depth = 0
    for ch in expr:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth < 0:
            break
    if depth:
        raise SelectionError("The label expression's brackets don't match.")
    for word in _WORD.findall(expr):
        if word not in ("and", "or", "not") and word not in known:
            raise SelectionError(f"Unknown label: {word}")
    return expr


def marker_expr(include: list[str], exclude: list[str]) -> str:
    """(a or b) and not c and not d."""
    parts = []
    if include:
        parts.append(include[0] if len(include) == 1 else "(" + " or ".join(include) + ")")
    parts += [f"not {m}" for m in exclude]
    return " and ".join(parts)


def matches(expr: str, markers: list[str]) -> bool:
    """Whether a test with these labels is picked by -m expr, as pytest
    decides it: not binds tightest, then and, then or. expr must have passed
    check_marker_expr. A malformed expression matches nothing."""
    tokens = re.findall(r"\(|\)|[A-Za-z_][A-Za-z0-9_]*", expr)
    if not tokens:
        return True
    have, at = set(markers), 0

    def peek():
        return tokens[at] if at < len(tokens) else None

    def take():
        nonlocal at
        at += 1
        return tokens[at - 1]

    def either():
        value = both()
        while peek() == "or":
            take()
            value = both() or value
        return value

    def both():
        value = negation()
        while peek() == "and":
            take()
            value = negation() and value
        return value

    def negation():
        if peek() == "not":
            take()
            return not negation()
        token = take() if peek() is not None else ")"
        if token == "(":
            value = either()
            if take() != ")":
                raise ValueError
            return value
        if token in (")", "and", "or"):
            raise ValueError
        return token in have

    try:
        value = either()
        return value if at == len(tokens) else False
    except (ValueError, IndexError):
        return False


# ---- a run ----

def env_options(project: str) -> list[str]:
    return [e for e in ENVS if e in SECRETS.get(project, {})]


def effective_expr(expr: str, env: str) -> str:
    """The -m the run uses: on PROD, never a test that changes data."""
    if env != "prod":
        return expr
    return f"({expr}) and not {CHANGES_DATA}" if expr else f"not {CHANGES_DATA}"


def check_selection(project: str, env: str, paths: list[str], expr: str, known_markers: set[str]) -> str:
    """Raises SelectionError unless run-selected-tests.yml will accept it.
    Returns the tidied -m expression."""
    if project not in SECRETS:
        raise SelectionError("Pick a project.")
    if env not in SECRETS[project]:
        raise SelectionError(f"There's no {env.upper()} test user for this project, so it can't run there.")
    if not paths:
        raise SelectionError("Pick at least one test.")
    if len(paths) > MAX_PATHS:
        raise SelectionError(f"At most {MAX_PATHS} paths per run: pick whole files or folders instead.")
    for p in paths:
        if not _NODE.fullmatch(p) or ".." in p.split("::")[0].split("/") or p.split("/")[1] != project:
            raise SelectionError(f"Not a test of this project: {p[:120]}")
    return check_marker_expr(expr, known_markers)


def dispatch_inputs(project: str, env: str, paths: list[str], expr: str, *, workers: str = "0",
                    rerun: bool = False, video: bool = False, live: bool = False, report: bool = True, ai: bool = True,
                    slack: bool = False, requested_by: str = "") -> dict[str, str]:
    """run-selected-tests.yml's inputs, as GitHub wants them (all strings)."""
    flag = lambda b: "true" if b else "false"  # noqa: E731
    return {
        "project": project, "environment": env, "tests": " ".join(paths), "markers": expr,
        "workers": workers if workers in WORKER_CHOICES else "0",
        "rerun_failed": flag(rerun), "record_video": flag(video), "live_view": flag(live), "publish_report": flag(report),
        "ai_analysis": flag(ai), "notify_slack": flag(slack), "requested_by": requested_by[:100],
    }


def _quote(value: str) -> str:
    return value if re.fullmatch(r"[A-Za-z0-9._/:=@%+,\[\]-]+", value) else "'" + value.replace("'", "'\\''") + "'"


def command(project: str, env: str, paths: list[str], expr: str, workers: str = "0", visible: bool = False) -> str:
    """The same run from a terminal, in the test repo's root. The secret's name
    only: the framework reads the test user from Secrets Manager."""
    secret = SECRETS.get(project, {}).get(env, "")
    target = TARGETS.get(project, {}).get(env, "")
    parts = [f"TEST_ENV={env}", f"SECRET_NAME_LOCATOR={secret}"]
    if target:
        parts += [f"BASE_URL={target}", f"STUDIO_BASE_URL={target}", f"SMOKE_TEST_BASE_URL={target}"]
    parts.append(f"PLAYWRIGHT_HEADLESS={'0' if visible else '1'}")
    parts += ["python", "-m", "pytest", *[_quote(p) for p in paths or [f"bot_tests/{project}/"]]]
    run_expr = effective_expr(expr, env)
    if run_expr:
        parts += ["-m", _quote(run_expr)]
    if workers in ("4", "8"):
        parts += ["-n", workers]
    return " ".join(parts)


# ---- live progress ----

def read_progress(run_id: int) -> dict | None:
    """What the run's pytest plugin has published so far, or None before its
    first write. {"state", "total", "attempt", "updated_at", "current": [ids],
    "results": [{"id", "outcome", "duration_s", "message", "attempt"}]}."""
    try:
        raw = json.loads(_read_s3(PROGRESS_KEY.format(run_id=int(run_id)), MAX_PROGRESS_BYTES))
    except (BotoCoreError, ClientError, ValueError, OSError):
        return None
    return clean_progress(raw)


def clean_progress(raw) -> dict | None:
    """A progress document in the shape the page uses, every field checked and
    cut to size, or None. Also for a laptop run's progress, which the browser
    reads from the local runner and passes on: it's untrusted input."""
    if not isinstance(raw, dict):
        return None
    results = []
    for r in (raw.get("results") or [])[:5000] if isinstance(raw.get("results"), list) else []:
        if isinstance(r, dict) and isinstance(r.get("id"), str):
            try:
                results.append({"id": r["id"][:500], "outcome": str(r.get("outcome", ""))[:10],
                                "duration_s": float(r.get("duration_s") or 0), "message": str(r.get("message", ""))[:300],
                                "attempt": int(r.get("attempt") or 1)})
            except (TypeError, ValueError):
                continue
    try:
        return {"state": str(raw.get("state", ""))[:12], "total": int(raw.get("total") or 0),
                "attempt": int(raw.get("attempt") or 1), "updated_at": float(raw.get("updated_at") or 0),
                "current": [str(c)[:500] for c in (raw.get("current") or [])][:20], "results": results}
    except (TypeError, ValueError):
        return None


# ---- traces, videos and the live view (browser_capture.py in the test repo) ----

RUN_PREFIX = "_portal/runs/{run_id}/"
LIVE_KEY = RUN_PREFIX + "live.jpg"
ARTIFACTS_KEY = RUN_PREFIX + "artifacts.json"
MAX_LIVE_BYTES = 3_000_000
MAX_ARTIFACTS_BYTES = 1_000_000
# A live frame older than this means the browser isn't running (between tests, or done).
LIVE_STALE_SECONDS = 20
_ARTIFACT = re.compile(r"_portal/runs/\d{1,20}/(traces/[A-Za-z0-9_.-]{1,220}\.zip|videos/[A-Za-z0-9_.-]{1,220}\.webm)")


def run_project(run_id: int) -> str:
    """The project a portal-started run of run-selected-tests.yml ran, from the
    inputs the portal recorded when it started it; "" if it didn't start it.
    What every trace, video and live-view request is authorised by."""
    from tdi_portal import db
    from tdi_portal import github_actions as gh
    try:
        inputs = db.triggered_run_inputs(gh.REPOS[0], WORKFLOW, int(run_id))
    except Exception:
        return ""
    project = (inputs or {}).get("project", "")
    return project if project in SECRETS else ""


def read_artifacts(run_id: int) -> dict[str, dict[str, str]]:
    """{node id: {"trace": key, "video": key}} for a run's failed UI tests,
    merged from every xdist worker's manifest (artifacts.gw0.json …) or the
    single one (artifacts.json). Only keys inside this run's own folder are kept."""
    prefix = RUN_PREFIX.format(run_id=int(run_id))
    raw: dict = {}
    try:
        keys = [o["Key"] for o in s3_reports._client().list_objects_v2(
            Bucket=s3_reports.BUCKET, Prefix=prefix + "artifacts", MaxKeys=64).get("Contents", [])]
    except (BotoCoreError, ClientError):
        keys = [ARTIFACTS_KEY.format(run_id=int(run_id))]
    for key in keys:
        if not re.fullmatch(re.escape(prefix) + r"artifacts(\.gw\d{1,3})?\.json", key):
            continue
        try:
            part = json.loads(_read_s3(key, MAX_ARTIFACTS_BYTES))
        except (BotoCoreError, ClientError, ValueError, OSError):
            continue
        if isinstance(part, dict):
            raw.update(part)
    out = {}
    for node, files in raw.items():
        if not isinstance(node, str) or not isinstance(files, dict):
            continue
        kept = {k: v for k, v in files.items() if k in ("trace", "video") and isinstance(v, str)
                and v.startswith(prefix) and _ARTIFACT.fullmatch(v)}
        if kept:
            out[node[:500]] = kept
    return out


def is_artifact_key(run_id: int, key: str) -> bool:
    return key.startswith(RUN_PREFIX.format(run_id=int(run_id))) and bool(_ARTIFACT.fullmatch(key))


MAX_TRACE_BYTES = 150_000_000


def read_trace(key: str) -> bytes:
    """A trace .zip (as stored: traces aren't gzip-encoded). ValueError if too large."""
    resp = s3_reports._client().get_object(Bucket=s3_reports.BUCKET, Key=key)
    if int(resp.get("ContentLength") or 0) > MAX_TRACE_BYTES:
        raise ValueError("too large")
    return resp["Body"].read(MAX_TRACE_BYTES + 1)


def live_frame(run_id: int) -> tuple[bytes, dict] | None:
    """The newest live-view screenshot and its metadata ({"test", "url",
    "at"}), or None when there's none or it's stale."""
    try:
        resp = s3_reports._client().get_object(Bucket=s3_reports.BUCKET, Key=LIVE_KEY.format(run_id=int(run_id)))
    except (BotoCoreError, ClientError):
        return None
    data = resp["Body"].read(MAX_LIVE_BYTES + 1)
    meta = {k.lower(): str(v)[:1000] for k, v in (resp.get("Metadata") or {}).items()}
    try:
        at = float(meta.get("at", "0"))
    except ValueError:
        at = 0.0
    if len(data) > MAX_LIVE_BYTES or not data.startswith(b"\xff\xd8") or time.time() - at > LIVE_STALE_SECONDS:
        return None
    return data, meta


def live_meta(run_id: int) -> dict | None:
    """The live frame's metadata only (a HEAD), for the page to know whether
    to show the live view and what it's showing."""
    try:
        head = s3_reports._client().head_object(Bucket=s3_reports.BUCKET, Key=LIVE_KEY.format(run_id=int(run_id)))
    except (BotoCoreError, ClientError):
        return None
    meta = {k.lower(): str(v)[:1000] for k, v in (head.get("Metadata") or {}).items()}
    try:
        at = float(meta.get("at", "0"))
    except ValueError:
        return None
    return meta if time.time() - at <= LIVE_STALE_SECONDS else None


# ---- "Describe it": the AI picks the tests ----

PICK_SCHEMA = {
    "type": "object",
    "properties": {
        "picks": {"type": "array", "items": {"type": "integer"}},
        "note": {"type": "string"},
    },
    "required": ["picks", "note"],
    "additionalProperties": False,
}
MAX_ASK = 500
MAX_PICK_TESTS = 600


def pick_tests(question: str, tests: list[dict]) -> dict:
    """{"ids": [node ids], "note": one sentence}: the tests matching a plain
    description, from one project's index. The model sees each test's number,
    node id, labels and first docstring line, and answers with numbers, so it
    can only pick tests that exist. Raises BotoCoreError/ClientError when
    Bedrock fails and ValueError when the answer isn't usable."""
    import boto3
    from botocore.config import Config

    from tdi_portal.failure_analysis import MODEL_ID, REGION

    tests = tests[:MAX_PICK_TESTS]
    listing = "\n".join(
        f"{i}. {t['id']}" + (f" [labels: {', '.join(t['markers'])}]" if t["markers"] else "") + (f" — {t['doc']}" if t["doc"] else "")
        for i, t in enumerate(tests)
    )
    system = (
        "You pick automated tests to run. You are given a numbered list of pytest tests (node id, labels, "
        "first docstring line) and what someone wants to test. Return the numbers of every test that matches, "
        "and no others; when the request says to leave something out, leave it out. Prefer whole related "
        "groups over single tests when the request is broad. note: one sentence, at most 25 words, saying "
        "what you picked and anything you weren't sure about. If nothing matches, return no numbers and say so."
    )
    bedrock = boto3.client("bedrock-runtime", region_name=REGION,
                           config=Config(read_timeout=90, retries={"total_max_attempts": 1}))
    response = bedrock.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 4000,
            "system": system,
            "messages": [{"role": "user", "content": f"TESTS\n{listing}\n\nWHAT TO RUN\n{question.strip()[:MAX_ASK]}"}],
            "output_config": {"format": {"type": "json_schema", "schema": PICK_SCHEMA}},
        }),
    )
    body = json.loads(response["body"].read())
    if body.get("stop_reason") in ("refusal", "max_tokens"):
        raise ValueError("the model's answer was cut off" if body["stop_reason"] == "max_tokens" else "the model declined")
    text = "".join(b["text"] for b in body.get("content", []) if b.get("type") == "text").strip()
    try:
        answer = json.loads(text)
    except ValueError:
        raise ValueError("the model's answer wasn't in the expected format") from None
    ids = [tests[i]["id"] for i in dict.fromkeys(answer.get("picks") or []) if isinstance(i, int) and 0 <= i < len(tests)]
    return {"ids": ids, "note": " ".join(str(answer.get("note", "")).split())[:300]}


# ---- recent failures ----

def recent_failures(reports: list[dict], tests: list[dict], allowed: set[str], since: str) -> list[dict]:
    """Per project and environment, the newest report since `since` (a UTC
    "YYYY-MM-DDTHH:MM:SS") that had failures, with the index's tests those
    failures match by name: [{"project", "env", "ids", "uploaded", "test"}],
    most failures first. Reports name cases by function (and parameters), not
    by node id, so a name shared by two files picks both."""
    by_name: dict[tuple[str, str], list[str]] = {}
    for t in tests:
        by_name.setdefault((t["project"], t["name"]), []).append(t["id"])
    newest: dict[tuple[str, str], dict] = {}
    for r in reports:
        if r.get("project") not in allowed or r.get("uploaded_at", "") < since or (r.get("failed") or 0) <= 0:
            continue
        key = (r["project"], r.get("env", ""))
        if key not in newest or r["uploaded_at"] > newest[key]["uploaded_at"]:
            newest[key] = r
    out = []
    for (project, env), r in newest.items():
        ids = []
        for name in r.get("failed_tests") or []:
            ids += by_name.get((project, str(name).split("[", 1)[0]), [])
        ids = list(dict.fromkeys(ids))
        if ids and env in SECRETS.get(project, {}):
            out.append({"project": project, "env": env, "ids": ids, "uploaded": r.get("uploaded", ""), "test": r.get("test", "")})
    return sorted(out, key=lambda f: (-len(f["ids"]), f["project"], f["env"]))
