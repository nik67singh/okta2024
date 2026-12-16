import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}
const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function DELETE(
  request: NextRequest,
  { params }: { params: Promise<{ id: string; tool_id: string }> },
) {
  try {
    const { id, tool_id } = await params;
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }
    const response = await fetch(
      `${FASTAPI_BASE_URL}/api/skills/${id}/tools/${tool_id}`,
      { method: "DELETE", headers },
    );
    if (!response.ok) throw new Error(`FastAPI failed: ${response.status}`);
    return NextResponse.json(await response.json());
  } catch (__error) {
    return NextResponse.json(
      { error: "Failed to remove tool from skill" },
      { status: 500 },
    );
  }
}
