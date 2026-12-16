import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { auth } from "@/lib/auth";
import { resolveMiddlewareResponse } from "./middleware-auth-gate";

export default auth((request: NextRequest & { auth?: unknown }) => {
  const { pathname, search } = request.nextUrl;
  const decision = resolveMiddlewareResponse(
    pathname,
    search,
    Boolean(request.auth),
    request.url,
  );

  if (decision) {
    return NextResponse.redirect(decision.redirectTo);
  }

  return NextResponse.next();
});

// Deliberately broad — matches every request, including "/". The asset and
// public-path exemptions are enforced above against the decoded pathname,
// not here, so an encoded suffix can no longer skip the middleware entirely.
export const config = {
  matcher: "/:path*",
};
