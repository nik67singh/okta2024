import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function POST(request: NextRequest) {
  try {
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const body = await request.json();
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }

    // The routing eval's background job calls the Okta One BFF for every
    // chat turn it runs, and needs the caller's own okta-one session for
    // that — a Studio-issued token (id_token or access_token) never works:
    // the BFF's bearer adapter pins `cid` to its own client_id and rejects
    // Studio's tokens outright. Relay the okta1_session cookie instead, the
    // same credential apps/web/src/app/api/okta-one/[...path]/route.ts uses —
    // it's sent to this route automatically because okta-one scopes it to
    // Domain=one.<env>.atko.ai, which covers Studio's own host too.
    const oktaOneSession = request.cookies.get("okta1_session")?.value;
    if (oktaOneSession) headers["Cookie"] = `okta1_session=${oktaOneSession}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/eval/run-routing`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      const err = await response
        .json()
        .catch(() => ({ detail: "Eval run failed" }));
      return NextResponse.json(
        { error: err.detail || "Eval run failed" },
        { status: response.status },
      );
    }

    return NextResponse.json(await response.json());
  } catch (error) {
    console.error("Error proxying eval run-routing request:", error);
    return NextResponse.json(
      { error: "Failed to start routing evaluation" },
      { status: 500 },
    );
  }
}
