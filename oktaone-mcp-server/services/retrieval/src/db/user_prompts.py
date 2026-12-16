"""CRUD for user_prompts (see migration 007). Scoped by user_email; callers must
pass the authenticated email from the Okta session, never from the form."""
from __future__ import annotations

from typing import Optional

from src.agent.prompt_guard import check_prompt
from src.db import get_conn


def list_prompts(user_email: str) -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT prompt_name, prompt_body, guard_verdict, guard_reason, "
            "updated_at FROM user_prompts WHERE user_email=%s "
            "ORDER BY updated_at DESC",
            (user_email,),
        )
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def get_prompt(user_email: str, prompt_name: str) -> Optional[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT prompt_name, prompt_body, guard_verdict, guard_reason, "
            "updated_at FROM user_prompts WHERE user_email=%s AND prompt_name=%s",
            (user_email, prompt_name),
        )
        row = cur.fetchone()
        if not row:
            return None
        cols = [c.name for c in cur.description]
        return dict(zip(cols, row))


def upsert_prompt(user_email: str, prompt_name: str, prompt_body: str) -> tuple[bool, str]:
    """Guard-check, then upsert. Returns (ok, reason)."""
    name = (prompt_name or "").strip()
    if not name:
        return False, "prompt name required"
    if len(name) > 100:
        return False, "prompt name must be <= 100 chars"

    ok, reason = check_prompt(prompt_body)
    if not ok:
        return False, reason

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO user_prompts
                (user_email, prompt_name, prompt_body, guard_verdict, guard_reason)
            VALUES (%s, %s, %s, 'safe', NULL)
            ON CONFLICT (user_email, prompt_name) DO UPDATE SET
                prompt_body   = EXCLUDED.prompt_body,
                guard_verdict = 'safe',
                guard_reason  = NULL,
                updated_at    = now()
            """,
            (user_email, name, prompt_body),
        )
    return True, ""


def delete_prompt(user_email: str, prompt_name: str) -> bool:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM user_prompts WHERE user_email=%s AND prompt_name=%s",
            (user_email, prompt_name),
        )
        return cur.rowcount > 0
