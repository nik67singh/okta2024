# TDI Devprod Portal demo: speaker notes
Audience: Director. Length: 8-9 minutes + questions. Tabs: Dashboard, Reports, Performance.
URL: https://tdi-devprod-portal.atko.ai/

Words in *italics* are what to do. Quoted lines are what to say. `[check]` = confirm the real value on screen before you say it.

---

## Before you start (do this 15 minutes earlier)
- [ ] Signed in as **Admin** (you see every project).
- [ ] Three tabs open and loaded once (so data is cached): Dashboard, Reports, Performance.
- [ ] Performance: pick the project **nobody else is testing**. If someone's run is active, Start is disabled and it says "test in progress".
- [ ] Decide the demo project and note its limits: read the "Maximum … users and … seconds" line under the stages. `[check]`
- [ ] One failing test with an **Analyze** button found on the Dashboard. One report you will open on Reports.
- [ ] Backup: a screenshot or short recording of a finished run, in case the network or SSO fails.
- [ ] Do one full practice run the day before. Allow 1-2 minutes per run end to end.

---

## 0:00 Opening (30 sec)
"We support several AI agents, and each has its own test pipelines: regression, evals, security and load. Results used to be spread across GitHub Actions, S3 and the Locust consoles. This portal puts them in one place, and each team only sees its own projects. I'll show three tabs: Dashboard, Reports and Performance."

---

## 0:30 Dashboard (3 min)  *Insights → Dashboard*

**Banner (20 sec)**
"This is the headline: pass rate, number of reports, failures and average duration. Each number shows the change against the previous period of the same length."

**Filters (20 sec)** *Point at Project, Env, Test, date range.*
"Everything below follows these filters. They stay fixed when I scroll."

**Charts (30 sec)**
"Pass rate over time, and pass rate by project or by test."

**Frequent failures (45 sec)** *Scroll to the card.*
"These are test cases that failed in two or more runs, most failures first. This is the list that needs attention."
*Click Analyze on one row.*
"This sends the failing cases and their logs to Claude on Amazon Bedrock and returns a likely cause. It's a hint to speed up triage. A person still decides."

**Triage (30 sec)** *Open the Triage menu.*
"Anyone on the owning team can mark a failure as Product bug, Test fix or Flaky. It records who and when, and clears itself once the test passes in its three newest runs."

**Coverage (15 sec)**
"The coverage table shows which project, environment and test combinations have recent results."

**One line to land it:** "It answers what's failing, how often, and who owns it, without opening any pipeline."

---

## 3:30 Reports (1.5 min)  *Insights → Reports*
"This is the full list of reports for the projects you can see. Filter by project, environment and test type."
*Click View on one report.*
"It opens in the page. I can copy the link and share it. The link checks access every time, so sharing it doesn't give anyone more access than they already have."

**One line to land it:** "One place to find any report, with the same access rule everywhere."

---

## 5:00 Performance (3 min)  *Testing Tools → Performance*

**History (30 sec)**
"Every load test run for each project, newest first. It opens on All time. Success rate, peak requests per second, p95 latency, failures and duration."

**Start a run (45 sec)** *Scroll to the Run a load test card.*
"This is the new part. I pick the project, the environment and the load mode, and set the stages."
*Choose dev, Concurrent users, 1 user, 30 seconds.*
"I'm saying this out loud on purpose: this is one user for thirty seconds against dev. Tiny."
*Click Start test.*

**While it runs (60 sec)** *Point at the status panel.*
"The badge changes colour as the run moves along: preparing, spawning, running, then completed. The bar shows the workers that are ready. Live stats show users, requests, success rate and p95. The logs fill in below."

**Safety (20 sec)**
"Starting needs the project's team and the Trigger jobs permission. Only the person who started it, or an Admin, can stop it. Closing this page doesn't stop the run. The runner's own limits for users and duration apply."

**Result (30 sec)** *When the badge goes green, find the new run in the table.*
*Click View, then View in History.*
"Here's the finished run: the stage table, the endpoints, the charts. View Logs opens that run's logs. These all work inside the portal, not on a separate Locust site that needs its own login."

> If the run is slow: don't wait. Say "this will finish in a minute", move to the close, then come back and open it.

---

## 8:00 Close (30 sec)
"Three things to take away: one place for results across every agent, access that follows team ownership, and the ability to run and review load tests without leaving the portal. Next I'd like to [pick one: roll it out to more projects / add scheduled runs / link failures to Jira]."

---

## Things not to say
- Don't promise scheduling. Runs start immediately.
- Don't give cost numbers unless you have checked them.
- Don't start a bigger run live.
- Avoid implementation talk (Reflex, Terraform, cache design) unless asked.

## If something goes wrong
| Problem | Say / do |
|---|---|
| Page is slow on first load | "The first load reads the reports from S3." Move on. |
| Start test is disabled | Look at the panel. "A test is in progress" = pick another project. "Not configured" = say it's ready to switch on and show the history instead. |
| "Runner could not be reached" | "That's the network path between the portal and the runner." Switch to the backup recording. |
| Run fails | Show the status and logs. "Here is exactly why it failed." It still demonstrates the feature. |
| SSO expires | Use the screenshots. |
