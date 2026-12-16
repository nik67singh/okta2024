# OktaOne — Release Notes

A plain-language summary of what was delivered each week. Each release covers one calendar week (Monday–Sunday) and matches a version in [CHANGELOG.md](CHANGELOG.md). For the technical details, see the changelog.

---

## v0.0.4 — 05/18/2026 to 05/24/2026

**What's new this week**

- **Better feedback from users.** When someone submits feedback in the app, their original question and the assistant's answer now travel with the feedback, so the team can review them together with full context.
- **Tables in answers now look right.** Answers that include tables (rows and columns) now render properly in the chat instead of appearing as messy text.
- **Cleaner formatting in chat.** A new component handles all text formatting in the chat — things like bold, italics, lists, and tables — so messages look more consistent and polished.
- **Character counter for long prompts.** When you type a long question (more than 800 characters), a counter appears so you know how much you've written. The submit button alignment was also tidied up, and an issue where the input box would expand unexpectedly was fixed.

---

## v0.0.3 — 05/11/2026 to 05/17/2026

**What's new this week**

- **Polished navigation.** The sidebar where past conversations live got a styling refresh: text colors, truncation of long titles, and new tooltips and popovers when you hover over items.
- **Smarter, more grounded answers.** A safeguard was added so the assistant is less likely to "hallucinate" (invent information) when summarizing tool results. A new automated test catches this kind of failure.
- **No more dead-end answers.** When the assistant can't fully answer something, it now always ends with a helpful next step instead of leaving you stuck. An automated reviewer checks this every time.
- **Faster fixes for the team.** A new internal "preview" environment was set up so engineers can test agent changes safely before they reach real users. Several local development scripts were added to make day-to-day work on the agent quicker.
- **Follow-up question handling fixed.** A bug where partial follow-up answers behaved incorrectly was fixed, and the prompts were cleaned up.
- **Internal cleanup.** Some unused agent variables were removed, and accidentally-committed seed data was taken out.
- **Local testing of new skills.** Engineers can now test draft (not-yet-live) skills locally before turning them on for users. A separate bug that could corrupt agent state during local hot-reload was also fixed.
- **Secure tool access.** Before the assistant calls one of its tools, it now exchanges the user's identity for a tool-specific access token. This is a more secure way of granting access than what was used before, and it's backwards compatible. Ten new automated tests cover the new flow.

---

## v0.0.2 — 05/04/2026 to 05/10/2026

**What's new this week**

- **Skill versioning.** The database now tracks versions of skills, so the team can update skills safely without breaking older conversations.
- **Cleaner logging foundation.** All logging across the app was unified behind a single helper. This is invisible to users but makes it easier for the team to find and fix issues.
- **Smarter sub-questions.** When the assistant breaks a question into smaller parts, those sub-questions are now used properly when searching for relevant skills, leading to better answers.
- **Connector updates apply immediately.** A bug where changing a connector's configuration didn't fully refresh the user's session has been fixed.
- **Easier-to-maintain prompts.** All assistant prompts moved from being embedded in the code to standalone text files, making them easier to update.
- **Reliable deploys.** The deployment process was made more robust: better cleanup, status logging, and migrating credentials into a more secure secrets store.
- **Logs labeled by product.** Every log line now carries a "product" label so logs from OktaOne can be filtered separately from other products in shared monitoring tools (Splunk today, Grafana later).
- **Personalization improvements.** Personalization prompts were updated, and a few related bugs were fixed. Feedback popover options were refreshed and its styling was polished.
- **Faster thread titles.** Generating the title for a new conversation no longer blocks the conversation itself — you can keep talking while the title is being made in the background.
- **Better answers for common questions.** Several prompts were reworked to reduce wrong or made-up answers (hallucinations) and improve response speed.

---

## v0.0.1 — 04/27/2026 to 05/03/2026 (Alpha release)

**What's new this week**

- **Welcome to the Alpha.** The Alpha program officially started. A welcome popover explains what to expect from the Alpha, and a new "Alpha" badge in the UI makes it clear which version of the product you're using.

---

## v0.0.0.3 — 04/20/2026 to 04/26/2026

**What's new this week**

- **Big internal milestone: development version → testing environment.** A large bundle of agent, authentication, and infrastructure work was promoted from active development into a more stable testing environment. Highlights:
  - Agent authentication: the assistant now correctly accepts the user's identity tokens and a per-connector reference ID.
  - Human-in-the-loop and database migration improvements, so people can review or correct the assistant's work in certain flows.
  - Behind-the-scenes CI/CD pipeline build-out and cleanup, plus per-module ignore files to keep the repo tidy.
  - Several thread-related bugs were fixed (each thread is now correctly tied to a user).
- **New landing page and prompt form.** The landing page got a redesign, including the initial "what would you like to ask?" form.
- **Stay logged in across sessions.** Access and refresh tokens are now properly handled, and a bug where users couldn't log back in after logging out was fixed.
- **Polished profile area.** Long names and email addresses are now neatly truncated instead of overflowing the page.
- **More layouts.** New page layouts were created for the login and dashboard pages.
- **Single command to run dev environment.** Engineers can now start the frontend and backend together with one script.
- **Better tracing of what the assistant is doing.** Each conversation is now tagged in our internal tracing tool with the names of the skills it used, making it easier to diagnose problems.
- **Mock data for development.** Sample threads and recent-conversations data make it easier to develop and test the UI without needing a live backend.

---

## v0.0.0.2 — 04/13/2026 to 04/19/2026

**What's new this week**

- **Unified error and notification UI.** The component that shows error messages was generalized so the same component is now used for all kinds of notifications.
- **Consistent conversation width.** A design token was added for the maximum width of a conversation, so the layout looks consistent across screens.
- **New orbital loader animation.** A new loading animation was added for moments when the assistant is thinking.
- **Major frontend foundation update.** A large bundle of frontend groundwork was brought into the development branch, including:
  - Initial setup of the modern web framework (Next.js) the app is built on.
  - The first version of the user prompt form, with an animated border, disabled state, and reusable building blocks.
  - The first version of the conversation view, with proper spacing and message identification.
  - Mock API routes for offline development.
  - A refreshed navigation bar and a new footer.
  - Improvements to typography and styling consistency.
- **Database driver upgrade.** The library used to talk to the PostgreSQL database was upgraded to a newer major version, which is faster and better-supported.

---

## v0.0.0.1 — 04/06/2026 to 04/12/2026

**What's new this week**

- **The OktaOne Agent joins the repository.** This is the foundational week — the AI assistant ("the agent") was brought into the project and reorganized into a proper home (`backend/agent/`). Highlights:
  - The assistant's reasoning and conversation logic was ported in from a previous internal project.
  - A lighter way of loading the language model that powers the assistant was introduced, dramatically reducing the size of the deployed app.
  - Detailed logging was added so the team can see exactly what the assistant is doing in production.
  - The skill catalog now includes a category name for each skill.
  - A first smoke test, a pre-commit safety check, and an example environment file were added so new engineers can get set up quickly.
  - Naming was standardized from "Okta1" to "Okta One" across the codebase.
  - Two startup-stability bugs were fixed: one that caused harmless debug messages to appear as errors during shutdown, and one that prevented certain non-OpenAI language models from being used.
