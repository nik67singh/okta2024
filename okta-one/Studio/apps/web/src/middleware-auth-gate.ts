// Checked against request.nextUrl.pathname (Next.js's decoded, resolved path),
// never against a raw-string matcher — a suffix check on the undecoded path
// can be spoofed with an encoded query separator (e.g. "/api/foo%3F.svg"
// decodes to "/api/foo" with query ".svg", but a raw-string ".svg$" check
// still matches the encoded form and skips the middleware entirely).
// See BTGAI-2752.
const STATIC_ASSET_RE = /\.(?:svg|png|jpg|jpeg|gif|webp)$/;

// Next.js's file-based metadata route conventions (app/icon.tsx, etc.) serve
// at a fixed, extension-less path — the suffix regex above never matches
// them. These are exact, fixed route names (not attacker-influenced), so an
// exact-match allowlist is safe here where a suffix check would not be.
const METADATA_ROUTES = new Set([
  "/icon",
  "/apple-icon",
  "/favicon.ico",
  "/manifest.webmanifest",
  "/opengraph-image",
  "/twitter-image",
  "/robots.txt",
  "/sitemap.xml",
]);

const PUBLIC_PATHS = [
  "/api/auth",
  "/signin",
  ...(process.env.NODE_ENV !== "production" ? ["/e2e"] : []),
];

/**
 * Pure decision logic, kept free of `next/server`/`next-auth` imports so it
 * can be unit tested directly. `isAuthenticated` stands in for
 * `request.auth` being set.
 */
export function resolveMiddlewareResponse(
  pathname: string,
  search: string,
  isAuthenticated: boolean,
  requestUrl: string,
): { redirectTo: string } | null {
  const isStaticAsset =
    pathname.startsWith("/_next/static") ||
    pathname.startsWith("/_next/image") ||
    METADATA_ROUTES.has(pathname) ||
    STATIC_ASSET_RE.test(pathname);
  const isPublicPath = PUBLIC_PATHS.some((path) => pathname.startsWith(path));

  if (!isAuthenticated && !isStaticAsset && !isPublicPath) {
    const returnTo = pathname + search;
    const signInUrl = new URL("/signin", requestUrl);
    signInUrl.searchParams.set("returnTo", returnTo);
    return { redirectTo: signInUrl.toString() };
  }

  return null;
}
