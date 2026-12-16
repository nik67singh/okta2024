/**
 * POST /api/fastapi/api/eval/feedback/parse
 *
 * Shape-only route: the caller posts a raw feedback query payload here for user_email
 * redaction and reshaping, so that decision stays in Python instead of being
 * reimplemented in TypeScript.
 *
 * Only Studio's own id_token is forwarded — this route makes no okta-one call, so it must
 * not carry a bff_access_token. See eval_routes.py::parse_feedback_query.
 */
import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";
import { API_ENDPOINTS } from "@/lib/api-config";

export async function POST(request: NextRequest) {
  try {
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(API_ENDPOINTS.evalFeedbackParse, {
      method: "POST",
      headers,
      body: JSON.stringify(await request.json()),
    });

    if (!response.ok) {
      const text = await response.text();
      let payload: unknown = { error: text || response.statusText };
      try {
        payload = text ? JSON.parse(text) : payload;
      } catch {
        // Keep plain-text upstream failures readable.
      }

      return NextResponse.json(payload, { status: response.status });
    }
    return NextResponse.json(await response.json());
  } catch (error) {
    console.error("Error proxying eval feedback parse request:", error);
    return NextResponse.json(
      { error: "Failed to parse feedback query" },
      { status: 500 },
    );
  }
}
