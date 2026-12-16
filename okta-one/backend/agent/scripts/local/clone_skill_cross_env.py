#!/usr/bin/env python3
"""
Clone a skill from one Studio environment to another, keeping the same skill_id.

Two independent logins: one for the SOURCE Studio (read) and one for the TARGET Studio
(write, must be a Studio super admin there).

Reads the skill from the source Studio API and its prompt text from the source's LangSmith
(GET /api/skills/{id}/prompt), then upserts it on the target through the super-admin
endpoint PUT /api/skills/admin/{skill_id}. The prompt text travels in system_prompt_content,
so the target's own API pushes it to the TARGET's LangSmith instance under the same prompt
name (the two instances are separate). If the skill_id already exists on the target the
endpoint takes the normal update path.

Auth: Studio validates Okta ID tokens (audience = client_id), not access tokens. For each
environment the script opens the Studio site in your browser so you can log in, then opens
<studio-url>/api/auth/session (the NextAuth session JSON, which includes "idToken") and
asks you to paste that value (hidden). To skip the prompt, pass --source-token /
--target-token or set SOURCE_STUDIO_TOKEN / TARGET_STUDIO_TOKEN. Tokens are not cached.

Usage:
    python scripts/local/clone_skill_cross_env.py [skill_id]
    python scripts/local/clone_skill_cross_env.py <skill_id> --dry-run   # source only

Each environment has a dashboard (web) URL, used for the browser login, and an API URL,
used for the requests. Defaults: source = UAT (https://studio.one.uat.atko.ai), target =
prod (https://studio.one.atko.ai). The API defaults follow the dev naming pattern
(studio-api.one.<env>.atko.ai) and are not confirmed. Override with --source-web-url,
--source-api-url, --target-web-url, --target-api-url or SOURCE_STUDIO_WEB_URL,
SOURCE_STUDIO_API_URL, TARGET_STUDIO_WEB_URL, TARGET_STUDIO_API_URL.

Not carried over (not part of the create payload): tool injected_params, topics (target
regenerates them), utterance timestamps. tool_id, category_id and collection_id are sent
as-is, so they must exist on the target.
"""

import argparse
import os
import subprocess
import sys
import uuid
import webbrowser
from pathlib import Path

import httpx
from dotenv import load_dotenv

AGENT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(AGENT_DIR / ".env")

DEFAULT_SOURCE_WEB_URL = "https://studio.one.uat.atko.ai"
DEFAULT_SOURCE_API_URL = "https://studio-api.one.uat.atko.ai"
DEFAULT_TARGET_WEB_URL = "https://studio.one.atko.ai"
DEFAULT_TARGET_API_URL = "https://studio-api.one.atko.ai"


def get_token(explicit: str | None, env_var: str, label: str, base_url: str) -> str:
    token = explicit or os.getenv(env_var)
    if not token:
        session_url = f"{base_url.rstrip('/')}/api/auth/session"
        print(f"[auth] {label}: log in to {base_url} in the browser, then copy the "
              f'"idToken" value from the JSON shown at:\n  {session_url}')
        webbrowser.open(base_url)
        input(f"[auth] {label}: press Enter once you are logged in to open the session page... ")
        webbrowser.open(session_url)
        input(f"[auth] {label}: copy the idToken value to your clipboard, then press Enter to read it... ")
        token = subprocess.run(["pbpaste"], capture_output=True, text=True).stdout
        token = token.strip().strip('"')
    if not token:
        sys.exit(f"No {label} token provided.")
    print(f"[auth] {label}: token received ({len(token)} chars)")
    return token


def call(client: httpx.Client, method: str, base: str, path: str, token: str, **kw) -> httpx.Response:
    print(f"[http] {method} {base.rstrip('/')}{path} ...", flush=True)
    resp = client.request(
        method, f"{base.rstrip('/')}{path}", headers={"Authorization": f"Bearer {token}"}, **kw
    )
    print(f"[http] -> {resp.status_code}")
    if resp.status_code >= 400:
        sys.exit(f"{method} {base}{path} -> {resp.status_code}: {resp.text[:500]}")
    return resp


def build_payload(skill: dict, prompt: str | None) -> dict:
    owners = [o["email"] for o in skill.get("owners") or [] if o.get("email")]
    created_by = skill.get("created_by")
    if not owners:
        sys.exit("Source skill has no active owners; refusing to pick a primary owner.")
    if not created_by:
        sys.exit("Source skill has no created_by; cannot set attribution.")
    # created_by is attribution only; never re-grant access to a creator who is no longer an owner.
    primary_owner = next((o for o in owners if o.lower() == created_by.lower()), owners[0])

    payload = {
        "skill_name": skill["skill_name"],
        "skill_description": skill["skill_description"],
        "category_id": skill["category_id"],
        "collection_id": skill.get("collection_id"),
        "collection_source": skill.get("collection_source"),
        "system_prompt_name": skill.get("system_prompt_name"),
        "system_prompt_content": prompt,
        "utterances": [u["utterance_text"] for u in skill.get("utterances") or []],
        "tool_ids": [t["tool_id"] for t in skill.get("tools") or []],
        "guardrail_config": skill.get("guardrail_config"),
        "escalation_rule": skill.get("escalation_rule"),
        "owners": owners,
        "created_by": created_by,
        "last_updated_by": skill.get("last_updated_by"),
        "primary_owner": primary_owner,
    }
    return {k: v for k, v in payload.items() if v is not None}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skill_id", nargs="?", help="Skill id on the source (prompted if omitted)")
    ap.add_argument("--source-web-url", default=os.getenv("SOURCE_STUDIO_WEB_URL", DEFAULT_SOURCE_WEB_URL),
                    help="Source Studio dashboard (browser login)")
    ap.add_argument("--source-api-url", default=os.getenv("SOURCE_STUDIO_API_URL", DEFAULT_SOURCE_API_URL),
                    help="Source Studio API (requests)")
    ap.add_argument("--target-web-url", default=os.getenv("TARGET_STUDIO_WEB_URL", DEFAULT_TARGET_WEB_URL))
    ap.add_argument("--target-api-url", default=os.getenv("TARGET_STUDIO_API_URL", DEFAULT_TARGET_API_URL))
    ap.add_argument("--source-token")
    ap.add_argument("--target-token")
    ap.add_argument("--dry-run", action="store_true", help="Read from source and print a summary; write nothing")
    ap.add_argument("--yes", action="store_true", help="Skip the confirmation prompt before writing to the target")
    args = ap.parse_args()

    if args.target_api_url.rstrip("/") == args.source_api_url.rstrip("/"):
        sys.exit("Source and target URLs are the same.")

    skill_id = (args.skill_id or input("Skill id to copy from source: ")).strip()
    try:
        uuid.UUID(skill_id)
    except ValueError:
        sys.exit(f"Not a valid UUID: {skill_id}")

    source_token = get_token(args.source_token, "SOURCE_STUDIO_TOKEN", "SOURCE", args.source_web_url)

    with httpx.Client(timeout=60.0) as client:
        skill = call(client, "GET", args.source_api_url, f"/api/skills/{skill_id}", source_token).json()
        prompt = None
        if skill.get("system_prompt_name"):
            prompt = call(
                client, "GET", args.source_api_url, f"/api/skills/{skill_id}/prompt", source_token
            ).json().get("prompt")
            if not prompt:
                sys.exit(
                    f"Skill references prompt '{skill['system_prompt_name']}' but the source LangSmith "
                    "returned no content; the target would end up with a dangling prompt name. Aborting."
                )

        payload = build_payload(skill, prompt)
        print(f"Source skill: {skill['skill_name']} ({skill_id}) status={skill.get('status')} "
              f"utterances={len(payload.get('utterances', []))} tools={len(payload.get('tool_ids', []))} "
              f"owners={len(payload.get('owners', []))} prompt={'yes' if prompt else 'no'}")

        if args.dry_run:
            print(f"[DRY RUN] Would PUT /api/skills/admin/{skill_id} with keys: {sorted(payload)}")
            return
        if not args.yes and input(f"Upsert this skill on TARGET {args.target_api_url}? [y/N] ").strip().lower() != "y":
            sys.exit("Aborted.")

        target_token = get_token(args.target_token, "TARGET_STUDIO_TOKEN", "TARGET", args.target_web_url)
        result = call(
            client, "PUT", args.target_api_url, f"/api/skills/admin/{skill_id}", target_token, json=payload
        ).json()
        print(f"Target upserted: {result.get('skill_name')} ({result.get('skill_id')}) status={result.get('status')}")


if __name__ == "__main__":
    main()
