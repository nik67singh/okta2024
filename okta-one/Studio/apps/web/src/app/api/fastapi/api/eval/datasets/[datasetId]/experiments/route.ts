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
  { params }: { params: Promise<{ datasetId: string }> },
) {
  try {
    const { datasetId } = await params;
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }

    const url = new URL(request.url);
    const limit = url.searchParams.get("limit") || "20";

    const response = await fetch(
      `${FASTAPI_BASE_URL}/api/eval/datasets/${datasetId}/experiments?limit=${limit}`,
      { method: "GET", headers },
    );

    if (!response.ok) {
      throw new Error(`FastAPI request failed: ${response.status}`);
    }
    return NextResponse.json(await response.json());
  } catch (error) {
    console.error("Error proxying eval experiments request:", error);
    return NextResponse.json(
      { error: "Failed to fetch experiments" },
      { status: 500 },
    );
  }
}
