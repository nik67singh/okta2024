import { NextResponse } from "next/server";
import { auth } from "@/lib/auth";
import { pendoVisitorId } from "@/lib/pendo-visitor-id";

/**
 * The signed-in user's Pendo visitor id and Okta profile attributes. The attributes are
 * read from the session (captured from the Okta token at sign-in) and passed through as-is. PENDO_VISITOR_HMAC_KEY comes from the web
 * service's Secrets Manager blob and must stay the same across deploys, or every visitor
 * gets a new id. Unset key → 503, and the client leaves Pendo off.
 */
export async function GET() {
  const key = process.env.PENDO_VISITOR_HMAC_KEY;
  if (!key) {
    return NextResponse.json(
      { error: "Pendo is not configured" },
      { status: 503 },
    );
  }

  const session = await auth();
  const email = session?.user?.email;
  if (!email) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  return NextResponse.json(
    {
      visitorId: pendoVisitorId(email, key),
      profileAttributes: session.profileAttributes ?? {},
    },
    { headers: { "Cache-Control": "no-store" } },
  );
}
