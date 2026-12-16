#!/usr/bin/env python3
"""Debug tests on your laptop from the TDI portal's Run tests tab.

    python scripts/portal/local_runner.py          # from the repo root, in the repo's venv

Start it, pair it once (it prints a code; enter it in the portal under Run
tests → On my laptop), then pick tests in the portal and press Debug. The
tests run here, in this checkout, with a visible browser if you ask for one,
and the portal shows each result as it finishes.

How it's kept safe (it starts pytest, so anything that can talk to it could):

- It listens on 127.0.0.1 only, and answers only requests addressed to
  127.0.0.1 or localhost (a malicious site's DNS-rebound name is refused).
- Only the portal's pages may call it: the request's Origin must be one of
  --allow-origin (the live portal, by default). A browser always sends the
  true Origin, so another site you visit can't pass itself off as the portal.
- Every call but /v1/hello needs the pairing token, a random secret made at
  start. The portal keeps it in your browser only; it never reaches the
  portal's server. Restarting the runner makes a new one.
- A run is checked with check_selection.py, the same rules CI uses: node ids
  under bot_tests/<project>/, labels joined by and/or/not, environments the
  project has a test user for, and on PROD `not changes_data`. pytest is
  started with an argument list, never through a shell.
- UAT and PROD runs wait for you to type y here (--no-confirm turns that off).
- One run at a time. Results stay on this laptop: nothing is uploaded to S3,
  the Dashboard or Slack. The HTML report is saved under reports/local/.

It runs whatever is in this checkout, including uncommitted changes: that's
the point of debugging. The portal shows the branch, commit and whether the
tree is dirty, so a local result is never mistaken for a CI one.

Your own AWS SSO session reads the test user from Secrets Manager, exactly as
when you run pytest by hand (`aws sso login` first). Standard library only.
"""

import argparse
import json
import os
import queue
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import apply_fix  # noqa: E402
import check_selection as rules  # noqa: E402

VERSION = 1
DEFAULT_PORT = 8765
DEFAULT_ORIGINS = ("https://tdi-devprod-portal.atko.ai",)
MAX_BODY = 64 * 1024
LOG_LINES = 400
MAX_FULL_LOG = 20000
MAX_FILE_BYTES = 400_000
RUN_ID = re.compile(r"[a-f0-9]{12}")
# Environment the run gets from this shell; everything else is set per run.
DROP_ENV = ("GITHUB_RUN_ID", "GITHUB_ACTIONS", "S3_REPORT_BUCKET", "REPORTS_S3_BUCKET", "PWDEBUG", "PORTAL_PROGRESS_ATTEMPT")


def _git(repo: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


# What the suites import at collection (the framework and its pytest plugins).
# Without them every run fails in a conftest, so the runner refuses to start.
REQUIRED = (("pytest", "pytest"), ("pytest_asyncio", "pytest-asyncio"), ("tdi_ai_testing", "tdi-ai-testing"),
            ("playwright", "playwright"), ("pytest_html", "pytest-html"))


def missing_packages() -> list[str]:
    import importlib.util
    return [name for module, name in REQUIRED if importlib.util.find_spec(module) is None]


# ---- AWS sign-in (the tests read their test user from Secrets Manager) ----

AWS_CHECK_SECONDS = 60
_aws_cache: dict = {"at": 0.0, "value": None}
_aws_lock = threading.Lock()


def aws_status(force: bool = False) -> dict:
    """{"ok": bool, "who": "user@okta.com" or the role, "profile", "region",
    "error": why not}. STS GetCallerIdentity: any signed-in session may call
    it, it needs no permission and returns nothing secret. Cached for a
    minute, so the portal's polls don't call AWS each time."""
    with _aws_lock:
        hit = _aws_cache["value"]
        if hit is not None and not force and time.time() - _aws_cache["at"] < AWS_CHECK_SECONDS:
            return hit
    profile = os.environ.get("AWS_PROFILE", "")
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION", "")
    out = {"ok": False, "who": "", "profile": profile, "region": region, "error": ""}
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, ProfileNotFound
        try:
            session = boto3.session.Session(profile_name=profile or None, region_name=region or "us-west-2")
            ident = session.client("sts", config=Config(connect_timeout=5, read_timeout=8,
                                                        retries={"total_max_attempts": 1})).get_caller_identity()
            arn = ident.get("Arn", "")
            # assumed-role/AWSReservedSSO_PowerUser_…/someone@okta.com → someone@okta.com (role)
            parts = arn.split("/")
            out.update(ok=True, who=parts[-1] if len(parts) >= 3 else arn,
                       role=parts[1].removeprefix("AWSReservedSSO_").rsplit("_", 1)[0] if len(parts) >= 3 else "")
        except ProfileNotFound:
            out["error"] = f"There's no AWS profile named {profile}. Set AWS_PROFILE to one in ~/.aws/config."
        except NoCredentialsError:
            out["error"] = ("Not signed in to AWS. Run: aws sso login --profile okta-bt-ia-devprod-cicd, then restart the runner "
                            "with AWS_PROFILE=okta-bt-ia-devprod-cicd set.")
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            out["error"] = ("Your AWS session has expired. Run aws sso login (no restart needed)."
                            if code in ("ExpiredToken", "ExpiredTokenException", "InvalidClientTokenId", "UnrecognizedClientException")
                            else f"AWS refused the check ({code or 'error'}).")
        except BotoCoreError as e:
            msg = str(e)
            out["error"] = ("Your AWS SSO session has expired. Run aws sso login (no restart needed)."
                            if "sso" in msg.lower() or "token" in msg.lower() else f"AWS couldn't be reached ({type(e).__name__}).")
    except ImportError:
        out["error"] = "boto3 isn't installed in this Python, so AWS can't be checked."
    if not profile and not out["ok"]:
        out["error"] = out["error"] or "Set AWS_PROFILE (e.g. okta-bt-ia-devprod-cicd) before starting the runner."
    with _aws_lock:
        _aws_cache.update(at=time.time(), value=out)
    return out


def pairing_code(token: str) -> str:
    """The token as the user types it: groups of 4, easy to read back."""
    return "-".join(token[i:i + 4] for i in range(0, len(token), 4))


class Run:
    def __init__(self, run_id: str, spec: dict, ids: list[str], expr: str, repo: Path):
        self.id, self.spec, self.ids, self.expr, self.repo = run_id, spec, ids, expr, repo
        self.state = "waiting_approval"   # → running → finished | stopped | rejected | failed
        self.message = ""
        self.exit_code = None
        self.started_at, self.finished_at = time.time(), None
        self.log: list[str] = []
        self.full_log: list[str] = []   # every line, for /failure (the fixer needs the tracebacks)
        self.proc: subprocess.Popen | None = None
        self.out_dir = repo / "reports" / "local" / run_id
        self.progress_file = self.out_dir / "progress.json"
        self.report = self.out_dir / "report.html"
        self.lock = threading.Lock()

    def argv(self) -> list[str]:
        s = self.spec
        args = [sys.executable, "-m", "pytest", *self.ids, "-p", "progress_plugin", "-p", "browser_capture", "-v", "--tb=short",
                f"--html={self.report}", "--self-contained-html", "-o", "console_output_style=classic"]
        if self.expr:
            args += ["-m", self.expr]
        if s["workers"] != "0" and not s["inspector"]:
            args += ["-n", s["workers"]]
        if s["stop_first"]:
            args.append("-x")
        if s["show_output"]:
            args.append("-s")
        return args

    def env(self) -> dict:
        s = self.spec
        env = {k: v for k, v in os.environ.items() if k not in DROP_ENV}
        target = rules.TARGETS[s["project"]][s["environment"]]
        env.update({
            "TEST_ENV": s["environment"], "SECRET_NAME_LOCATOR": rules.SECRETS[s["project"]][s["environment"]],
            "PROJECT_NAME": s["project"], "BASE_URL": target, "STUDIO_BASE_URL": target, "SMOKE_TEST_BASE_URL": target,
            "PLAYWRIGHT_HEADLESS": "0" if s["headed"] or s["inspector"] else "1",
            "PLAYWRIGHT_SLOW_MO": str(s["slow_mo"]),
            "PORTAL_PROGRESS_FILE": str(self.progress_file),
            # What a failed UI test's page showed, for the portal's fixer (browser_capture.py).
            "PORTAL_PAGE_STATE": "1", "PORTAL_CAPTURE_DIR": str(self.out_dir / "capture"),
            "PYTHONPATH": os.pathsep.join(filter(None, [str(HERE), env.get("PYTHONPATH", "")])),
            "PYTHONUNBUFFERED": "1",
            # Results stay on this laptop: suites that upload their own reports
            # (openevals) skip it when this is set.
            "PORTAL_NO_PUBLISH": "1",
        })
        if s["inspector"]:
            # Playwright Inspector: headed, pauses before each action, step with its toolbar.
            env["PWDEBUG"] = "1"
        return env

    def start(self):
        self.out_dir.mkdir(parents=True, exist_ok=True)
        with self.lock:
            if self.state != "waiting_approval":
                return
            self.state = "running"
        try:
            # Its own process group, so Stop ends pytest and every browser it opened.
            self.proc = subprocess.Popen(self.argv(), cwd=self.repo, env=self.env(), stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True)
        except OSError as e:
            self._finish("failed", f"pytest couldn't start: {e}")
            return
        print(f"▶  {self.id}: {len(self.ids)} path(s) on {self.spec['environment'].upper()}"
              + (f", -m \"{self.expr}\"" if self.expr else ""), flush=True)
        for line in self.proc.stdout:
            line = line.rstrip("\n")
            print(f"   {line}", flush=True)
            with self.lock:
                self.log.append(line[:2000])
                del self.log[:-LOG_LINES]
                if len(self.full_log) < MAX_FULL_LOG:
                    self.full_log.append(line[:4000])
        code = self.proc.wait()
        with self.lock:
            stopped = self.state == "stopping"
        self._finish("stopped" if stopped else "finished", "", code)

    def _finish(self, state: str, message: str, code=None):
        with self.lock:
            self.state, self.message, self.exit_code, self.finished_at = state, message, code, time.time()
        print(f"■  {self.id}: {state}" + (f" (exit {code})" if code is not None else "") + (f": {message}" if message else ""),
              flush=True)

    def stop(self):
        with self.lock:
            if self.state == "waiting_approval":
                self.state, self.finished_at, self.message = "stopped", time.time(), "Stopped before it started."
                return
            if self.state != "running" or self.proc is None:
                return
            self.state = "stopping"
        try:
            os.killpg(self.proc.pid, signal.SIGINT)
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    def failure(self, test_id: str = "") -> dict:
        """The pytest output for the failed tests (the FAILURES section, each
        test's block), so the portal's fixer works from the real traceback."""
        with self.lock:
            text = "\n".join(self.full_log)
        start = re.search(r"^=+ (FAILURES|ERRORS) =+$", text, re.M)
        section = text[start.start():] if start else text[-20000:]
        if test_id:
            name = test_id.split("::")[-1]
            blocks = re.split(r"(?m)^_{3,} (.+?) _{3,}$", section)
            # [before, title1, body1, title2, body2, ...]
            picked = [f"___ {blocks[i]} ___{blocks[i + 1]}" for i in range(1, len(blocks) - 1, 2) if name in blocks[i]]
            if picked:
                section = "\n".join(picked)
        # The PR's base must exist on GitHub: the newest commit this checkout
        # shares with the remote's default branch, not a local-only one.
        base = _git(self.repo, "merge-base", "HEAD", "origin/HEAD") or _git(self.repo, "merge-base", "HEAD", "origin/main")
        # One file per xdist worker (page_state.gw0.json …), or one without.
        pages = {}
        for f in sorted((self.out_dir / "capture").glob("page_state*.json")):
            try:
                pages.update(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        if test_id:
            pages = {k: v for k, v in pages.items() if k == test_id or k.endswith("::" + test_id.split("::")[-1])}
        return {"id": self.id, "log": section[-60000:], "commit": base, "pages": pages,
                "dirty": bool(_git(self.repo, "status", "--porcelain", "--untracked-files=no")),
                "project": self.spec["project"], "environment": self.spec["environment"]}

    def view(self) -> dict:
        try:
            progress = json.loads(self.progress_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            progress = None
        with self.lock:
            return {
                "id": self.id, "state": self.state, "message": self.message, "exit_code": self.exit_code,
                "started_at": self.started_at, "finished_at": self.finished_at, "progress": progress,
                "log": self.log[-120:], "project": self.spec["project"], "environment": self.spec["environment"],
                "report": str(self.report) if self.report.exists() else "",
            }


class Runner:
    def __init__(self, repo: Path, origins: set[str], confirm_envs: set[str], refuse_envs: set[str], token: str):
        self.repo, self.origins, self.token = repo, origins, token
        self.confirm_envs, self.refuse_envs = confirm_envs, refuse_envs
        self.runs: dict[str, Run] = {}
        self.current: Run | None = None
        self.lock = threading.Lock()
        self.approvals: "queue.Queue[Run]" = queue.Queue()
        self.applied = ""   # the fix applied from the portal, until it's undone

    def info(self) -> dict:
        return {
            "version": VERSION, "repo": self.repo.name, "branch": _git(self.repo, "rev-parse", "--abbrev-ref", "HEAD"),
            "commit": _git(self.repo, "rev-parse", "--short", "HEAD"),
            "dirty": bool(_git(self.repo, "status", "--porcelain", "--untracked-files=no")),
            "python": sys.version.split()[0], "aws_profile": os.environ.get("AWS_PROFILE", ""), "aws": aws_status(),
            "busy": bool(self.current and self.current.state in ("waiting_approval", "running", "stopping")),
            "confirm_envs": sorted(self.confirm_envs), "fix_applied": bool(self.applied), "can_fix": True,
        }

    # ---- fixing (the portal's Fix flow, for tests run here) ----

    def read_files(self, paths: list) -> dict:
        """{path: text} for test files under bot_tests/ in this checkout, as they
        are now (local edits included), for the fixer to work from."""
        out = {}
        for p in paths[:10]:
            p = str(p)
            if not apply_fix.ALLOWED.fullmatch(p) or ".." in p.split("/"):
                continue
            f = self.repo / p
            if f.is_file() and f.stat().st_size <= MAX_FILE_BYTES:
                out[p] = f.read_text(encoding="utf-8", errors="replace")
        return out

    def find_files(self, project: str, names: list) -> dict:
        """The files that define these test functions in a project, when the
        portal doesn't know the path (the runner does: it has the checkout)."""
        root = self.repo / "bot_tests" / project
        if project not in rules.PROJECTS or not root.is_dir():
            return {}
        wanted = {re.sub(r"\[.*", "", str(n)) for n in names[:5]}
        out = {}
        for f in sorted([*root.rglob("test_*.py"), *root.rglob("smoke_*.py")]):
            try:
                text = f.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if any(re.search(rf"^\s*(async\s+)?def {re.escape(n)}\b", text, re.M) for n in wanted):
                out[f.relative_to(self.repo).as_posix()] = text
            if len(out) >= 3:
                break
        return out

    def _busy(self) -> bool:
        return bool(self.current and self.current.state in ("waiting_approval", "running", "stopping"))

    def apply(self, patch: str) -> dict:
        """Apply a fix to this checkout (checked like the PR workflow does:
        paths, size, and every changed .py file still compiles), and remember
        it so it can be undone. The runner's lock is held throughout, so no
        run can start while files are being changed, and two fixes can't
        interleave. Refused while a run is going, or while another fix is
        applied (undo it first)."""
        with self.lock:
            if self._busy():
                raise rules.Rejected("A run is going on this laptop. Wait for it, or stop it, first.")
            if self.applied:
                raise rules.Rejected("Another fix is already applied to your checkout. Undo it first.")
            try:
                paths = apply_fix.check_patch(patch)
            except apply_fix.Rejected as e:
                raise rules.Rejected(str(e)) from None
            tmp = self.repo / "reports" / "local" / f"_fix_{secrets.token_hex(4)}.patch"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(patch, encoding="utf-8")
            try:
                check = subprocess.run(["git", "apply", "--check", "--whitespace=nowarn", str(tmp)], cwd=self.repo,
                                       capture_output=True, text=True)
                if check.returncode != 0:
                    raise rules.Rejected("The fix doesn't apply to your checkout (it changed since the failure?): "
                                         + (check.stderr.strip().splitlines() or ["?"])[0][:200])
                subprocess.run(["git", "apply", "--whitespace=nowarn", str(tmp)], cwd=self.repo, check=True, capture_output=True)
                if error := apply_fix.compile_errors(self.repo, paths):
                    # Put the files back exactly as they were.
                    subprocess.run(["git", "apply", "-R", "--whitespace=nowarn", str(tmp)], cwd=self.repo, capture_output=True)
                    raise rules.Rejected(error)
            finally:
                tmp.unlink(missing_ok=True)
            self.applied = patch
        print(f"🛠  Applied a fix from the portal to {', '.join(paths)} (Undo in the portal, or `git apply -R`).", flush=True)
        return {"applied": paths}

    def undo(self) -> dict:
        with self.lock:
            if self._busy():
                raise rules.Rejected("A run is going on this laptop. Wait for it, or stop it, first.")
            if not self.applied:
                return {"undone": []}
            tmp = self.repo / "reports" / "local" / f"_fix_{secrets.token_hex(4)}.patch"
            tmp.write_text(self.applied, encoding="utf-8")
            try:
                r = subprocess.run(["git", "apply", "-R", "--whitespace=nowarn", str(tmp)], cwd=self.repo, capture_output=True, text=True)
            finally:
                tmp.unlink(missing_ok=True)
            if r.returncode != 0:
                raise rules.Rejected("The fix couldn't be undone automatically (the files changed since). Use git in your checkout.")
            paths = apply_fix.paths_in(self.applied)
            self.applied = ""
        print(f"↩  Undid the portal's fix in {', '.join(paths)}.", flush=True)
        return {"undone": paths}

    def submit(self, body: dict) -> Run:
        spec = {
            "project": str(body.get("project", "")), "environment": str(body.get("environment", "")),
            "tests": str(body.get("tests", ""))[:20000], "markers": str(body.get("markers", ""))[:400],
            "workers": str(body.get("workers", "0")), "headed": body.get("headed") is True,
            "inspector": body.get("inspector") is True, "stop_first": body.get("stop_first") is True,
            "show_output": body.get("show_output") is True,
            "slow_mo": body.get("slow_mo") if isinstance(body.get("slow_mo"), int) and 0 <= body["slow_mo"] <= 3000 else 0,
            "requested_by": re.sub(r"[^A-Za-z0-9@._+-]", "", str(body.get("requested_by", "")))[:100],
        }
        aws = aws_status(force=True)
        if not aws["ok"]:
            raise rules.Rejected(aws["error"] or "Not signed in to AWS.")
        if spec["environment"] in self.refuse_envs:
            raise rules.Rejected("This runner has no terminal to confirm in, so it doesn't run UAT or PROD.")
        if spec["workers"] not in ("0", "4", "8"):
            raise rules.Rejected("Parallel workers must be 0, 4 or 8.")
        if spec["inspector"] and spec["workers"] != "0":
            raise rules.Rejected("The Playwright Inspector needs the tests one at a time (Parallel: Off).")
        ids, expr = rules.check(self.repo, spec["project"], spec["environment"],
                                spec["environment"] in rules.SECRETS.get(spec["project"], {}), spec["tests"], spec["markers"])
        with self.lock:
            if self.current and self.current.state in ("waiting_approval", "running", "stopping"):
                raise rules.Rejected("A run is already going on this laptop. Stop it first.")
            run = Run(secrets.token_hex(6), spec, ids, expr, self.repo)
            self.runs[run.id] = run
            self.current = run
        if spec["environment"] in self.confirm_envs:
            self.approvals.put(run)
        else:
            threading.Thread(target=run.start, daemon=True).start()
        return run

    def approval_loop(self):
        """Ask in this terminal before a run on a shared environment starts."""
        while True:
            run = self.approvals.get()
            if run.state != "waiting_approval":
                continue
            s = run.spec
            print(f"\n?  {s['requested_by'] or 'The portal'} asks to run on {s['environment'].upper()}:\n"
                  f"   {s['project']} · {' '.join(run.ids)[:300]}" + (f" · -m \"{run.expr}\"" if run.expr else ""), flush=True)
            try:
                answer = input("   Start it? [y/N] ").strip().lower()
            except EOFError:
                answer = ""
            if run.state != "waiting_approval":
                continue
            if answer in ("y", "yes"):
                threading.Thread(target=run.start, daemon=True).start()
            else:
                with run.lock:
                    run.state, run.finished_at, run.message = "rejected", time.time(), "Declined in the runner's terminal."
                print("   Not started.", flush=True)


def handler_for(runner: Runner, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "tdi-local-runner"
        sys_version = ""

        def log_message(self, *args):
            pass  # requests aren't logged: runs are, and an Authorization header never is

        def _origin(self) -> str:
            origin = self.headers.get("Origin", "")
            return origin if origin in runner.origins else ""

        def _send(self, code: int, body: dict | None = None):
            data = json.dumps(body or {}).encode()
            self.send_response(code)
            origin = self._origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _guard(self, auth: bool = True) -> bool:
            if self.headers.get("Host", "") not in hosts:
                self._send(403, {"error": "wrong host"})
                return False
            if not self._origin():
                self._send(403, {"error": "This page isn't allowed to use the runner (see --allow-origin)."})
                return False
            if auth:
                given = self.headers.get("Authorization", "").removeprefix("Bearer ").replace("-", "").strip()
                if not secrets.compare_digest(given.encode(), runner.token.encode()):
                    self._send(401, {"error": "not paired"})
                    return False
            return True

        def do_OPTIONS(self):  # CORS preflight, incl. Chrome's local-network check
            if self.headers.get("Host", "") not in hosts or not self._origin():
                self.send_response(403)
                self.end_headers()
                return
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", self._origin())
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Vary", "Origin")
            self.end_headers()

        def do_GET(self):
            if self.path == "/v1/hello":
                if self._guard(auth=False):
                    # Only yes/no before pairing: who is signed in is for the paired page.
                    aws = aws_status()
                    self._send(200, {"runner": "tdi-local-runner", "version": VERSION, "aws_ok": aws["ok"],
                                     "aws_error": "" if aws["ok"] else aws["error"]})
                return
            if not self._guard():
                return
            if self.path == "/v1/info":
                return self._send(200, runner.info())
            m = re.fullmatch(r"/v1/runs/([a-f0-9]{12})(/failure)?(?:\?test=([A-Za-z0-9_./:\[\]%-]{0,500}))?", self.path)
            run = runner.runs.get(m.group(1)) if m else None
            if run is None:
                return self._send(404, {"error": "no such run"})
            if m.group(2):
                from urllib.parse import unquote
                return self._send(200, run.failure(unquote(m.group(3) or "")))
            self._send(200, run.view())

        def do_POST(self):
            if not self._guard():
                return
            if self.path in ("/v1/runs", "/v1/files", "/v1/find", "/v1/apply", "/v1/undo"):
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length > MAX_BODY * (8 if self.path == "/v1/apply" else 1):
                        raise ValueError
                    body = json.loads(self.rfile.read(length) or b"{}")
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self._send(400, {"error": "bad request"})
                try:
                    if self.path == "/v1/runs":
                        return self._send(201, runner.submit(body).view())
                    if self.path == "/v1/files":
                        return self._send(200, {"files": runner.read_files(body.get("paths") or [])})
                    if self.path == "/v1/find":
                        return self._send(200, {"files": runner.find_files(str(body.get("project", "")), body.get("names") or [])})
                    if self.path == "/v1/apply":
                        return self._send(200, runner.apply(str(body.get("patch", ""))))
                    return self._send(200, runner.undo())
                except rules.Rejected as e:
                    return self._send(422, {"error": str(e)})
            m = re.fullmatch(r"/v1/runs/([a-f0-9]{12})/stop", self.path)
            run = runner.runs.get(m.group(1)) if m else None
            if run is None:
                return self._send(404, {"error": "no such run"})
            threading.Thread(target=run.stop, daemon=True).start()
            self._send(202, {"ok": True})

    return Handler


def main() -> int:
    p = argparse.ArgumentParser(description="Debug tests on this laptop from the TDI portal.")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--allow-origin", action="append", default=[],
                   help=f"a portal address allowed to use the runner (default: {DEFAULT_ORIGINS[0]}); repeat for more, "
                        "e.g. http://localhost:3000 for a portal running locally")
    p.add_argument("--no-confirm", action="store_true", help="don't ask here before UAT and PROD runs")
    args = p.parse_args()

    repo = HERE.parents[1]
    if not (repo / "bot_tests").is_dir():
        print("Run this from a checkout of tdi-regression-tests-ai-agents.", file=sys.stderr)
        return 2
    missing = missing_packages()
    repo_python = repo / ".venv" / "bin" / "python"
    # sys.prefix, not the interpreter's path: venvs symlink the same Python binary.
    if missing and repo_python.is_file() and Path(sys.prefix).resolve() != (repo / ".venv").resolve() \
            and not os.environ.get("TDI_RUNNER_REEXEC"):
        # Started with another Python (often a parent folder's venv the editor
        # activated): switch to the repo's own venv, which has the framework.
        print(f"This Python lacks {', '.join(missing)}; switching to the repo's venv ({repo_python}).", file=sys.stderr)
        os.environ["TDI_RUNNER_REEXEC"] = "1"
        os.execv(str(repo_python), [str(repo_python), str(Path(__file__).resolve()), *sys.argv[1:]])
    if missing:
        print(f"""This Python can't run the tests: {', '.join(missing)} {'is' if len(missing) == 1 else 'are'} missing.
  Python: {sys.executable}

  Start the runner with the test repo's own venv ({repo / '.venv'}), e.g.
    deactivate; source {repo / '.venv/bin/activate'} && python scripts/portal/local_runner.py
  No venv yet? From the repo root:
    python3.13 -m venv .venv && source .venv/bin/activate
    ocm auth artifactory && eval "$(ocm handler init)"
    pip install -r requirements.txt && playwright install chromium""", file=sys.stderr)
        return 2
    origins = set(args.allow_origin or DEFAULT_ORIGINS)
    for o in origins:
        if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:\d+)?", o):
            print(f"Not an origin: {o} (e.g. https://tdi-devprod-portal.atko.ai)", file=sys.stderr)
            return 2
    confirm = set() if args.no_confirm else {"uat", "prod"}
    # Without a terminal there's nobody to ask, so those runs are refused.
    refuse = confirm if not sys.stdin.isatty() else set()
    if refuse:
        print("No terminal to confirm UAT/PROD runs in, so they'll be refused. Use --no-confirm to allow them.",
              file=sys.stderr)
    token = secrets.token_hex(8)
    runner = Runner(repo, origins, confirm - refuse, refuse, token)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(runner, args.port))
    except OSError:
        print(f"Port {args.port} is already in use: a runner is probably running in another terminal. Use that one "
              f"(its pairing code is printed there), stop it with Ctrl+C, or start this one with --port <another>.",
              file=sys.stderr)
        return 2
    # A kill (not only Ctrl+C) also stops the runner, and with it the run.
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown, daemon=True).start())
    threading.Thread(target=runner.approval_loop, daemon=True).start()
    info = runner.info()
    print(f"""
  TDI local test runner · {repo.name} · {info['branch']} @ {info['commit']}{' (uncommitted changes)' if info['dirty'] else ''}
  Python {info['python']} · {sys.executable}
  AWS: {('signed in as ' + info['aws']['who'] + (' (' + info['aws'].get('role', '') + ')' if info['aws'].get('role') else '')) if info['aws']['ok'] else '⚠  ' + info['aws']['error']}
  Listening on http://127.0.0.1:{args.port} for {', '.join(sorted(origins))}

  Pairing code:  {pairing_code(token)}

  Enter it in the portal: Run tests → How to run → On my laptop → Pair.
  {'UAT and PROD runs are confirmed here before they start.' if runner.confirm_envs else ''}
  Ctrl+C stops the runner (and any run in progress).
""", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        # So no pytest or browser is left behind.
        if runner.current:
            runner.current.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
