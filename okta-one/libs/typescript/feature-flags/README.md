# @okta-one/feature-flags (shared TS client)

Provider-agnostic feature-flag client backed by the **AWS AppConfig Agent**
sidecar (`localhost:2772`). Reusable across every Okta One Next.js app —
`frontend` and `Studio/apps/web`. **Server-side only.**

## Usage (server runtime only)

```ts
// app/api/checkout/route.ts (Route Handler) or a Server Component
import { flags } from "@okta-one/feature-flags";

export async function GET() {
  const on = await flags.isEnabled("new_checkout_flow", false); // fail-CLOSED
  return Response.json({ variant: on ? "new" : "legacy" });
}
```

`def` is the **fail-open / fail-closed** choice per flag. The client **never
throws** — on agent-unreachable / timeout / non-200 / missing key it returns
your default. Safe to adopt before the AppConfig infra is live (every flag reads
as its default until the agent serves real values).

> **Never** import this into a client component and **never** surface flag
> config via `NEXT_PUBLIC_*`. Evaluate server-side; pass only the resolved
> boolean to the client.

## Target audience / ramp (context)

Same model as the Python client. Pass request identity as `context` when the
flag JSON has cohort attributes. Ramp by editing AppConfig JSON over time:

1. Admins → `"allowed_okta_groups": ["admins"]`
2. Beta → `["admins", "beta-users"]`
3. All → remove audience fields (or `rollout_percent: 100`)

```ts
const on = await flags.isEnabled("new_search", false, {
  groups: session.groups,
  email: session.email,
  user_id: session.sub,
});
```

| Flag attribute | Context key(s) | Behavior |
|---|---|---|
| *(none of the below)* | — | Global on/off via `enabled` |
| `allowed_okta_groups` / `allowed_groups` | `groups` / `okta_groups` | Any overlap |
| `allowed_emails` | `email` | Case-insensitive |
| `rollout_percent` (0–100) | `user_id` / `sub` / `email` | Stable hash bucket |

Targeted flag + empty/non-matching context → **off**. `getValue` uses the same
audience gate.

## Consuming it (path alias + transpilePackages)

The shared source is imported directly (no publish step). Each consuming app:

1. **tsconfig path alias** → the lib source. In `frontend/tsconfig.json`:
   ```jsonc
   "paths": {
     "@/*": ["./src/*"],
     "@okta-one/feature-flags": ["../libs/typescript/feature-flags/src/index.ts"]
   }
   ```
   In `Studio/apps/web/tsconfig.json` the relative path is
   `../../../libs/typescript/feature-flags/src/index.ts`.

2. **Next.js `transpilePackages`** so Next compiles the out-of-app TS source:
   ```ts
   // next.config.*
   transpilePackages: ["@okta-one/feature-flags"]
   ```

> **Build validation note:** compiling TS from outside the app root across two
> separate workspace roots (root `frontend` vs the `Studio` monorepo) has
> Next-version-specific nuances. The tsconfig aliases + `transpilePackages`
> entries are wired here, but each app's `next build` should be confirmed in CI;
> if Next still won't resolve the external source, the fallback is to make this
> a real workspace package (add to the app's `package.json` as a `file:` dep or
> publish to the internal registry).

## Config (env — injected by the platform charts)

When `appconfig.enabled` is set on the service, the `next-app` chart injects
these into the app container (via `appconfig-agent.appEnv`):

| Env var | Meaning | Default |
|---|---|---|
| `APPCONFIG_APPLICATION` | AppConfig Application name | *(required)* |
| `APPCONFIG_ENVIRONMENT` | `dev` / `uat` / `prod` | *(required)* |
| `APPCONFIG_CONFIGURATION` | flag Configuration Profile | *(required)* |
| `APPCONFIG_AGENT_URL` | agent base URL | `http://localhost:2772` |

## Provider-agnostic

Call sites use only `isEnabled` / `getValue` (optional `context`). Swapping
AppConfig for LaunchDarkly / Unleash later = a new `FlagProvider`; call sites
don't change.
