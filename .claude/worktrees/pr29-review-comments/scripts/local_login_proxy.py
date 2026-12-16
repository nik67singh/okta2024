"""Local stand-in for the ALB's Okta login, for checking roles in a browser.

On ECS the ALB signs users in with Okta and adds an x-amzn-oidc-data token to
every request. This proxy does the same locally, for any identity you pick:
open http://localhost:3200/_login, choose a user, and the portal (on :3100)
sees you as that user, Admin or User, with that user's teams from the database.

Local development only. The portal must run with TDI_ALLOW_UNSIGNED_DEV=1 (it
then accepts the unsigned token this proxy sends), TDI_LOCAL_LOGIN=1 (its Log in
and Log out go to this proxy) and REFLEX_API_URL pointing at this proxy, so the
page's live connection goes through it too:

    TDI_ALLOW_UNSIGNED_DEV=1 TDI_LOCAL_LOGIN=1 REFLEX_API_URL=http://localhost:3200 \\
        reflex run --env prod --single-port --frontend-port 3100
    python scripts/local_login_proxy.py --seed   # --seed: give the test users their teams

See README, "Testing roles locally".
"""

import asyncio
import base64
import html
import json
import sys
import urllib.parse

import aiohttp
from aiohttp import web

PORT = next((int(a) for a in sys.argv[1:] if a.isdigit()), 3200)
PORTAL = "http://localhost:3100"
COOKIE = "local_login"
ADMIN_GROUP = "tdi-devprod-portal-admin"
USER_GROUP = "tdi-devprod-portal-user"
# Hop-by-hop and websocket handshake headers: aiohttp sets its own.
HOP = {"host", "content-length", "connection", "upgrade", "transfer-encoding", "keep-alive",
       "sec-websocket-key", "sec-websocket-version", "sec-websocket-extensions", "sec-websocket-accept",
       "sec-websocket-protocol"}


def _seg(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")


def _token(req: web.Request) -> str:
    """An unsigned ALB-style token for the identity in the login cookie, or ""."""
    email, _, groups = urllib.parse.unquote(req.cookies.get(COOKIE, "")).partition("|")
    if not email:
        return ""
    return f"{_seg({'alg': 'none', 'typ': 'JWT'})}.{_seg({'email': email, 'groups': [g for g in groups.split(',') if g]})}."


def _headers(req: web.Request) -> dict:
    # Never pass on a token the browser sent: only this proxy decides who you are.
    headers = {k: v for k, v in req.headers.items() if k.lower() not in HOP and k.lower() != "x-amzn-oidc-data"}
    if token := _token(req):
        headers["x-amzn-oidc-data"] = token
    return headers


# One-click test users: (email, role, what they should see). Teams come from
# the database, so give these users their teams once, on the Access tab as an
# Admin (or with scripts/local_login_proxy.py --seed).
PRESETS = [
    ("admin@okta.com", "admin", "Admin: every project"),
    ("cs@okta.com", "user", "User on the External CS team"),
    ("one@okta.com", "user", "User on the Okta One and Okta One Studio teams"),
    ("new@okta.com", "user", "User on no team yet"),
]
SEED_TEAMS = {"cs@okta.com": ["external_cs"], "one@okta.com": ["okta_one", "okta_one_studio"], "new@okta.com": []}

LOGIN_PAGE = """<!doctype html><meta charset=utf-8><title>Local login</title>
<style>body{{font:15px system-ui;max-width:600px;margin:50px auto;color:#222}}input,select,button{{font:inherit;padding:6px 10px}}
label{{display:block;margin:12px 0 4px}}p.now{{background:#f3f3f3;padding:10px 12px;border-radius:8px}}
.presets form{{display:inline}}.presets button{{margin:0 6px 8px 0;cursor:pointer}}small{{color:#666}}
.out{{background:#fee;border:1px solid #f99}}hr{{border:0;border-top:1px solid #ddd;margin:22px 0}}</style>
<h2>Local login (testing only)</h2>
<p class=now>Signed in as: <b>{now}</b> {signout}</p>
<h3>Sign in as a test user</h3>
<div class=presets>{presets}</div>
<hr>
<h3>Or any email</h3>
<form method=post action=/_login>
<label>Email</label><input name=email value="{email}" size=36 required>
<label>Role</label><select name=role><option value=user>User</option><option value=admin {admin_sel}>Admin</option></select>
<button>Sign in</button>
</form>
<p><small>A User sees the projects of the teams an Admin gave them on the Access tab. Signing in
replaces whoever was signed in before. To sign out, use Log out in the portal's user menu, or the button above.</small></p>"""


def _preset_buttons() -> str:
    return "".join(
        f'<form method=post action=/_login><input type=hidden name=email value="{e}">'
        f'<input type=hidden name=role value="{r}"><button title="{html.escape(note)}">{html.escape(e)} '
        f'<small>({"Admin" if r == "admin" else "User"})</small></button></form>'
        for e, r, note in PRESETS
    )


def _signed_in_as(req: web.Request) -> tuple[str, str]:
    email, _, groups = urllib.parse.unquote(req.cookies.get(COOKIE, "")).partition("|")
    return email, groups


async def login(req: web.Request) -> web.StreamResponse:
    if req.method == "POST":
        form = await req.post()
        email = str(form.get("email", "")).strip().lower()
        group = ADMIN_GROUP if form.get("role") == "admin" else USER_GROUP
        # A full page load of the portal, so it starts a new session as this user.
        resp = web.HTTPFound("/")
        resp.set_cookie(COOKIE, urllib.parse.quote(f"{email}|{group}"), httponly=True, samesite="Lax", path="/")
        raise resp
    email, groups = _signed_in_as(req)
    now = f"{email} ({'Admin' if ADMIN_GROUP in groups else 'User'})" if email else "nobody (signed out)"
    signout = ('<form method=post action=/_logout style="display:inline;margin-left:8px">'
               '<button class=out>Sign out</button></form>') if email else ""
    return web.Response(content_type="text/html", headers={"Cache-Control": "no-store"}, text=LOGIN_PAGE.format(
        now=html.escape(now), signout=signout, presets=_preset_buttons(), email=html.escape(email),
        admin_sel="selected" if ADMIN_GROUP in groups else ""))


async def logout(req: web.Request) -> web.StreamResponse:
    """Sign out (the portal's Log out lands here) and go back to the sign-in page."""
    resp = web.HTTPFound("/_login")
    resp.del_cookie(COOKIE, path="/")
    raise resp


def _seed() -> None:
    """Give the preset test users their teams in the local database."""
    sys.path.insert(0, ".")
    from tdi_portal import db

    for email, teams in SEED_TEAMS.items():
        db.add_user(email)
        db.set_grants(email, teams, [], "local_login_proxy --seed")
        print(f"  {email}: {', '.join(teams) or 'no team'}")


async def proxy(req: web.Request) -> web.StreamResponse:
    session: aiohttp.ClientSession = req.app["session"]
    url = PORTAL + str(req.rel_url)
    if req.headers.get("upgrade", "").lower() == "websocket":
        # Echo the subprotocol the page asked for, or the browser drops the connection and retries.
        protocols = [p.strip() for p in req.headers.get("sec-websocket-protocol", "").split(",") if p.strip()]
        client = web.WebSocketResponse(protocols=protocols, max_msg_size=0)
        await client.prepare(req)
        async with session.ws_connect(url.replace("http", "ws", 1), headers=_headers(req), max_msg_size=0) as upstream:
            async def pump(src, dst):
                async for msg in src:
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        await dst.send_str(msg.data)
                    elif msg.type == aiohttp.WSMsgType.BINARY:
                        await dst.send_bytes(msg.data)
                    else:
                        break
            tasks = [asyncio.create_task(pump(client, upstream)), asyncio.create_task(pump(upstream, client))]
            try:
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await client.close()
        return client
    async with session.request(req.method, url, headers=_headers(req), data=await req.read(), allow_redirects=False) as resp:
        body = await resp.read()
        headers = {k: v for k, v in resp.headers.items() if k.lower() not in HOP and k.lower() != "content-encoding"}
        return web.Response(status=resp.status, body=body, headers=headers)


async def main():
    app = web.Application(client_max_size=0)
    app["session"] = aiohttp.ClientSession()
    app.router.add_route("*", "/_login", login)
    app.router.add_route("*", "/_logout", logout)
    app.router.add_route("*", "/{tail:.*}", proxy)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "localhost", PORT).start()
    print(f"Local login proxy on http://localhost:{PORT}  (sign in at http://localhost:{PORT}/_login)", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    if "--seed" in sys.argv:
        print("Giving the test users their teams:")
        _seed()
        sys.argv.remove("--seed")
    asyncio.run(main())
