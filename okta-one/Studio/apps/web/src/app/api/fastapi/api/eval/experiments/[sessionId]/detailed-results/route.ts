import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ sessionId: string }> },
) {
  try {
    const { sessionId } = await params;
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }

    const response = await fetch(
      `${FASTAPI_BASE_URL}/api/eval/experiments/${encodeURIComponent(sessionId)}/detailed-results${request.nextUrl.search}`,
      { method: "GET", headers },
    );

    if (!response.ok) {
      throw new Error(`FastAPI request failed: ${response.status}`);
    }
    return NextResponse.json(await response.json());
  } catch (error) {
    console.error("Error proxying eval detailed results request:", error);
    return NextResponse.json(
      { error: "Failed to fetch detailed experiment results" },
      { status: 500 },
    );
  }
}
