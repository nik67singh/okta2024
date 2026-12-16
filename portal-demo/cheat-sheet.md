# Portal demo cheat sheet (one page)
https://tdi-devprod-portal.atko.ai/   |   Insights → Dashboard, Reports   |   Testing Tools → Performance

## Timing
| Time | Part | Key message |
|---|---|---|
| 0:00 | Opening | One place for results; each team sees its own projects |
| 0:30 | Dashboard (3 min) | What's failing, how often, who owns it |
| 3:30 | Reports (1.5 min) | Find any report; links respect access |
| 5:00 | Performance (3 min) | Run and review load tests in the portal |
| 8:00 | Close | Three takeaways, one next step |

## Dashboard: click path
Banner → filters → charts → **Frequent failures** → **Analyze** → **Triage** menu → coverage table

## Performance: demo run (say it out loud)
Project: ______ (nobody else testing)  ·  **dev**  ·  Concurrent users  ·  **1 user · 30 s**  ·  Start test
Badge: preparing → spawning → running → completed. Then: View → View in History → View Logs.

## Numbers to have ready  (fill in from the screen)
- Runner max users: ____   max duration: ____   confirmation above: ____ users / ____ s
- Environments offered in the dropdown: ____________
- Last run's success rate: ____   Latest pass rate on Dashboard: ____

## Short answers
| Question | Answer |
|---|---|
| Who sees what? | Admin: all. User: their team's projects. No team: a notice. Enforced on the server. |
| Is starting a test safe? | Needs team + Trigger jobs. Starter or Admin can stop. Runner enforces user/duration caps; high loads need confirmation. Demo = 1 user, 30 s, dev. |
| Can it hit production? | Only environments the dropdown offers: ____________. |
| Two people start at once? | One test per project at a time; the second is refused ("busy"). |
| Is the AI analysis reliable? | A hint from Claude on Bedrock using the failing logs. A person decides. It changes no result. |
| Data source? | Pipelines upload reports to S3; the portal reads them (cached ~5 min). Only triage marks are stored. |
| Replaces GitHub Actions / Locust? | No. Actions still runs pipelines (GitOps tab). The portal covers the common Locust cases without separate logins. |
| Cost / hosting? | One container on our ECS setup behind Okta. Don't quote a figure without checking. |
| Known gaps | No scheduled runs; one test at a time per project, no queue; a runner restart loses an in-progress test's state. |
| What's next? | Pick one: ______________________ |

## Don't
- Promise scheduling or quote costs  - Start a bigger run live  - Wait on a slow run: move on, come back

## Rescue
Slow load → "first load reads from S3", move on  ·  Start disabled → check the panel text  ·  Can't reach runner → backup recording  ·  Run fails → show logs: "here's exactly why"  ·  SSO expired → screenshots
