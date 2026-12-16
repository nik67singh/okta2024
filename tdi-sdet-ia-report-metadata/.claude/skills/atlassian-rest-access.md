# Skill: Atlassian REST Access
# Reach Jira and Confluence over REST with your own API token — not the MCP server.
# Team: Himanshu, Vi, Joseph, Nikhil

## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: atlassian-rest-access
  📁 Source: .claude/skills/atlassian-rest-access.md
  🎯 Mode: Atlassian REST (token auth, no MCP)
  ─────────────────────────────────────
  Jira or Confluence — and which ticket/page?

## Purpose
The Atlassian MCP server is expensive twice over: every result is verbose, and
its ~25 tool schemas load into context on **every** request whether used or not.
Direct REST with a personal API token returns exactly the fields asked for.

This is already the established direction — `.claude/scripts/jira_bug_helper.py`
says so in its own docstring: *"run via Bash instead of going through the
Atlassian MCP server for this specific, frequently-repeated operation."* This
skill generalises it to all Jira + Confluence work.

## Trigger Phrases
- "jira via rest"
- "use my jira token"
- "get this jira ticket"
- "search jira for"
- "read this confluence page"

---

## WHY — measured

Atlassian MCP **result** tokens across 3 sessions: **~129,600**

| MCP tool | Tokens | Calls | Avg |
|---|---|---|---|
| `getConfluencePage` | 46,290 | 14 | 3,306 |
| `searchJiraIssuesUsingJql` | 38,560 | 10 | 3,856 |
| `getJiraIssue` | 18,381 | 17 | 1,081 |
| `searchConfluenceUsingCql` | 13,236 | 2 | 6,618 |
| `createConfluencePage` | 13,134 | 3 | 4,378 |

Plus a **fixed schema cost on every request**. I can't measure my own context, so
treat this as an estimate, not a measurement: the four Confluence write tools each
carry a very long `body` format specification (~800 tokens each), and ~21 other
tools carry 150–400 each — plausibly **8–12k tokens per request** even when no
Atlassian tool is called. Over a few hundred requests that dwarfs the 129k above.

Equivalent REST calls with narrowed fields typically land at **100–600 tokens**.

---

## ONE-TIME SETUP (per person)

Auth is **per-user, not a shared team secret** — tickets get filed as the actual
person running the command.

1. Create a token: https://id.atlassian.com/manage-profile/security/api-tokens
2. Export in your own shell profile (`~/.zshrc`), never in `config/.env`, never
   committed:
   ```bash
   export JIRA_EMAIL="nikhil.singh@okta.com"
   export JIRA_API_TOKEN="…"          # keep out of shell history
   export JIRA_BASE_URL="https://oktainc.atlassian.net"   # optional, this is the default
   ```
3. Verify:
   ```bash
   curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" \
     "$JIRA_BASE_URL/rest/api/3/myself" | jq -r '.displayName, .emailAddress'
   ```

Atlassian API tokens now **expire**. A sudden `401` usually means an expired
token, not a bad request — the helper script already says so on 401.

**Never** echo `$JIRA_API_TOKEN`, paste it into a file, or include it in output.
Use `-u "$JIRA_EMAIL:$JIRA_API_TOKEN"` so it stays in the env, not the argv.

---

## JIRA — use the existing helper first

`.claude/scripts/jira_bug_helper.py` already wraps the three common operations
with pagination, 401 diagnostics, and a dry-run mode. Prefer it over raw curl.

```bash
# Dedup search under an epic
python .claude/scripts/jira_bug_helper.py search --epic BTGAI-1766 \
  --keywords "login" "MFA" --json

# Single ticket
python .claude/scripts/jira_bug_helper.py get BTGAI-2433 --json

# Preview a bug payload — no network call
python .claude/scripts/jira_bug_helper.py create --project BTGAI \
  --summary "…" --parent BTGAI-1766 --description-file /tmp/bug.txt --dry-run

# File it for real (drop --dry-run)
```

Flags: `--base-url`, `--email`, `--json`, and for `search`:
`--epic`, `--epic-field {parent,epic_link}`, `--keywords`, `--jql`, `--max-results`.

Always pass `--json` when the output feeds further analysis, and **always
`--dry-run` first** on `create`.

### Raw Jira REST for anything the script doesn't cover

Narrow `fields` every time — this is where the saving is.

```bash
# One issue, three fields  (~80 tokens vs ~1,100 via MCP)
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" \
  "$JIRA_BASE_URL/rest/api/3/issue/BTGAI-2433?fields=summary,status,assignee" \
  | jq -r '"\(.key)\t\(.fields.status.name)\t\(.fields.summary)"'

# JQL search — note the endpoint
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -X POST \
  -H "Content-Type: application/json" \
  "$JIRA_BASE_URL/rest/api/3/search/jql" \
  -d '{"jql":"project=BTGAI AND status!=Done ORDER BY created DESC",
       "fields":["key","summary","status"],"maxResults":25}' \
  | jq -r '.issues[] | "\(.key)\t\(.fields.status.name)\t\(.fields.summary)"'

# Transitions / comments, minimal
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" \
  "$JIRA_BASE_URL/rest/api/3/issue/BTGAI-2433/transitions" \
  | jq -r '.transitions[] | "\(.id)\t\(.name)"'
```

**Endpoint note:** use `POST /rest/api/3/search/jql`. The older
`GET /rest/api/3/search` was removed by Atlassian (~Sept 2025). The `/jql`
endpoint paginates with `nextPageToken` + `isLast` — **not** `startAt` — and
returns **no total count**. Don't report a total you didn't get.

---

## CONFLUENCE — raw REST (no helper script exists yet)

Base: `$JIRA_BASE_URL/wiki`. Same Basic auth. Cloud serves both v1
(`/wiki/rest/api`) and v2 (`/wiki/api/v2`).

```bash
# Page body as text — strip tags and cap length (the big win)
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" \
  "$JIRA_BASE_URL/wiki/api/v2/pages/996180630?body-format=storage" \
  | jq -r '.body.storage.value' \
  | sed 's/<[^>]*>//g' | tr -s ' \n' ' \n' | head -c 4000

# Title + version only — for a existence/currency check (~40 tokens)
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" \
  "$JIRA_BASE_URL/wiki/api/v2/pages/996180630" \
  | jq -r '"\(.title)\tv\(.version.number)\t\(.version.createdAt)"'

# CQL search — titles + ids only
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -G \
  "$JIRA_BASE_URL/wiki/rest/api/content/search" \
  --data-urlencode 'cql=title ~ "TDI Artifactory" AND type = page' \
  --data-urlencode 'limit=15' \
  | jq -r '.results[] | "\(.id)\t\(.title)"'

# Child pages
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" \
  "$JIRA_BASE_URL/wiki/api/v2/pages/996180630/children?limit=50" \
  | jq -r '.results[] | "\(.id)\t\(.title)"'
```

**Reading rule:** never pull a full page body when the question is "does this
page mention X?" — fetch, strip tags, `grep` it, and keep only the matching lines.

### Writing to Confluence

Creating and updating pages is where raw REST gets genuinely fiddly: the v2 API
needs the current `version.number` incremented on every update, and page bodies
in `storage` format are XHTML with Confluence-specific macros that are easy to
corrupt.

```bash
# Update requires the CURRENT version + 1
CUR=$(curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" \
  "$JIRA_BASE_URL/wiki/api/v2/pages/<ID>" | jq -r '.version.number')
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -X PUT \
  -H "Content-Type: application/json" \
  "$JIRA_BASE_URL/wiki/api/v2/pages/<ID>" \
  -d "$(jq -n --arg t "<TITLE>" --arg b "<p>…</p>" --argjson v $((CUR+1)) \
    '{id:"<ID>",status:"current",title:$t,body:{representation:"storage",value:$b},version:{number:$v}}')"
```

**This is the one case where the MCP tool may still be the better trade.** Its
`updateConfluencePage` handles version bumping and validates the body format, and
a corrupted page costs more to fix than the tokens saved. For **substantial
authored pages with macros/panels, prefer MCP.** For reads, searches, and simple
text updates, use REST.

Confirm before writing to any shared Confluence space either way — a page edit is
outward-facing and visible to the team.

---

## WHEN MCP IS STILL THE RIGHT CHOICE

Be honest about the exceptions rather than forcing REST everywhere:

- Authoring a rich Confluence page (panels, macros, layouts, mentions)
- Updating an existing page whose macros must survive the round trip
- A one-off exploratory call where writing the curl costs more than the tokens saved
- Anything needing `getAccessibleAtlassianResources` / cloudId discovery

Everything else — issue lookups, JQL, transitions, comments, page reads, CQL
search, child listings — goes over REST.

---

## OUTPUT FORMAT

```
ATLASSIAN REST
──────────────
TARGET  : [Jira KEY | Confluence page id/title]
METHOD  : [jira_bug_helper.py <cmd> | curl <endpoint>]
FIELDS  : [exactly what was requested]
RESULT  : [the narrow answer]
COST    : ~[tokens]  (MCP equivalent ≈ [tokens])
```

If a call returns 401, report "token expired or invalid — regenerate at
id.atlassian.com" rather than retrying with different syntax. Never print the
token, and never write it to a file.
