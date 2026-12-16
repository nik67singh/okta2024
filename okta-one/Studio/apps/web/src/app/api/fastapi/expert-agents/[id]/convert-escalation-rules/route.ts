import { NextRequest, NextResponse } from "next/server";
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
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    const { id } = await params;
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }
    const body = await request.text();
    const response = await fetch(
      `${FASTAPI_BASE_URL}/api/skills/${id}/convert-escalation-rules`,
      { method: "POST", headers, body },
    );
    if (!response.ok) {
      const detail = await response.text().catch(() => "Unknown error");
      return NextResponse.json({ error: detail }, { status: response.status });
    }
    return NextResponse.json(await response.json());
  } catch (__error) {
    return NextResponse.json(
      { error: "Failed to convert escalation rules" },
      { status: 500 },
    );
  }
}
