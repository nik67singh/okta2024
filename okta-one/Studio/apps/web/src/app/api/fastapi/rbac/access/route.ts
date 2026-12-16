import { NextResponse } from "next/server";
import { auth } from "@/lib/auth";

const FASTAPI_BASE_URL =
  process.env.FASTAPI_BASE_URL || "http://localhost:8000";
const UPSTREAM_PATH = "/api/rbac/access";

export async function GET() {
  const startedAt = Date.now();
  const upstreamUrl = `${FASTAPI_BASE_URL}${UPSTREAM_PATH}`;

  console.info("[RBAC proxy] request started", { upstreamUrl });

  try {
    const session = await auth();
    const idToken = (session as any)?.idToken;
    const headers: HeadersInit = {
      Accept: "application/json",
      ...(idToken ? { Authorization: `Bearer ${idToken}` } : {}),
    };

    console.info("[RBAC proxy] session resolved", {
      hasSession: Boolean(session),
      hasIdToken: Boolean(idToken),
    });

    const response = await fetch(upstreamUrl, {
      method: "GET",
      headers,
      cache: "no-store",
    });
    const payload = await response.json().catch(() => ({
      error: response.statusText,
    }));

    console.info("[RBAC proxy] upstream response", {
      status: response.status,
      ok: response.ok,
      durationMs: Date.now() - startedAt,
    });

    return NextResponse.json(payload, { status: response.status });
  } catch (error) {
    console.error("[RBAC proxy] request failed", {
      upstreamUrl,
      durationMs: Date.now() - startedAt,
      error: error instanceof Error ? error.message : String(error),
    });

    return NextResponse.json(
      { error: "Failed to fetch RBAC access from FastAPI backend" },
      { status: 500 },
    );
  }
}
