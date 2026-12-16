#!/usr/bin/env python3
"""Validates both Alembic chains (agent: versions/, middleware: middleware/).

Catches, with no DB connection and no alembic import required:
  - a revision ID claimed by more than one file (silently ignored by Alembic
    until "Revision ... is present more than once" shows up in prod logs,
    since only one of the colliding files is picked at runtime)
  - a chain with more than one head (Alembic's `upgrade head` refuses to run:
    "Multiple head revisions are present")
  - a down_revision pointing at a revision no file in that chain defines

Run directly: python3 db/migrations/check_heads.py
Runs in CI (.github/workflows/migrations.yml) on any change under db/migrations/.
"""
import ast
import sys
from pathlib import Path

CHAINS = {
    "agent": Path(__file__).parent / "versions",
    "middleware": Path(__file__).parent / "middleware",
}


def _revision_fields(path: Path):
    """Reads `revision`/`down_revision` via ast, not regex/import — so prose
    in docstrings that happens to look like code (e.g. an old revision ID
    quoted while explaining a re-parent) can't be mistaken for the real
    assignment, and no alembic/sqlalchemy import is needed to run this.
    """
    tree = ast.parse(path.read_text(), filename=str(path))
    fields = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and target.id in ("revision", "down_revision"):
                try:
                    fields[target.id] = ast.literal_eval(value)
                except ValueError:
                    fields[target.id] = None
    return fields.get("revision"), fields.get("down_revision")


def _check_chain(name: str, versions_dir: Path) -> list[str]:
    if not versions_dir.is_dir():
        return []

    revision_owners: dict[str, list[Path]] = {}
    parents: dict[str, list[str]] = {}

    for path in sorted(versions_dir.glob("*.py")):
        revision, down_revision = _revision_fields(path)
        if revision is None:
            continue
        revision_owners.setdefault(revision, []).append(path)
        if down_revision is None:
            parents[revision] = []
        elif isinstance(down_revision, (tuple, list)):
            parents[revision] = list(down_revision)
        else:
            parents[revision] = [down_revision]

    errors = []

    for revision, files in revision_owners.items():
        if len(files) > 1:
            names = ", ".join(f.name for f in files)
            errors.append(
                f"[{name}] revision {revision!r} is claimed by {len(files)} files: {names}\n"
                f"      Give each a distinct --rev-id (see `make new-ddl`/`new-dml` in db/Makefile)."
            )

    all_revisions = set(revision_owners)
    referenced = {p for plist in parents.values() for p in plist}
    heads = sorted(all_revisions - referenced)
    if not heads:
        errors.append(
            f"[{name}] chain has no head — down_revision pointers form a cycle among "
            f"{', '.join(sorted(all_revisions))}."
        )
    elif len(heads) > 1:
        errors.append(
            f"[{name}] chain has {len(heads)} heads instead of 1: {', '.join(heads)}\n"
            f"      Re-parent one onto the other's tip, or add a merge revision with "
            f"down_revision=({', '.join(repr(h) for h in heads)})."
        )

    for revision, parent_list in parents.items():
        for parent in parent_list:
            if parent not in all_revisions:
                owner = revision_owners[revision][0].name
                errors.append(
                    f"[{name}] {owner} has down_revision {parent!r}, which no file in "
                    f"this chain defines as `revision`."
                )

    return errors


def main() -> int:
    errors = []
    for name, versions_dir in CHAINS.items():
        errors.extend(_check_chain(name, versions_dir))

    if errors:
        print("Alembic migration chain check failed:\n")
        for e in errors:
            print(f"  - {e}\n")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
