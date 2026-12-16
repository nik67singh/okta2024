"""Read-only checks to run before generating tests: test framework, tools, AWS profile, browsers, sandbox.

    python preflight.py [--repo DIR] [--python PATH] [--aws-profile NAME] [--host HOST ...] [--json]

Exit code 0 when the shared framework (tdi-ai-testing) is installed in the chosen
interpreter, 2 when it is not (the skill must stop and show the install steps).
Standard library only. Nothing is installed, imported from the target repo, or sent
over the network. The AWS check lists profile names only; it never reads credentials.
"""
from __future__ import annotations

import argparse
import json
from urllib.parse import unquote, urlparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FRAMEWORK_DIST = "tdi-ai-testing"
MIN_VERSION = (0, 9, 0)
DEFAULT_AWS_PROFILE = "okta-bt-ia-devprod-cicd"
DECLARATION_RE = re.compile(r"tdi[-_.]ai[-_.]testing", re.I)
IMPORT_RE = re.compile(r"^\s*(from|import)\s+tdi_ai_testing\b", re.M)
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "env", "site-packages", "dist", "build",
             "__pycache__", ".pytest_cache", ".mypy_cache", ".next", ".tox"}
DECLARATION_FILE_RE = re.compile(
    r"^(requirements.*\.txt|constraints.*\.txt|pyproject\.toml|uv\.lock|poetry\.lock|Pipfile(\.lock)?"
    r"|setup\.cfg|setup\.py|Dockerfile.*)$"
)
# Packages whose presence shows which framework extras were installed (pip does not record extras).
EXTRA_MARKERS = {
    "regression-tests": ["playwright", "pytest-playwright", "pyotp"],
    "services": ["mcp"],
}

# Framework helpers the generated tests can use, by the file that provides each one.
# Missing ones are generated into the tests folder (references/ui-tests.md, "Missing helpers").
CAPABILITY_FILES = {
    "fixtures": "tdi_ai_testing/pytest_fixtures.py",
    "okta_web_login": "tdi_ai_testing/ui/web_login.py",
    "browserless_cookies": "tdi_ai_testing/auth/okta_oidc_cookie.py",
    "credentials": "tdi_ai_testing/aws/credentials.py",
    "session_cookies": "tdi_ai_testing/ui/session_cookies.py",
    "okta_one_client": "tdi_ai_testing/clients/okta_one.py",
    "studio_client": "tdi_ai_testing/clients/studio.py",
    "self_healing": "tdi_ai_testing/ui/self_healing/smart_locator.py",
    "accessibility": "tdi_ai_testing/ui/accessibility.py",
    "screenshots": "tdi_ai_testing/reporting/playwright_capture.py",
    "probe_classifier": "tdi_ai_testing/security/probe_classifier.py",
}
SANDBOX_ROUTE_ENV_DEFAULT = "AWS_SM_USW2_BASE_URL"

# Runs inside the target interpreter, isolated (-I) and from "/" so the repo itself is never imported.
_METADATA_SNIPPET = r"""
import importlib.metadata as m, json, sys
out = {"python": sys.version.split()[0], "executable": sys.executable}
try:
    d = m.distribution(%(dist)r)
    out["installed"] = True
    out["version"] = d.version
    direct = json.loads(d.read_text("direct_url.json") or "{}")
    out["editable"] = bool(direct.get("dir_info", {}).get("editable"))
    plugins = {e.name for e in m.entry_points(group="pytest11")}
    out["pytest_plugin"] = "tdi_services" in plugins
    out["fixtures_plugin"] = "tdi_fixtures" in plugins
    # File names only, to tell which helper modules exist (an editable install lists only its finder).
    out["files"] = [str(f) for f in (d.files or []) if str(f).startswith("tdi_ai_testing/")]
    out["source_url"] = direct.get("url") if out["editable"] else None
except m.PackageNotFoundError:
    out["installed"] = False
pkgs = {}
for name in %(pkgs)r:
    try:
        pkgs[name] = m.version(name)
    except m.PackageNotFoundError:
        pkgs[name] = None
out["packages"] = pkgs
print(json.dumps(out))
"""


def _version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r"\d+", text)[:3])


def version_ok(version: str | None, editable: bool) -> bool:
    """True for >= MIN_VERSION. Editable installs (a local framework checkout) report 0.0.0 and are accepted."""
    if editable:
        return True
    return bool(version) and _version_tuple(version) >= MIN_VERSION


def check_framework(python: str, runner=subprocess.run) -> dict:
    """Is tdi-ai-testing installed in `python`? Uses package metadata only; the package is not imported."""
    pkgs = sorted({p for names in EXTRA_MARKERS.values() for p in names} | {"pytest"})
    snippet = _METADATA_SNIPPET % {"dist": FRAMEWORK_DIST, "pkgs": pkgs}
    try:
        proc = runner([python, "-I", "-c", snippet], capture_output=True, text=True, timeout=60, cwd="/")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"installed": False, "error": f"cannot run {python}: {exc}"}
    if proc.returncode != 0:
        return {"installed": False, "error": (proc.stderr or proc.stdout).strip()[-300:]}
    info = json.loads(proc.stdout)
    info["version_ok"] = info.get("installed", False) and version_ok(info.get("version"), info.get("editable", False))
    present = info.get("packages", {})
    info["extras_inferred"] = sorted(
        extra for extra, names in EXTRA_MARKERS.items() if all(present.get(n) for n in names)
    )
    if info.get("installed"):
        info["capabilities"] = capabilities(info.pop("files", []), info.get("source_url"))
    return info


def capabilities(files: list[str], source_url: str | None = None) -> dict:
    """Which helper modules the installed framework has: {name: True/False}. Nothing is imported.

    A regular install lists its files in the package metadata. An editable install (a local
    checkout) does not, so its source folder is checked instead.
    """
    listed = set(files)
    root = None
    if source_url and source_url.startswith("file://"):
        root = Path(unquote(urlparse(source_url).path))
    return {name: rel in listed or bool(root and (root / rel).is_file())
            for name, rel in CAPABILITY_FILES.items()}


def check_sandbox(hosts=(), runner=subprocess.run, environ=None) -> dict:
    """Are we inside Okta's sbx0 sandbox, and can the run reach what it needs?

    Uses `nono why --self` (read-only, no network). Reports the secrets route by
    variable name only; its value is never read out.
    """
    env = os.environ if environ is None else environ
    if env.get("SBX0") != "1":
        return {"sandboxed": False}
    route_env = env.get("TDI_SECRETS_ENDPOINT_ENV") or SANDBOX_ROUTE_ENV_DEFAULT
    result = {"sandboxed": True, "profile": env.get("SBX0_PROFILE") or None,
              "secrets_route_env": route_env, "secrets_route": bool(env.get(route_env)), "hosts": {}}
    for host in hosts:
        try:
            proc = runner(["nono", "why", "--self", "--json", "--host", host, "--port", "443"],
                          capture_output=True, text=True, timeout=30)
            status = json.loads(proc.stdout).get("status", "unknown")
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            status = f"unknown ({type(exc).__name__})"
        result["hosts"][host] = status
    return result


def _walk(repo: Path):
    for root, dirs, files in os.walk(repo):
        # Skip known tool folders and any virtualenv (whatever its name: it has a pyvenv.cfg).
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not (Path(root) / d / "pyvenv.cfg").exists()]
        for name in files:
            yield Path(root) / name


def find_declarations(repo: Path, max_import_hits: int = 20) -> dict:
    """Where the repo declares or imports tdi-ai-testing (dependency files and Python imports)."""
    declared, imports = [], []
    for path in _walk(repo):
        rel = str(path.relative_to(repo))
        if DECLARATION_FILE_RE.match(path.name):
            try:
                for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if DECLARATION_RE.search(line) and not line.lstrip().startswith("#"):  # a comment is not a declaration
                        declared.append({"file": rel, "line": n, "text": line.strip()[:160]})
            except OSError:
                continue
        elif path.suffix == ".py" and len(imports) < max_import_hits:
            try:
                if IMPORT_RE.search(path.read_text(encoding="utf-8", errors="replace")):
                    imports.append(rel)
            except OSError:
                continue
    return {"declared_in": declared, "imported_in": imports}


def check_tools(names=("aws", "ocm", "jf", "uv", "git")) -> dict:
    return {name: shutil.which(name) for name in names}


def check_aws_profile(name: str, runner=subprocess.run) -> dict:
    """Is the AWS CLI present and is `name` a configured profile? Lists profile names only (no network)."""
    if not shutil.which("aws"):
        return {"aws_cli": False, "profile": name, "configured": None}
    try:
        proc = runner(["aws", "configure", "list-profiles"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"aws_cli": True, "profile": name, "configured": None, "error": str(exc)}
    profiles = {p.strip() for p in proc.stdout.splitlines() if p.strip()}
    return {"aws_cli": True, "profile": name, "configured": name in profiles}


def check_playwright() -> dict:
    """Are Playwright browsers downloaded? (Only matters for UI tests.)"""
    candidates = [os.environ.get("PLAYWRIGHT_BROWSERS_PATH", ""),
                  str(Path.home() / "Library" / "Caches" / "ms-playwright"),
                  str(Path.home() / ".cache" / "ms-playwright")]
    for c in candidates:
        if c and Path(c).is_dir():
            browsers = sorted(p.name for p in Path(c).iterdir() if p.name.startswith(("chromium", "firefox", "webkit")))
            return {"cache": c, "browsers": browsers, "chromium": any(b.startswith("chromium") for b in browsers)}
    return {"cache": None, "browsers": [], "chromium": False}


def pick_python(repo: Path, explicit: str | None) -> str:
    if explicit:
        return explicit
    for venv in (".venv", "venv"):
        candidate = repo / venv / "bin" / "python"
        if candidate.exists():
            return str(candidate)
    return shutil.which("python3.12") or shutil.which("python3") or sys.executable


def run(repo: Path, python: str | None = None, aws_profile: str = DEFAULT_AWS_PROFILE, hosts=()) -> dict:
    py = pick_python(repo, python)
    result = {
        "repo": str(repo),
        "framework": check_framework(py),
        "declarations": find_declarations(repo),
        "tools": check_tools(),
        "aws": check_aws_profile(aws_profile),
        "playwright": check_playwright(),
        "sandbox": check_sandbox(hosts),
    }
    result["status"] = summarize(result)
    return result


def summarize(result: dict) -> dict:
    """Overall verdicts plus the next steps to show the user."""
    fw, decl, aws, tools = result["framework"], result["declarations"], result["aws"], result["tools"]
    framework_ok = bool(fw.get("installed")) and bool(fw.get("version_ok"))
    steps = []
    if not fw.get("installed"):
        steps.append(f"Install {FRAMEWORK_DIST} in this interpreter (see references/setup.md)")
    elif not fw.get("version_ok"):
        steps.append(f"Upgrade {FRAMEWORK_DIST} to >= {'.'.join(map(str, MIN_VERSION))} (found {fw.get('version')})")
    if not decl["declared_in"]:
        steps.append(f"Declare it for the team: add `{FRAMEWORK_DIST}[regression-tests]>=0.9.0` to the repo's test requirements")
    if not tools.get("ocm") and not fw.get("installed"):
        steps.append("ocm CLI not found: needed for `ocm auth artifactory` (JFrog access)")
    sbx = result.get("sandbox") or {"sandboxed": False}
    # Inside sbx0 with the e2e route, secrets are read through nono (signed on the host),
    # so the AWS CLI and ~/.aws profiles inside the sandbox don't matter.
    via_route = bool(sbx.get("sandboxed") and sbx.get("secrets_route"))
    if via_route:
        pass
    elif aws.get("aws_cli") is False:
        steps.append("AWS CLI not found: tests that read secrets (logged-in UI, secret-based API) will not run")
    elif aws.get("configured") is False:
        steps.append(f"AWS profile {aws['profile']} not configured: request account access (references/setup.md); "
                     "secret-based tests will not run until then")
    if fw.get("installed") and "regression-tests" not in fw.get("extras_inferred", []):
        steps.append("UI tests need the regression-tests extra (playwright, pytest-playwright, pyotp)")
    if not result["playwright"]["chromium"]:
        steps.append("UI tests need a browser: run `playwright install chromium`")
    caps = fw.get("capabilities") or {}
    missing_caps = sorted(name for name, ok in caps.items() if not ok)
    if fw.get("installed") and missing_caps:
        steps.append("Framework helpers not in this version: " + ", ".join(missing_caps)
                     + " (generate them into the tests folder with an UPSTREAM.md, references/ui-tests.md)")
    blocked = sorted(h for h, st in sbx.get("hosts", {}).items() if st != "allowed")
    if sbx.get("sandboxed"):
        if blocked:
            steps.append("Sandbox blocks: " + ", ".join(blocked) + ". Restart with the e2e profile "
                         "(references/setup.md, \"Sandbox\")")
        if not sbx.get("secrets_route"):
            steps.append(f"Sandbox has no Secrets Manager route ({sbx.get('secrets_route_env')} not set): "
                         "secret-based tests will be not_run; restart with `sbx0 --extends e2e claude` "
                         "after `aws sso login` on the host")
    if not sbx.get("sandboxed"):
        sandbox_status = "NOT_SANDBOXED"
    elif blocked or not sbx.get("secrets_route"):
        sandbox_status = "BLOCKED"
    else:
        sandbox_status = "OK"
    return {
        "framework": "PASS" if framework_ok else "BLOCKED",
        "declared_in_repo": bool(decl["declared_in"]),
        "aws_profile": "SANDBOX_ROUTE" if via_route
                       else {True: "CONFIGURED", False: "MISSING", None: "UNKNOWN"}[aws.get("configured")],
        "sandbox": sandbox_status,
        "missing_helpers": missing_caps,
        "next_steps": steps,
        "note": "AWS session validity is not checked here (that needs a network call).",
    }


def to_text(result: dict) -> str:
    fw, st = result["framework"], result["status"]
    lines = [f"Framework ({FRAMEWORK_DIST}): {st['framework']}"]
    if fw.get("installed"):
        lines.append(f"  version {fw.get('version')}{' (editable)' if fw.get('editable') else ''}, "
                     f"python {fw.get('python')}, extras: {', '.join(fw.get('extras_inferred') or []) or 'none'}")
    elif fw.get("error"):
        lines.append(f"  error: {fw['error']}")
    lines.append(f"Declared in repo: {'yes' if st['declared_in_repo'] else 'no'}"
                 + "".join(f"\n  {d['file']}:{d['line']}  {d['text']}" for d in result["declarations"]["declared_in"][:5]))
    lines.append(f"AWS profile {result['aws']['profile']}: {st['aws_profile']}")
    lines.append("Tools: " + ", ".join(f"{k}={'yes' if v else 'no'}" for k, v in result["tools"].items()))
    lines.append(f"Playwright chromium: {'yes' if result['playwright']['chromium'] else 'no'}")
    caps = fw.get("capabilities")
    if caps is not None:
        lines.append("Framework helpers: " + ", ".join(f"{k}={'yes' if v else 'no'}" for k, v in caps.items()))
    sbx = result.get("sandbox") or {}
    line = f"Sandbox: {st.get('sandbox', 'NOT_SANDBOXED')}"
    if sbx.get("sandboxed"):
        line += (f" (profile {sbx.get('profile') or 'unknown'}, secrets route "
                 f"{'yes' if sbx.get('secrets_route') else 'no'})"
                 + "".join(f"\n  {h}: {s}" for h, s in sbx.get("hosts", {}).items()))
    lines.append(line)
    if st["next_steps"]:
        lines.append("Next steps:" + "".join(f"\n  - {s}" for s in st["next_steps"]))
    lines.append(f"Note: {st['note']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--python", default=None, help="interpreter the tests will run with (default: repo .venv, then python3)")
    parser.add_argument("--aws-profile", default=DEFAULT_AWS_PROFILE)
    parser.add_argument("--host", action="append", default=[],
                        help="host the run must reach (repeatable); checked with `nono why --self` inside sbx0")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = run(args.repo.resolve(), args.python, args.aws_profile, args.host)
    print(json.dumps(result, indent=2) if args.json else to_text(result))
    return 0 if result["status"]["framework"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
