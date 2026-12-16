// @okta-one/feature-flags — shared, provider-agnostic feature-flag client.
//
// Reads the local AWS AppConfig Agent sidecar at
// localhost:2772 with safe defaults. Reusable across every Okta One Next.js
// app (okta-one frontend, Studio/apps/web).
//
// SERVER-SIDE ONLY. Import from Route Handlers / Server Components / server
// actions. NEVER import into a client component and NEVER expose via
// NEXT_PUBLIC_* — that would leak config to the browser.
//
// Optional `context` enables target-audience evaluation against flag JSON
// attributes (groups, emails, rollout %). AppConfig only delivers the blob.
//
// Config (env — injected into the app container by the platform charts when
// appconfig.enabled; see appconfig-agent.appEnv):
//   APPCONFIG_APPLICATION, APPCONFIG_ENVIRONMENT, APPCONFIG_CONFIGURATION,
//   APPCONFIG_AGENT_URL (default http://localhost:2772)

export type Flag = { enabled?: boolean } & Record<string, unknown>;

/** Request identity for cohort / ramp evaluation. */
export type FlagContext = {
  groups?: string[];
  okta_groups?: string[];
  email?: string;
  user_id?: string;
  sub?: string;
  [key: string]: unknown;
};

export interface FlagProvider {
  getFlag(key: string): Promise<Flag | undefined>;
}

function asStrList(value: unknown): string[] {
  // AppConfig Feature Flags supports string arrays; also accept CSV strings.
  if (typeof value === "string") {
    return value.split(",").map((p) => p.trim()).filter(Boolean);
  }
  if (!Array.isArray(value)) return [];
  return value.filter((v) => v != null && String(v) !== "").map(String);
}

/** Prefer first non-empty list (matches Python ``a or b`` for list attrs). */
function firstNonEmptyList(...values: unknown[]): string[] {
  for (const v of values) {
    const list = asStrList(v);
    if (list.length > 0) return list;
  }
  return [];
}

function hasAudienceRules(flag: Flag): boolean {
  const groups = firstNonEmptyList(flag.allowed_okta_groups, flag.allowed_groups);
  const emails = asStrList(flag.allowed_emails);
  return groups.length > 0 || emails.length > 0 || flag.rollout_percent != null;
}

/** Stable 0–99 bucket for a user id (matches Python sha256[:8] % 100). */
async function rolloutBucket(flagKey: string, userId: string): Promise<number> {
  const data = new TextEncoder().encode(`${flagKey}:${userId}`);
  const digest = await crypto.subtle.digest("SHA-256", data);
  const view = new DataView(digest);
  // first 4 bytes as unsigned → same spirit as Python int(digest[:8], 16) % 100
  return Number(view.getUint32(0) % 100);
}

async function matchesAudience(
  flagKey: string,
  flag: Flag,
  context: FlagContext | undefined,
): Promise<boolean> {
  if (!hasAudienceRules(flag)) return true;

  const ctx = context ?? {};
  const userGroups = new Set(firstNonEmptyList(ctx.groups, ctx.okta_groups));
  const userEmail = String(ctx.email ?? "").trim().toLowerCase();
  const userId = String(ctx.user_id ?? ctx.sub ?? userEmail ?? "").trim();

  const allowedGroups = new Set(
    firstNonEmptyList(flag.allowed_okta_groups, flag.allowed_groups),
  );
  const allowedEmails = new Set(
    asStrList(flag.allowed_emails).map((e) => e.toLowerCase()),
  );

  if (allowedEmails.size > 0 && userEmail && allowedEmails.has(userEmail)) {
    return true;
  }
  if (allowedGroups.size > 0 && userGroups.size > 0) {
    for (const g of userGroups) {
      if (allowedGroups.has(g)) return true;
    }
  }

  if (flag.rollout_percent != null && userId) {
    const p = Number(flag.rollout_percent);
    if (!Number.isFinite(p)) return false;
    if (p >= 100) return true;
    if (p <= 0) return false;
    const bucket = await rolloutBucket(flagKey, userId);
    return bucket < p;
  }

  return false;
}

/** Reads the local AWS AppConfig Agent. For a FeatureFlags profile the agent
 *  returns a JSON object keyed by flag name: { flag: { enabled, ...attrs } }. */
export class AppConfigAgentProvider implements FlagProvider {
  private readonly application: string;
  private readonly environment: string;
  private readonly configuration: string;
  private readonly agentUrl: string;
  private readonly timeoutMs: number;
  private readonly cacheTtlMs: number;
  private cache?: Record<string, Flag>;
  private cacheAt = 0;

  constructor(opts: {
    application?: string;
    environment?: string;
    configuration?: string;
    agentUrl?: string;
    timeoutMs?: number;
    cacheTtlMs?: number;
  } = {}) {
    // ?? "" (not !) so an unset var doesn't put the literal string "undefined"
    // into the agent URL before appconfig.enabled injects config. An empty
    // name yields a bad URL → the fetch fails → the facade returns the default.
    this.application = opts.application ?? process.env.APPCONFIG_APPLICATION ?? "";
    this.environment = opts.environment ?? process.env.APPCONFIG_ENVIRONMENT ?? "";
    this.configuration = opts.configuration ?? process.env.APPCONFIG_CONFIGURATION ?? "";
    this.agentUrl = (opts.agentUrl ?? process.env.APPCONFIG_AGENT_URL ?? "http://localhost:2772").replace(/\/+$/, "");
    this.timeoutMs = opts.timeoutMs ?? 300; // keep tiny — never block the request
    this.cacheTtlMs = opts.cacheTtlMs ?? 5000; // agent is the real cache
  }

  private url(): string {
    return `${this.agentUrl}/applications/${this.application}/environments/${this.environment}/configurations/${this.configuration}`;
  }

  private async fetchAll(): Promise<Record<string, Flag>> {
    if (this.cache && Date.now() - this.cacheAt < this.cacheTtlMs) return this.cache;
    const ac = new AbortController();
    const t = setTimeout(() => ac.abort(), this.timeoutMs);
    try {
      const res = await fetch(this.url(), {
        signal: ac.signal,
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!res.ok) throw new Error(`AppConfig agent HTTP ${res.status}`);
      const data = (await res.json()) as Record<string, Flag>;
      this.cache = data;
      this.cacheAt = Date.now();
      return data;
    } finally {
      clearTimeout(t);
    }
  }

  async getFlag(key: string): Promise<Flag | undefined> {
    return (await this.fetchAll())[key];
  }
}

/** Provider-agnostic facade. Never throws into the caller — returns the
 *  supplied default on any failure (agent down, timeout, missing key). */
export class FeatureFlags {
  constructor(private readonly provider: FlagProvider = new AppConfigAgentProvider()) {}

  async isEnabled(
    key: string,
    def = false,
    context: FlagContext = {},
  ): Promise<boolean> {
    try {
      const f = await this.provider.getFlag(key);
      if (!f) return def;
      if (!Boolean(f.enabled ?? def)) return false;
      return matchesAudience(key, f, context);
    } catch (e) {
      console.warn(`[feature-flags] ${key} unavailable; using default=${def}`, e);
      return def;
    }
  }

  async getValue<T>(
    key: string,
    attribute: string,
    def: T,
    context: FlagContext = {},
  ): Promise<T> {
    try {
      const f = await this.provider.getFlag(key);
      if (!f || !f.enabled) return def;
      if (!(await matchesAudience(key, f, context))) return def;
      return (f[attribute] as T) ?? def;
    } catch (e) {
      console.warn(`[feature-flags] ${key}.${attribute} unavailable; using default`, e);
      return def;
    }
  }
}

/** Shared singleton for convenience. */
export const flags = new FeatureFlags();
