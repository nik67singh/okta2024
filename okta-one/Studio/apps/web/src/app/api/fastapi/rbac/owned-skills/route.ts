import { NextResponse } from "next/server";
import { auth } from "@/lib/auth";

const FASTAPI_BASE_URL =
  process.env.FASTAPI_BASE_URL || "http://localhost:8000";
const UPSTREAM_PATH = "/api/rbac/owned-skills";

export async function GET() {
  const upstreamUrl = `${FASTAPI_BASE_URL}${UPSTREAM_PATH}`;

  try {
    const session = await auth();
    const idToken = (session as any)?.idToken;
    const headers: HeadersInit = {
      Accept: "application/json",
      ...(idToken ? { Authorization: `Bearer ${idToken}` } : {}),
    };

    const response = await fetch(upstreamUrl, {
      method: "GET",
      headers,
      cache: "no-store",
    });
    const payload = await response.json().catch(() => ({
      error: response.statusText,
    }));

    return NextResponse.json(payload, { status: response.status });
  } catch (error) {
    console.error("[RBAC proxy] owned-skills request failed", {
      upstreamUrl,
      error: error instanceof Error ? error.message : String(error),
    });

    return NextResponse.json(
      { error: "Failed to fetch owned skills from FastAPI backend" },
      { status: 500 },
    );
  }
}
