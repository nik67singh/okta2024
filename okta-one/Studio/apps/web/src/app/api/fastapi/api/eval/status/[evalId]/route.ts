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
  { params }: { params: Promise<{ evalId: string }> },
) {
  try {
    const { evalId } = await params;
    const session = await auth();
    const headers: HeadersInit = {};
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }

    const response = await fetch(
      `${FASTAPI_BASE_URL}/api/eval/status/${evalId}`,
      { headers },
    );

    if (!response.ok) {
      const err = await response
        .json()
        .catch(() => ({ detail: "Failed to get eval status" }));
      return NextResponse.json(
        { error: err.detail || "Failed to get eval status" },
        { status: response.status },
      );
    }

    return NextResponse.json(await response.json());
  } catch (error) {
    console.error("Error proxying eval status request:", error);
    return NextResponse.json(
      { error: "Failed to get eval status" },
      { status: 500 },
    );
  }
}
