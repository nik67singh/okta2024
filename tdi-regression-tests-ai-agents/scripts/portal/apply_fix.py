#!/usr/bin/env python3
"""Check and apply a test fix from the TDI portal (portal-fix-pr.yml).

Reads PATCH_B64 (a unified diff, base64) and BRANCH from the environment and,
in the repo checked out at the base commit:

- refuses a branch not named portal-fix/<a-z0-9._/->, or one that exists;
- refuses a diff touching anything outside bot_tests/, or a path with ..,
  a symlink, a binary or a mode change, more than MAX_FILES files or
  MAX_BYTES bytes;
- applies it with `git apply --check` first, then `git apply`, so a diff that
  doesn't fit the base commit changes nothing;
- compiles every changed .py file, so a fix with a syntax error isn't pushed.

Also imported by local_runner.py, which applies a fix to a laptop checkout
with the same checks (check_patch).

On success writes `files=<the changed paths>` to $GITHUB_OUTPUT. On any
problem prints a workflow error and exits 1. The portal checks the same rules
before it dispatches (tdi_portal/test_fixes.py). Standard library only.
"""

import base64
import binascii
import os
import py_compile
import re
import subprocess
import sys
from pathlib import Path

MAX_FILES = 20
MAX_BYTES = 300_000
BRANCH = re.compile(r"portal-fix/[a-z0-9][a-z0-9._/-]{2,100}")
ALLOWED = re.compile(r"bot_tests/[A-Za-z0-9_./-]+")
HEADER = re.compile(r"^(?:---|\+\+\+) (?:a/|b/)?(\S+)", re.M)


class Rejected(ValueError):
    pass


def paths_in(patch: str) -> list[str]:
    """Every path the patch touches, as Git reads it: `git apply --numstat -z`
    lists each change, including ones with no ---/+++ header (an empty file
    added or deleted, a rename, a mode change), so none can slip past the
    checks below. Text headers are a fallback when git isn't available."""
    try:
        out = subprocess.run(["git", "apply", "--numstat", "-z", "-"], input=patch.encode(), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        out = None
    if out is not None and out.returncode == 0:
        # NUL-separated: "added\tdeleted\tpath\0", or for a rename
        # "added\tdeleted\t\0from\0to\0".
        paths, fields = [], out.stdout.decode("utf-8", "replace").split("\0")
        i = 0
        while i < len(fields):
            head = fields[i]
            if not head:
                i += 1
                continue
            cols = head.split("\t")
            if len(cols) >= 3 and cols[2]:
                paths.append(cols[2])
                i += 1
            elif len(cols) >= 3:
                paths += [p for p in fields[i + 1:i + 3] if p]
                i += 3
            else:
                i += 1
        # Every "diff --git" section must be accounted for: one Git doesn't
        # list (malformed) is refused rather than trusted.
        sections = len(re.findall(r"^diff --git ", patch, re.M))
        if sections and len(set(paths)) < sections:
            raise Rejected("The fix has a change Git can't read.")
        return list(dict.fromkeys(paths))
    if out is not None and out.returncode != 0:
        raise Rejected("The fix isn't a patch Git can read: " + (out.stderr.decode("utf-8", "replace").strip().splitlines() or ["?"])[0][:200])
    paths = [p for p in HEADER.findall(patch) if p != "/dev/null"]
    paths += re.findall(r"^(?:rename|copy) (?:from|to) (\S+)", patch, re.M)
    paths += [p for pair in re.findall(r"^diff --git a/(\S+) b/(\S+)", patch, re.M) for p in pair]
    return list(dict.fromkeys(paths))


def check_patch(patch: str) -> list[str]:
    if len(patch.encode()) > MAX_BYTES:
        raise Rejected(f"The fix is larger than {MAX_BYTES // 1000} KB.")
    if re.search(r"^(?:GIT binary patch|Binary files )", patch, re.M):
        raise Rejected("The fix has a binary change.")
    if re.search(r"^(?:old|new|new file|deleted file) mode ", patch, re.M) and re.search(r"mode 120000", patch):
        raise Rejected("The fix adds or changes a symlink.")
    if re.search(r"^(?:old|new) mode ", patch, re.M):
        raise Rejected("The fix changes a file's permissions.")
    paths = paths_in(patch)
    if not paths:
        raise Rejected("The fix doesn't change any file.")
    if len(paths) > MAX_FILES:
        raise Rejected(f"The fix changes more than {MAX_FILES} files.")
    for p in paths:
        if not ALLOWED.fullmatch(p) or ".." in p.split("/") or "//" in p:
            raise Rejected(f"The fix may only change files under bot_tests/: {p[:120]}")
    return paths


def compile_errors(root: Path, paths: list[str]) -> str:
    """The first changed .py file that doesn't compile after the fix, as a
    message; "" when all do. Shared with local_runner.py."""
    for p in paths:
        f = root / p
        if p.endswith(".py") and f.exists():
            try:
                py_compile.compile(str(f), doraise=True)
            except py_compile.PyCompileError as e:
                return f"{p} doesn't compile after the fix: {str(e).splitlines()[-1][:200]}"
    return ""


def git(*args: str, input_text: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], input=input_text, capture_output=True, text=True)


def main() -> int:
    try:
        branch = os.environ.get("BRANCH", "")
        if not BRANCH.fullmatch(branch) or ".." in branch or branch.endswith((".", "/", ".lock")):
            raise Rejected("The branch must be named portal-fix/<name>.")
        if git("ls-remote", "--exit-code", "--heads", "origin", branch).returncode == 0:
            raise Rejected(f"The branch {branch} already exists; pick another name.")
        try:
            patch = base64.b64decode(os.environ.get("PATCH_B64", ""), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            raise Rejected("The fix isn't valid base64 UTF-8 text.") from None
        paths = check_patch(patch)
        Path("fix.patch").write_text(patch, encoding="utf-8")
        check = git("apply", "--check", "--whitespace=nowarn", "fix.patch")
        if check.returncode != 0:
            raise Rejected("The fix doesn't apply to the base commit: " + (check.stderr.strip().splitlines() or ["?"])[0][:300])
        applied = git("apply", "--whitespace=nowarn", "fix.patch")
        Path("fix.patch").unlink()
        if applied.returncode != 0:
            raise Rejected("The fix couldn't be applied.")
        if error := compile_errors(Path.cwd(), paths):
            raise Rejected(error)
    except Rejected as e:
        print(f"::error title=Fix rejected::{e}")
        return 1
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"files={', '.join(paths)}\n")
    print(f"✅ Applied the fix to {len(paths)} file(s): {', '.join(paths)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
