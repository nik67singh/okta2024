import { NextRequest } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}
const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  const session = await auth();
  const body = await request.json();

  const headers: HeadersInit = { "Content-Type": "application/json" };
  const idToken = (session as any)?.idToken;
  if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

  const upstream = await fetch(
    `${FASTAPI_BASE_URL}/api/skills/${id}/convert-escalation-rules/stream`,
    { method: "POST", headers, body: JSON.stringify(body) },
  );

  return new Response(upstream.body, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "X-Accel-Buffering": "no",
    },
  });
}
