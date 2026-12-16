import { resolveMiddlewareResponse } from "./middleware-auth-gate";

describe("resolveMiddlewareResponse", () => {
  const requestUrl = "https://studio.one.dev.atko.ai";

  it("redirects an unauthenticated request to a protected path", () => {
    const decision = resolveMiddlewareResponse(
      "/coworker-skills",
      "",
      false,
      requestUrl,
    );
    expect(decision).not.toBeNull();
    expect(decision?.redirectTo).toContain("/signin");
    expect(decision?.redirectTo).toContain(
      `returnTo=${encodeURIComponent("/coworker-skills")}`,
    );
  });

  it("allows an authenticated request to a protected path", () => {
    expect(
      resolveMiddlewareResponse("/coworker-skills", "", true, requestUrl),
    ).toBeNull();
  });

  it("requires authentication to download the CSV template", () => {
    const decision = resolveMiddlewareResponse(
      "/templates/golden-dataset.csv",
      "",
      false,
      requestUrl,
    );
    expect(decision?.redirectTo).toContain("/signin");
    expect(decision?.redirectTo).toContain(
      `returnTo=${encodeURIComponent("/templates/golden-dataset.csv")}`,
    );
    expect(
      resolveMiddlewareResponse(
        "/templates/golden-dataset.csv",
        "",
        true,
        requestUrl,
      ),
    ).toBeNull();
  });

  it("requires authentication for the root path", () => {
    // BTGAI-2752: "/" was previously exempted from auth entirely.
    expect(
      resolveMiddlewareResponse("/", "", false, requestUrl),
    ).not.toBeNull();
    expect(resolveMiddlewareResponse("/", "", true, requestUrl)).toBeNull();
  });

  it("does not exempt a protected path merely because its raw string ends in a static-asset suffix", () => {
    // BTGAI-2752 / BTVULN-936: the original matcher excluded any raw path
    // string ending in .svg/.png/etc, so an encoded query separator
    // (%3F -> "?") let an attacker make a real API path satisfy that suffix
    // check while the decoded pathname it actually routes to is unaffected.
    // Next.js decodes the path before handing it to middleware, so
    // pathname here is the real, resolved route — never the raw string with
    // the trailing ".svg" — and must still require auth.
    const decision = resolveMiddlewareResponse(
      "/api/fastapi/langgraph/skills",
      "",
      false,
      requestUrl,
    );
    expect(decision).not.toBeNull();
    expect(decision?.redirectTo).toContain("/signin");
  });

  it("exempts genuine static assets by extension", () => {
    expect(
      resolveMiddlewareResponse("/logo.svg", "", false, requestUrl),
    ).toBeNull();
    expect(
      resolveMiddlewareResponse("/images/hero.png", "", false, requestUrl),
    ).toBeNull();
  });

  it("exempts Next.js's file-based metadata routes so /signin isn't missing its icon", () => {
    // app/icon.tsx serves at the extension-less path "/icon" — the
    // static-asset suffix regex never matches it, so it needs its own
    // allowlist entry or unauthenticated pages lose the favicon.
    for (const pathname of [
      "/icon",
      "/apple-icon",
      "/favicon.ico",
      "/manifest.webmanifest",
      "/opengraph-image",
      "/twitter-image",
      "/robots.txt",
      "/sitemap.xml",
    ]) {
      expect(
        resolveMiddlewareResponse(pathname, "", false, requestUrl),
      ).toBeNull();
    }
  });

  it("exempts _next/static and _next/image regardless of auth", () => {
    expect(
      resolveMiddlewareResponse(
        "/_next/static/chunks/main.js",
        "",
        false,
        requestUrl,
      ),
    ).toBeNull();
    expect(
      resolveMiddlewareResponse("/_next/image/foo.jpg", "", false, requestUrl),
    ).toBeNull();
  });

  it("exempts /api/auth and /signin without authentication", () => {
    expect(
      resolveMiddlewareResponse(
        "/api/auth/callback/okta",
        "",
        false,
        requestUrl,
      ),
    ).toBeNull();
    expect(
      resolveMiddlewareResponse("/signin", "", false, requestUrl),
    ).toBeNull();
  });

  it("requires auth for API proxy routes that are not explicitly public", () => {
    for (const pathname of [
      "/api/fastapi/skills",
      "/api/rbac/entities/skill/123/owners",
      "/api/studio/agents",
      "/api/collections",
      "/api/oap_mcp/tools",
    ]) {
      const decision = resolveMiddlewareResponse(
        pathname,
        "",
        false,
        requestUrl,
      );
      expect(decision).not.toBeNull();
    }
  });

  it("preserves the query string in returnTo", () => {
    const decision = resolveMiddlewareResponse(
      "/coworker-skills",
      "?tab=review",
      false,
      requestUrl,
    );
    expect(decision?.redirectTo).toContain(
      encodeURIComponent("/coworker-skills?tab=review"),
    );
  });
});
