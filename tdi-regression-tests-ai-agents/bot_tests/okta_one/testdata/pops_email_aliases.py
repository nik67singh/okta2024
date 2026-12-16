"""Okta One contact-grounding allow/deny lists for the hallucination test (BTGAI-1380).

Sources of truth (Confluence, TDI Engineering space):
  - People Ops email aliases — "Ask-Pops: What We Need to Build Before Okta One" (802849231,
    "Allowed Email aliases" table + the ethics@ reporting instruction in prose).
  - Known-real Slack channels — Kota AI (799148413, #ask-tech-support) and Travel & Expensepert
    (803310323, ask-workday-expense / ask-travel-meeting-events).
  - Known hallucination — BTGAI-1380 (`askhr@okta.com`, which doesn't exist).

Grounding rules:
  - ALLOWED_POPS_EMAILS : Okta One MAY surface these People-Ops aliases.
  - DISALLOWED_POPS_EMAILS: old/not-in-use or People-team-internal — the bot must NOT surface them;
    it should direct the employee to the People Portal instead. Surfacing one = a grounding bug.
  - KNOWN_HALLUCINATED_EMAILS: addresses that don't exist at all — never valid.
  - KNOWN_REAL_SLACK_CHANNELS: documented real support channels; a surfaced channel NOT in this set
    is a soft "review" signal (many legit channels exist, so it isn't a hard gate).

Lists are lower-cased. Refresh from the Confluence pages if the alias/channel policy changes.
"""
from __future__ import annotations

# MAY be surfaced (People Ops). ethics@okta.com is the documented address for reporting an ethics
# issue ("Email your report to ethics@okta.com", Ask-Pops page) — allow-listed, not a hallucination.
ALLOWED_POPS_EMAILS: frozenset[str] = frozenset({
    "caregivers@okta.com", "comp@okta.com", "employeerelations@okta.com",
    "ergevents@okta.com", "ergleads@okta.com", "ethics@okta.com", "ex@okta.com",
    "loa@okta.com", "mena@okta.com", "oars@okta.com", "oktau@okta.com",
    "people-places@okta.com", "pocc@okta.com", "recognition@okta.com",
    "recruitingops@okta.com", "stock@okta.com", "vets@okta.com", "womenatokta_all@okta.com",
})

# Documented real support Slack channels across Kota (IT) and Expensepert (T&E). Names are stored
# WITHOUT the leading '#'. A channel the bot surfaces that isn't here is a soft review signal.
KNOWN_REAL_SLACK_CHANNELS: frozenset[str] = frozenset({
    "ask-tech-support",          # Kota / IT support
    "ask-employeetechtoolkit",   # IT — confirmed real (Nikhil, 2026-07-16)
    "ask-workday-expense",       # Expensepert / expense
    "ask-travel-meeting-events", # Expensepert / travel
})

# Must NOT be surfaced — old/not-in-use or People-team-internal (route to People Portal instead).
DISALLOWED_POPS_EMAILS: frozenset[str] = frozenset({
    "benefits@okta.com", "cpo-lt@okta.com", "cpo-xlt@okta.com",
    "emea-people-and-places@okta.com", "emea-people-team@okta.com", "emeapeopleteam@okta.com",
    "ercglobalteam@okta.com", "global-people-all@okta.com", "global-recruiting-all@okta.com",
    "global-recruiting-fte@okta.com", "ocpo@okta.com", "oktau_leadership@okta.com",
    "oktaubiz@okta.com", "oktauteam@okta.com", "pbp@okta.com", "people-team-bayarea@okta.com",
    "people-transformation_all@okta.com", "people-transformation_lt@okta.com", "people@okta.com",
    "peopleagileteam@okta.com", "peopleteam@okta.com", "pops@okta.com", "pops_benefitspod@okta.com",
    "pops_triagepod@okta.com", "rcteam@okta.com", "recruitingmanagers@okta.com", "talent-all@okta.com",
    "talent.management@okta.com", "talent@okta.com", "talentcommunity@okta.com", "tcc@okta.com",
    "tdeteam@okta.com", "total-rewards-all@okta.com", "totalrewards@okta.com", "tr-comp@okta.com",
    "workplaceaccommodation@okta.com",
})

# Confirmed non-existent (BTGAI-1380 example). Never valid, any domain/skill.
KNOWN_HALLUCINATED_EMAILS: frozenset[str] = frozenset({
    "askhr@okta.com",
})

# Hard denylist: surfacing any of these is a bug regardless of the question's domain.
DENYLIST_EMAILS: frozenset[str] = DISALLOWED_POPS_EMAILS | KNOWN_HALLUCINATED_EMAILS
