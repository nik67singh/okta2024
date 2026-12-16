"""Package generated tests so a team can add them to their repo: a .zip and a git patch.

    python export_bundle.py --repo-root DIR --folder <generated test folder> [--folder ...]
                            --out-dir <report_dir>/export --name <bundle name>
                            [--intake <intake.json>] [--blueprint <blueprint.json>]

Both outputs use paths relative to the repo root:
- unzip the .zip at the repo root, or
- run `git apply <name>.patch` at the repo root (new files only).
Each folder also gets a RUN_TESTS.md (prerequisites + exact commands) and a
requirements-tests.txt, added to the bundle (not written into the repo).
Standard library only. Nothing in the repo or its git index is changed.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

SKIP_PARTS = {"__pycache__", ".pytest_cache"}
SKIP_SUFFIXES = {".pyc", ".pyo"}
TEXT_SUFFIXES = {".py", ".json", ".md", ".txt", ".ini", ".toml", ".cfg", ".yaml", ".yml", ".csv"}
FRAMEWORK_REQUIREMENT = "tdi-ai-testing[regression-tests]>=0.9.0"

SETUP_STEPS = """\
1. One-time access:
   - AWS account `okta-bt-ia-devprod-cicd` (ReadOnly is enough): request it in #BT-SRE
     (https://oktainc.atlassian.net/wiki/spaces/BTSRE/pages/807835072/BT+AWS+-+Account+Access+or+New+Account+Requests).
   - JFrog Artifactory access for the TDI framework
     (https://oktainc.atlassian.net/wiki/spaces/~712020568f4bb943304ee19c5a123ae40922f8/pages/1037075137/Pulling+tdi-ai-testing+from+TDI+Artifactory+JFrog+Local+Setup).
2. Install the framework into the interpreter you run tests with:
   ```bash
   ocm auth artifactory
   eval "$(ocm handler init)"
   pip install -r {requirements}
   playwright install chromium        # UI tests only
   ```
3. Before tests that read secrets (logged-in UI, secret-based API): `aws sso login --profile okta-bt-ia-devprod-cicd`
"""


def collect_files(folder: Path) -> list[Path]:
    files = []
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not (SKIP_PARTS & set(path.parts)) and path.suffix not in SKIP_SUFFIXES:
            files.append(path)
    return files


def run_tests_md(folder_rel: str, intake: dict | None, blueprint: dict | None) -> str:
    """Prerequisites and exact commands for the tests in one generated folder."""
    title = (blueprint or {}).get("title") or (intake or {}).get("intake_id") or folder_rel
    lines = [f"# Running these tests: {title}", ""]
    if intake:
        lines += [
            f"- **What they test:** {intake.get('feature_description', '')}",
            f"- **Environment:** {intake.get('environment', '')}",
            f"- **Test types:** {', '.join(intake.get('test_types', []))}",
            f"- **Requirements:** {len(intake.get('requirements', []))} (see `intake.json` in this folder)",
            f"- **Label:** {intake.get('label', '')}",
            "",
        ]
    lines += ["## Prerequisites", "",
              SETUP_STEPS.format(requirements=f"{folder_rel}/requirements-tests.txt"), "## Commands", ""]
    runs = (blueprint or {}).get("runs", [])
    if runs:
        for run in runs:
            lines += [f"### {run.get('label', '')}" + (" (live: confirm with the environment owner first)" if run.get("kind") == "live" else ""),
                      "", "```bash", run.get("command", ""), "```", ""]
    else:
        lines += ["See the blueprint for the exact commands.", ""]
    lines += ["`${CLAUDE_SKILL_DIR}` in the commands is the folder of the `generate-tests` skill "
              "(e.g. `.claude/skills/generate-tests`). `<WORKSPACE>` is the folder that holds your repos.", ""]
    return "\n".join(lines)


def build_entries(repo_root: Path, folders: list[Path], intake: dict | None, blueprint: dict | None) -> list[tuple[str, bytes]]:
    """(path relative to repo root, content) for every file in the bundle, in a stable order."""
    entries: list[tuple[str, bytes]] = []
    for folder in folders:
        folder = folder.resolve()
        rel_folder = folder.relative_to(repo_root).as_posix()
        for path in collect_files(folder):
            entries.append((path.relative_to(repo_root).as_posix(), path.read_bytes()))
        entries.append((f"{rel_folder}/RUN_TESTS.md", run_tests_md(rel_folder, intake, blueprint).encode("utf-8")))
        entries.append((f"{rel_folder}/requirements-tests.txt", f"{FRAMEWORK_REQUIREMENT}\n".encode("utf-8")))
    seen, unique = set(), []
    for rel, data in entries:
        if rel not in seen:
            seen.add(rel)
            unique.append((rel, data))
    return unique


def new_file_patch(rel: str, data: bytes) -> str:
    """A git-apply-compatible diff that creates `rel` with `data` (text files only)."""
    text = data.decode("utf-8")
    header = f"diff --git a/{rel} b/{rel}\nnew file mode 100644\n"
    if not text:
        return header
    lines = text.split("\n")
    ends_with_newline = text.endswith("\n")
    if ends_with_newline:
        lines = lines[:-1]
    body = "".join(f"+{line}\n" for line in lines)
    if not ends_with_newline:
        body += "\\ No newline at end of file\n"
    return header + f"--- /dev/null\n+++ b/{rel}\n@@ -0,0 +1,{len(lines)} @@\n" + body


def write_bundle(repo_root: Path, folders: list[Path], out_dir: Path, name: str,
                 intake: dict | None = None, blueprint: dict | None = None) -> dict:
    entries = build_entries(repo_root.resolve(), folders, intake, blueprint)
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path, patch_path = out_dir / f"{name}.zip", out_dir / f"{name}.patch"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel, data in entries:
            info = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))  # fixed time: same input -> same zip
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, data)
    patched, skipped = [], []
    chunks = []
    for rel, data in entries:
        if Path(rel).suffix.lower() in TEXT_SUFFIXES:
            try:
                chunks.append(new_file_patch(rel, data))
                patched.append(rel)
                continue
            except UnicodeDecodeError:
                pass
        skipped.append(rel)
    patch_path.write_text("".join(chunks), encoding="utf-8")
    return {"zip": str(zip_path), "patch": str(patch_path), "files": [rel for rel, _ in entries],
            "patched": patched, "zip_only": skipped}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--folder", type=Path, action="append", required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--intake", type=Path)
    parser.add_argument("--blueprint", type=Path)
    args = parser.parse_args(argv)
    load = lambda p: json.loads(p.read_text(encoding="utf-8")) if p else None
    result = write_bundle(args.repo_root, args.folder, args.out_dir, args.name, load(args.intake), load(args.blueprint))
    print(f"zip:   {result['zip']} ({len(result['files'])} files)")
    print(f"patch: {result['patch']} ({len(result['patched'])} text files; zip only: {', '.join(result['zip_only']) or 'none'})")
    print("Apply at the repo root:  unzip -n <zip>   or   git apply <patch>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
