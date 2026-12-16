"""Fix a failing test from the Run tests tab, and open a draft PR with the fix.
Plain boto3/httpx, no Reflex.

Where the failure comes from (resolve_*): a run started on the tab, a report on
the Dashboard (its portal link /reports/ci/<key>, or the S3 key itself), the
link a CI run posted to Slack (the CloudFront URL of the same report: the path
is the report's key, the signature is ignored and never stored), or an HTML
report file someone uploads. Each gives the failing tests' names, their
tracebacks and, where the run uploaded it (upload-test-code), the test code.

The code the fix is made against: the file pytest named for the test, read
from the run's own copy (test_code/ in its S3 folder), else from GitHub at the
commit the run tested (the App has Contents: read; the report records the
commit), else from a local clone of the test repo (local development).

Proposing a fix (propose): Claude on Bedrock, same client as
failure_analysis.py, gets the failure (traceback, report text, log) and the
files, and answers in a fixed JSON shape: a diagnosis, whether the test or
the product is at fault, and edits as exact find/replace pairs on those files.
apply_edits applies them here, so a find that isn't in the file is reported,
not guessed. The person reviews the diff, can edit the result, and either
copies it, re-runs the test with it on their laptop, or opens a draft PR.

Opening a draft PR (open_pr): dispatches the test repo's portal-fix-pr.yml
with the diff, which only accepts changes under bot_tests/, re-checks
everything (scripts/portal/apply_fix.py) and opens a DRAFT PR. Nothing is
merged by the portal.
"""

import base64
import difflib
import html
import json
import re
import threading
from pathlib import Path
from urllib.parse import unquote, urlsplit

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from tdi_portal import failure_analysis as fa
from tdi_portal import s3_reports
from tdi_portal import test_runs as tr

WORKFLOW = "portal-fix-pr.yml"
MAX_UPLOAD_BYTES = 20_000_000
MAX_FILE_CHARS = 60_000         # one file shown to the model
MAX_FILES = 4                   # the test's file + helpers it uses
MAX_FAILURE_CHARS = 14_000
MAX_EDITS = 12
MAX_PATCH_BYTES = 300_000
MAX_NOTE = 500
_BRANCH_SAFE = re.compile(r"[^a-z0-9._-]+")
# What a fix may change: test code and its data (the PR workflow checks this too).
_ALLOWED_PATH = re.compile(r"bot_tests/[A-Za-z0-9_./-]+")

FIX_SCHEMA = {
    "type": "object",
    "properties": {
        "diagnosis": {"type": "string"},
        "fault": {"type": "string", "enum": ["test", "product", "environment", "unclear"]},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "summary": {"type": "string"},
        "edits": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "find": {"type": "string"},
                    "replace": {"type": "string"},
                    "why": {"type": "string"},
                },
                "required": ["path", "find", "replace", "why"],
                "additionalProperties": False,
            },
        },
        "verify": {"type": "string"},
    },
    "required": ["diagnosis", "fault", "confidence", "summary", "edits", "verify"],
    "additionalProperties": False,
}


class FixError(ValueError):
    """Something the person can act on; the message says what."""


# ---- where the failure comes from ----

def report_key_from_link(link: str) -> str:
    """The report's S3 key from anything that names it: the portal's own
    /reports/ci/<key> or /api/report?key=<key> link, a CloudFront or S3 URL
    of the report (as posted in Slack; its query string, the signature, is
    dropped), or the key itself. FixError if it isn't a report."""
    link = (link or "").strip().strip("<>").split("|", 1)[0]  # Slack wraps links as <url|text>
    if not link:
        raise FixError("Paste a report link.")
    key = ""
    if "://" in link or link.startswith("/"):
        parts = urlsplit(link)
        path = unquote(parts.path)
        if "/reports/ci/" in path:
            key = path.split("/reports/ci/", 1)[1]
        elif path.rstrip("/").endswith("/api/report"):
            key = dict(p.split("=", 1) for p in parts.query.split("&") if "=" in p).get("key", "")
            key = unquote(key)
        else:
            key = path.lstrip("/")
            host = parts.hostname or ""
            if host.startswith(s3_reports.BUCKET + ".") or host.startswith("s3.") and key.startswith(s3_reports.BUCKET + "/"):
                key = key.removeprefix(s3_reports.BUCKET + "/")
    else:
        key = link
    key = key.strip("/")
    if not s3_reports.is_report_key(key):
        raise FixError("That isn't a link to a test report (…/<project>/<env>/<test>/<run>/<file>.html).")
    return key


def failure_from_report(key: str, wanted: list[str] | None = None) -> dict:
    """The failure in one stored report: {"source", "project", "env", "test",
    "run_folder", "report_key", "cases": [{"name", "text"}], "logs": [text],
    "code_files": [s3 keys]}. FixError when it has no failing case."""
    project, env, test, run, _ = key.split("/")
    try:
        page = s3_reports.read_text(key, fa.MAX_REPORT_BYTES)
    except (BotoCoreError, ClientError):
        raise FixError("The report couldn't be read. It may have been deleted.") from None
    names = wanted or s3_reports._failed_tests(page[: s3_reports.SUMMARY_BYTES]) or _failed_in(page)
    if not names:
        raise FixError("That report has no failing tests.")
    run_folder = key.rsplit("/", 1)[0]
    logs, code_files = [], []
    try:
        files = s3_reports.run_files(run_folder)
        for k in files:
            if k.endswith(".log") and k.count("/") == run_folder.count("/") + 1:
                logs.append(fa.log_text(s3_reports.read_text(k, fa.MAX_LOG_BYTES, tail=True), names))
        code_files = [k for k in files if k.startswith(f"{run_folder}/{fa.CODE_FOLDER}") and k.endswith(".py")]
    except (BotoCoreError, ClientError):
        pass
    try:
        sha = s3_reports.metadata(key).get("github_sha", "")
    except (BotoCoreError, ClientError):
        sha = ""
    return {
        "source": "report", "project": project, "env": env, "test": test, "run_folder": run_folder, "report_key": key,
        # The commit the report's run tested, which the fix applies to; "" for older reports.
        "commit": sha if re.fullmatch(r"[0-9a-f]{40}", sha) else "",
        "cases": [{"name": n, "text": fa.case_text(page, n)[:MAX_FAILURE_CHARS]} for n in names[: fa.MAX_CASES_PER_RUN]],
        "logs": [fa._redact(t) for t in logs][:2], "code_files": code_files,
    }


def failure_from_html(data: bytes, filename: str = "") -> dict:
    """The failure in an uploaded HTML report (no S3 folder: no log or code
    copy, so the code comes from the test repo checkout)."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise FixError(f"That file is larger than {MAX_UPLOAD_BYTES // 1_000_000} MB.")
    page = data.decode("utf-8", "ignore")
    if "<html" not in page[:5000].lower() and "data-jsonblob" not in page:
        raise FixError("That doesn't look like an HTML test report.")
    names = s3_reports._failed_tests(page[: s3_reports.SUMMARY_BYTES]) or _failed_in(page)
    if not names:
        raise FixError("No failing test was found in that report.")
    project = next((p for p in tr.SECRETS if f"bot_tests/{p}/" in page), "")
    return {
        "source": "upload", "project": project, "env": "", "test": filename[:120], "run_folder": "", "report_key": "", "commit": "",
        "cases": [{"name": n, "text": fa.case_text(page, n)[:MAX_FAILURE_CHARS]} for n in names[: fa.MAX_CASES_PER_RUN]],
        "logs": [], "code_files": [],
    }


def failure_from_results(project: str, env: str, results: list[dict], log: list[str], report_key: str = "") -> dict:
    """The failure of a run started on the tab (its live results), with its
    report's details when the report has been found."""
    if report_key and s3_reports.is_report_key(report_key):
        try:
            got = failure_from_report(report_key, [r["id"].split("::")[-1] for r in results])
            return {**got, "source": "run"}
        except FixError:
            pass
    cases = [{"name": r["id"].split("::")[-1], "text": f"{r['id']}\n{r.get('message', '')}"} for r in results]
    if not cases:
        raise FixError("This run has no failing tests to fix.")
    return {"source": "run", "project": project, "env": env, "test": "portal_run", "run_folder": "", "report_key": "", "commit": "",
            "cases": cases[: fa.MAX_CASES_PER_RUN], "logs": [fa._redact("\n".join(log))[-fa.MAX_CHARS_PER_LOG:]] if log else [],
            "code_files": []}


SHA = re.compile(r"[0-9a-f]{40}")


def failure_from_local(project: str, env: str, results: list[dict], log: str, pages: dict | None = None) -> dict:
    """A laptop run's failure: the runner's pytest output (the FAILURES
    section, the real tracebacks), split per failed test, with what each
    failed UI test's page showed when it failed (URL, title, accessibility
    tree) where the runner captured it."""
    cases = []
    pages = pages or {}
    for r in results:
        name = r["id"].split("::")[-1]
        block = ""
        if log:
            m = re.search(rf"_{{3,}} [^\n]*{re.escape(name)}[^\n]* _{{3,}}\n(.*?)(?=\n_{{3,}} |\n=+ |\Z)", log, re.S)
            block = m.group(0) if m else ""
        text = f"{r['id']}\n{block or r.get('message', '')}"
        page = next((v for k, v in pages.items() if isinstance(v, dict) and (k == r["id"] or k.endswith("::" + name))), None)
        if page:
            aria = str(page.get("aria", "")).strip()
            text += (f"\n\nTHE PAGE WHEN IT FAILED\nurl: {str(page.get('url', ''))[:500]}\ntitle: {str(page.get('title', ''))[:200]}"
                     f"\naccessibility tree (roles and names, what locators match):\n"
                     + (aria[:8000] if aria else "(empty: nothing had rendered on the page yet)"))
        cases.append({"name": name, "text": fa._redact(text)[:MAX_FAILURE_CHARS]})
    if not cases:
        raise FixError("This run has no failing tests to fix.")
    return {"source": "laptop", "project": project, "env": env, "test": "your laptop", "run_folder": "", "report_key": "",
            "commit": "", "cases": cases[: fa.MAX_CASES_PER_RUN], "logs": [fa._redact(log)[-fa.MAX_CHARS_PER_LOG:]] if log else [],
            "code_files": []}


def _failed_in(page: str) -> list[str]:
    """Failing test names anywhere in a report, when the summary has none."""
    return list(dict.fromkeys(re.findall(r"(?:FAILED|ERROR) [\w./-]+\.py::(?:\w+::)?(test_\w+(?:\[[^\]\s]*\])?)", html.unescape(page))))[:10]


# ---- the code ----

def _repo_checkout() -> Path | None:
    return tr._local_repo()


def locate(failure: dict) -> dict[str, str]:
    """{repo path: source} for the failing tests' files (and the conftest.py
    files above them), from the run's test_code/ copy, else the checkout.
    FixError when the code can't be found anywhere."""
    names = [c["name"].split("[")[0] for c in failure["cases"]]
    texts = [c["text"] for c in failure["cases"]] + failure["logs"]
    printed = {}
    for text in texts:
        for path, function in fa._TEST_PATH_RE.findall(text):
            printed.setdefault(function, path.lstrip("./"))
    files: dict[str, str] = {}
    # 1. The run's own copy: exactly the code that failed.
    project_root = f"bot_tests/{failure['project']}/"
    if failure["code_files"]:
        prefix = f"{failure['run_folder']}/{fa.CODE_FOLDER}"
        for name in names:
            for key in sorted(failure["code_files"], key=lambda k: not k.endswith("/" + printed.get(name, "~"))):
                text = s3_reports.read_text(key, fa.MAX_CODE_BYTES)
                if fa._function_source(text, name):
                    files[key.removeprefix(prefix)] = text
                    break
    # 2. GitHub, at the commit that failed (else the default branch).
    missing = [n for n in names if not any(fa._function_source(t, n) for t in files.values())]
    if missing:
        files.update(_from_github(failure, missing, printed))
    # 3. A local checkout (local development).
    repo = _repo_checkout()
    if repo is not None:
        root = repo / "bot_tests" / failure["project"]
        for name in names:
            if any(fa._function_source(t, name) for t in files.values()):
                continue
            hint = printed.get(name, "")
            candidates = ([repo / hint] if hint and (repo / hint).is_file() else []) + sorted(root.rglob("test_*.py")) + sorted(root.rglob("smoke_*.py"))
            for path in candidates:
                try:
                    text = path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                if fa._function_source(text, name):
                    files[path.relative_to(repo).as_posix()] = text
                    break
    if not files:
        raise FixError("The failing test's code couldn't be found in the test repo. If it was renamed or deleted since "
                       "the run, run it again from Run tests.")
    # The nearest conftest.py of each file: fixtures are a common cause.
    # The nearest one may be a few folders up (okta_one/ui_tests/conftest.py
    # for ui_tests/suite_6_…/test_x.py); the project's own is the last tried.
    ref = failure.get("commit") or "main"
    for path in list(files)[:2]:
        parent = Path(path).parent
        while parent.as_posix().count("/") >= 1 and len(files) < MAX_FILES:
            rel = f"{parent.as_posix()}/conftest.py"
            if rel in files:
                break
            if text := _github_file(rel, ref):
                files[rel] = text
                break
            parent = parent.parent
    if repo is not None:
        for path in list(files)[:2]:
            conftest = repo / Path(path).parent / "conftest.py"
            rel = conftest.relative_to(repo).as_posix() if conftest.is_file() else ""
            if rel and rel not in files and len(files) < MAX_FILES:
                try:
                    files[rel] = conftest.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    pass
    # Only the failure's own project's code: that's what the person's access was checked for.
    return {p: t for p, t in list(files.items())[:MAX_FILES] if _ALLOWED_PATH.fullmatch(p) and p.startswith(project_root)}


def _github_file(path: str, ref: str) -> str | None:
    from tdi_portal import github_actions as gh
    try:
        return gh.read_file(gh.REPOS[0], path, ref)
    except Exception:  # noqa: BLE001 - GitHub unreachable / not connected: try the next source
        return None


def _from_github(failure: dict, names: list[str], printed: dict[str, str]) -> dict[str, str]:
    """{path: source} for the tests' files from GitHub: the path pytest printed
    (relative to the suite's own pytest.ini folder in some suites, so matched
    by its ending), else every test file of the project, searched by name."""
    from tdi_portal import github_actions as gh
    ref = failure.get("commit") or "main"
    try:
        tree = gh.repo_tree(gh.REPOS[0], ref)
    except Exception:  # noqa: BLE001
        return {}
    if not failure["project"]:
        return {}
    root = f"bot_tests/{failure['project']}/"
    tests = [p for p in tree["files"] if p.startswith(root) and p.rsplit("/", 1)[-1].startswith(("test_", "smoke_")) and p.endswith(".py")]
    out: dict[str, str] = {}
    for name in names:
        hint = printed.get(name, "")
        ordered = sorted(tests, key=lambda p: not (hint and (p == hint or p.endswith("/" + hint))))
        # Only the printed file, or a search of at most 40 files: each is one call.
        for path in (ordered[:1] if hint and ordered and (ordered[0] == hint or ordered[0].endswith("/" + hint)) else ordered[:40]):
            text = out.get(path) or _github_file(path, ref)
            if text and fa._function_source(text, name):
                out[path] = text
                break
    return out


# ---- the fix ----

_cache: dict[tuple, dict] = {}
_cache_lock = threading.Lock()


def build_prompts(failure: dict, files: dict[str, str], hint: str = "") -> tuple[str, str]:
    system = (
        "You fix failing automated tests (pytest, Playwright, API tests for Okta's chatbots). You get the failure "
        "and the test's code. Decide first whether the TEST is wrong (outdated locator or expected text, missing "
        "wait, wrong test data, flaky timing, bad fixture) or the PRODUCT is (a real bug the test caught correctly), "
        "or the environment (outage, expired credentials). When the failure includes THE PAGE WHEN IT FAILED, "
        "use its accessibility tree to see what the page really shows: a locator that matches nothing there is "
        "usually outdated, and the tree names the element to use instead. An empty or nearly empty tree means the "
        "page hadn't rendered yet: the fix is then a wait (as the file's other tests do it), not a new name; never "
        "claim the tree shows an element it doesn't list. Only propose edits when the test is at fault or a wait/"
        "retry is the right fix; never weaken an assertion just to make it pass when the product is wrong: say "
        "fault=product and return no edits. Keep edits minimal and in the file's own style.\n"
        "Edits are exact find/replace pairs: `find` must be copied verbatim from the file shown (including "
        "indentation), long enough to occur once, and `replace` is what it becomes. Only edit the files shown, "
        "only under bot_tests/. Never touch credentials, secrets or tokens, and never add any.\n"
        "Answer in the JSON shape given: diagnosis (2-4 sentences, what failed and why), fault, confidence, "
        "summary (one line, a PR title, at most 70 characters), edits (at most 12), verify (how to check the fix, "
        "one or two sentences)."
    )
    lines = [f"Project: {failure['project'] or 'unknown'} · environment: {failure['env'] or 'unknown'}", "", "FAILURE"]
    for c in failure["cases"]:
        lines += [f"--- {c['name']}", fa._redact(c["text"])[:MAX_FAILURE_CHARS]]
    for log in failure["logs"]:
        lines += ["", "CI LOG (failing part)", log[: fa.MAX_CHARS_PER_LOG]]
    for path, text in files.items():
        lines += ["", f"FILE {path}", "```python", text[:MAX_FILE_CHARS], "```"]
    if hint.strip():
        lines += ["", "WHAT THE PERSON SAYS", hint.strip()[:MAX_NOTE]]
    return system, "\n".join(lines)


def propose(failure: dict, files: dict[str, str], hint: str = "") -> dict:
    """{"diagnosis", "fault", "confidence", "summary", "verify", "edits",
    "failed_edits", "patch", "changed": {path: new text}}. Raises
    BotoCoreError/ClientError (Bedrock) or ValueError (an unusable answer)."""
    key = (json.dumps(failure, sort_keys=True), json.dumps(files, sort_keys=True), hint.strip())
    with _cache_lock:
        if key in _cache:
            return _cache[key]
    answer = _invoke(*build_prompts(failure, files, hint))
    edits = [e for e in answer.get("edits", [])[:MAX_EDITS] if isinstance(e, dict)]
    changed, failed = apply_edits(files, edits)
    result = {
        "diagnosis": str(answer.get("diagnosis", ""))[:1500], "fault": answer.get("fault", "unclear"),
        "confidence": answer.get("confidence", "low"), "summary": str(answer.get("summary", ""))[:100],
        "verify": str(answer.get("verify", ""))[:500],
        "edits": [{"path": e["path"], "why": str(e.get("why", ""))[:300]} for e in edits if e.get("path") in files],
        "failed_edits": failed, "changed": changed, "patch": make_patch(files, changed),
    }
    with _cache_lock:
        _cache[key] = result
    return result


def apply_edits(files: dict[str, str], edits: list[dict]) -> tuple[dict[str, str], list[str]]:
    """({path: new text} for the files the edits change, [why each failed edit
    didn't apply]). A find must occur exactly once in the file as it is so far."""
    out, failed = dict(files), []
    for e in edits:
        path, find, replace = str(e.get("path", "")), str(e.get("find", "")), str(e.get("replace", ""))
        if path not in out:
            failed.append(f"{path or '?'}: not one of the files shown")
            continue
        if not find or out[path].count(find) != 1:
            failed.append(f"{path}: the text to replace {'is not in' if find not in out[path] else 'appears more than once in'} the file")
            continue
        out[path] = out[path].replace(find, replace, 1)
    return {p: t for p, t in out.items() if t != files[p]}, failed


def make_patch(original: dict[str, str], changed: dict[str, str]) -> str:
    """A unified diff (git apply-able) of the changed files."""
    parts = []
    for path, new in changed.items():
        old = original.get(path, "")
        diff = difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{path}", f"b/{path}")
        text = "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in diff)
        if text:
            parts.append(f"diff --git a/{path} b/{path}\n{text}")
    return "".join(parts)


def _invoke(system_prompt: str, user_prompt: str) -> dict:
    bedrock = boto3.client("bedrock-runtime", region_name=fa.REGION,
                           config=Config(read_timeout=240, retries={"total_max_attempts": 1}))
    response = bedrock.invoke_model(
        modelId=fa.MODEL_ID,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 16000,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "output_config": {"format": {"type": "json_schema", "schema": FIX_SCHEMA}},
        }),
    )
    body = json.loads(response["body"].read())
    if body.get("stop_reason") == "refusal":
        raise ValueError("the model declined to answer")
    if body.get("stop_reason") == "max_tokens":
        raise ValueError("the model's answer was cut off")
    text = "".join(b["text"] for b in body.get("content", []) if b.get("type") == "text").strip()
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError("the model's answer wasn't in the expected format") from None


# ---- the draft PR ----

def check_patch(patch: str, project: str = "") -> list[str]:
    """The changed paths; FixError unless the PR workflow will accept it,
    and, given a project, unless every path is in that project's folder (the
    one the person's Trigger jobs permission was checked for)."""
    if not patch.strip():
        raise FixError("There's no change to open a PR with.")
    if len(patch.encode()) > MAX_PATCH_BYTES:
        raise FixError("The change is too large for one fix PR.")
    paths = list(dict.fromkeys(re.findall(r"^\+\+\+ b/(\S+)", patch, re.M)))
    if not paths or len(paths) > 20:
        raise FixError("A fix PR changes between 1 and 20 files.")
    # Also the "a/" side and every diff header: a rename or deletion names its
    # file there only.
    named = paths + re.findall(r"^--- a/(\S+)", patch, re.M)
    named += [p for pair in re.findall(r"^diff --git a/(\S+) b/(\S+)", patch, re.M) for p in pair]
    for p in dict.fromkeys(named):
        if not _ALLOWED_PATH.fullmatch(p) or ".." in p.split("/"):
            raise FixError(f"A fix may only change files under bot_tests/: {p}")
        if project and not p.startswith(f"bot_tests/{project}/"):
            raise FixError(f"This fix is for {project}, so it may only change files under bot_tests/{project}/: {p}")
    return paths


def existing_fixes(paths: list[str], tests: list[str]) -> list[dict]:
    """Unmerged branches (a fix PR, the portal's or anyone's) that already
    change one of these files, to say so before a second fix is raised:
    [{"branch", "title", "who", "when", "url", "files", "portal", "same_test"}].
    Who raised it and its title come from the portal's records, for fix PRs
    opened from the portal."""
    from tdi_portal import db
    from tdi_portal import github_actions as gh
    try:
        branches = gh.branches_touching(gh.REPOS[0], paths)
    except Exception:  # noqa: BLE001 - GitHub unreachable: no warning rather than no PR
        return []
    try:
        records = {r["branch"]: r for r in db.fix_prs()}
    except Exception:  # noqa: BLE001
        records = {}
    names = {t.split("::")[-1].split("[")[0] for t in tests}
    out = []
    for b in branches:
        rec = records.get(b["branch"], {})
        title = rec.get("title", "")
        out.append({**b, "title": title or b["branch"], "who": rec.get("email", ""), "when": rec.get("started_at", 0),
                    # Its title or branch names one of these tests: very likely the same fix.
                    "same_test": any(n and (n in title or n.replace("_", "-") in b["branch"]) for n in names)})
    return sorted(out, key=lambda f: (not f["same_test"], not f["portal"], -f["when"]))


def branch_name(summary: str, email: str, stamp: str) -> str:
    who = email.split("@", 1)[0].lower()
    slug = _BRANCH_SAFE.sub("-", summary.lower()).strip("-")[:40] or "test"
    return f"portal-fix/{_BRANCH_SAFE.sub('-', who)[:20]}/{slug}-{stamp}"


def pr_body(fix: dict, failure: dict, email: str, edited: bool) -> str:
    src = {"run": "a run started on the portal's Run tests tab", "report": "a stored report",
           "laptop": "a run on the author's laptop (Run tests → Debug on my laptop)",
           "upload": "an uploaded HTML report"}.get(failure["source"], failure["source"])
    lines = [
        "> Draft prepared on the TDI DevProd portal (Run tests → Fix). **Review before merging.**",
        "",
        f"**Failing:** {', '.join('`' + c['name'] + '`' for c in failure['cases'])}",
        f"**Where:** {failure['project'] or '?'} · {(failure['env'] or '?').upper()} · from {src}",
        f"**Prepared by:** {email}" + (" (edited after the AI's proposal)" if edited else ""),
        "",
        "### Why it failed",
        fix.get("diagnosis", ""),
        "",
        f"**Fault:** {fix.get('fault', '?')} · **confidence:** {fix.get('confidence', '?')}",
        "",
        "### What changed",
        *[f"- `{e['path']}`: {e['why']}" for e in fix.get("edits", [])],
        "",
        "### How to verify",
        fix.get("verify", ""),
    ]
    if failure.get("report_key"):
        lines += ["", f"Report: {s3_reports.report_link(failure['report_key'])} (on the portal)"]
    return "\n".join(lines)[:60000]


def dispatch_inputs(base: str, branch: str, title: str, body: str, patch: str, email: str) -> dict[str, str]:
    return {
        "base": base, "branch": branch, "title": title[:100], "requested_by": email[:100],
        "body_b64": base64.b64encode(body.encode()).decode(),
        "patch_b64": base64.b64encode(patch.encode()).decode(),
    }
