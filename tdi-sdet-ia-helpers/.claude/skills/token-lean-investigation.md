# Skill: Token-Lean Investigation
# Keep context small while investigating this repo.
# Team: Himanshu, Vi, Joseph, Nikhil — this is a shared standard, not a preference.

## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: token-lean-investigation
  📁 Source: .claude/skills/token-lean-investigation.md
  🎯 Mode: Token-Lean Investigation
  ─────────────────────────────────────
  Budget discipline on. What are we investigating?

## Purpose
Investigating this repo burns context fast: big pytest logs, 1500-line
test_data.json files, CI logs, Confluence pages, Jira dumps. This skill is the
order of operations that gets the same answer for a fraction of the tokens.

## Trigger Phrases
- "investigate this efficiently"
- "token-lean"
- "keep context small"
- "audit my token usage"

---

## WHY — measured from 3 real sessions in this project

Text tool output totalled **919,622 tokens**. Where it went:

| Tool | Tokens | Calls | Avg/call |
|---|---|---|---|
| Read | 318,600 | 131 | 2,432 |
| Bash | 221,600 | 543 | 408 |
| TaskOutput | 104,423 | 46 | 2,270 |
| Sheets read_sheet_values | 70,777 | 14 | 5,055 |
| Confluence getPage | 46,290 | 14 | 3,306 |
| Jira JQL search | 38,560 | 10 | 3,856 |

Specific waste found, all avoidable:
- `reports/hitl_sweep/results.csv` read **twice** — 15,451 tok each
- `run_argo_pipeline_tests.py` read **three times** — 12,128 + 11,104 + 11,104
- **168 of 543** Bash calls opened with a redundant `cd` into the repo
- **60** Bash calls were pure `echo "==="` / `echo "---"` separators
- The same Sheets range fetched twice (11,896 ×2), and again (8,929 ×2)

Note on images: base64 stored in a transcript is **not** token cost. Claude caps
images at 1568px, so a 1920×1080 screenshot is ~1,844 tokens, not 77k. Text is
the real target. (See `playwright-failure-triage` for screenshot rules.)

---

## RULE 1 — Probe before you read

Never open a file blind. One cheap probe first:

```bash
wc -l path/to/file.py            # lines
du -h path/to/file.json          # size
```

Then read only what you need:

```bash
sed -n '120,180p' file.py        # a known range
grep -n "def target_function" file.py   # find the range first
```

Thresholds:
- **< 400 lines** → `Read` the whole file, it's fine
- **400–1500 lines** → `grep -n` for the symbol, then `Read` with `offset`/`limit`
- **> 1500 lines** → never read whole; slice only
- **Any `test_data.json`** → never read whole. `jq` it:
  ```bash
  jq 'length' test_data.json
  jq -r '.[].test_id' test_data.json | head -20
  jq '.[] | select(.test_id=="esc_07")' test_data.json
  ```

## RULE 2 — Never re-read the same file

The single clearest waste in the measured sessions. If a file is already in
context, **restate what you know** instead of re-reading it. If you only need to
confirm one line, `grep -n` that line — 30 tokens instead of 12,000.

After an `Edit`, do **not** re-read to verify. `Edit` fails loudly if the match
didn't apply; a successful edit is already confirmation.

## RULE 3 — Never poll background tasks

`TaskOutput` cost 104,423 tokens across 46 calls, and it re-reads the **whole
accumulated output** every call — polling the same task twice costs double.
It is also deprecated.

- Background work notifies you on completion. **Wait for the notification.**
- For a background Bash task, `Read` the output file path from the tool result.
- For a subagent, use the Agent tool's returned result. Never `Read` its
  `.output` file — that's a symlink to the full JSONL transcript and will
  overflow context.

## RULE 4 — Batch Bash, and strip the ceremony

543 Bash calls at ~408 tok each. Each call carries fixed overhead, so **fewer,
denser calls win**.

- Combine independent checks into **one** call with `&&` or newlines
- **Drop `cd`.** Use absolute paths. `cd` in a compound command can trigger a
  permission prompt, and the shell cwd resets anyway — 168 calls paid for nothing
- **Drop `echo "==="` separators.** If you need labels, use one `printf` with
  `\n`, or just let the command output speak
- Prefer `grep -c` (a count) over `grep -rn` (every match) when you only need
  to know *whether* something exists
- Cap noisy output at the source: `| head -30`, `| tail -20`

## RULE 5 — Budget MCP calls by field, not by call

These tools default to returning everything. Always narrow.

**Confluence** — read as markdown, not html:
```
contentFormat: "markdown"     # ~3k tokens
contentFormat: "html"         # ~11k tokens for the same page
```
Use `html` **only** when you need to round-trip an edit and preserve macros.

**Jira** — the default returns 13 fields including full `description`:
```
fields: ["key", "summary", "status"]        # what you usually need
fields: ["*all"]                            # almost never
```
For counts, use `searchResultMode: "count"` rather than fetching issues.

**Google Sheets** — 5,055 tok/call average. Request a narrow `range_name`
(`'Sheet1'!A1:D50`), never a whole sheet, and never the same range twice.

**Any oversized MCP result** gets written to a file instead of returned. Don't
`Read` it whole — the lines are too long for `offset`/`limit`. Slice by character
range or parse it:
```bash
python3 -c "
import json
d=json.load(open('/path/to/tool-result.txt'))
items = d if isinstance(d,list) else d.get('files',[])
print(len(items))
for f in items[:40]: print(f['filename'], f.get('additions'), f.get('deletions'))
"
```

## RULE 6 — Search shape matters

- Know the symbol → `grep -rn "symbol" --include="*.py"` and read the hit
- Know the filename → `find`/glob, don't grep the tree
- Exploring a concept → `grep -rl` (files only), pick one, then read
- Never `grep -rn` a bare common word across the repo; scope with `--include`
  and a path

## RULE 7 — Right model for the job

Token cost is model-weighted. Match the tier to the work:

| Work | Tier |
|---|---|
| Structured extraction, CSV/JSON reshaping, mechanical edits | Haiku |
| Test authoring, gap analysis, report generation | Sonnet |
| Code review, architecture, multi-file debugging | Opus |

Say so out loud if the session is on a heavier model than the task needs, and
suggest `/model <name>` — same guidance as the subagent headers.

---

## ANTI-PATTERNS — call these out when you see them

```
❌ cd /Users/…/tdi-sdet-ia && cat conftest.py
✅ grep -n "asyncio\|fixture" /Users/…/tdi-sdet-ia/conftest.py

❌ Read the 1528-line test_data.json to count cases
✅ jq 'length' test_data.json

❌ Read run_argo_pipeline_tests.py again to check _run_ui's signature
✅ It's already in context — restate it

❌ TaskOutput(task_id, block=true) … then again 30s later
✅ Wait for the completion notification

❌ getConfluencePage(contentFormat="html") to read a page
✅ contentFormat="markdown"

❌ echo "=== step 1 ===" (its own Bash call)
✅ Fold the label into the command that follows, or drop it
```

---

## OUTPUT — when asked to audit token usage

Report in this shape:

```
CONTEXT AUDIT
─────────────
Biggest sinks   : [tool] [tokens] [calls] — [what drove it]
Avoidable       : [re-reads / polling / unbatched calls] ≈ [tokens]
Cheaper path    : [the specific command or field-narrowing that replaces it]
Est. saving     : [tokens] ([%] of the sink)
```

Ground every number in something measured, not estimated. If you haven't
measured it, say so.
