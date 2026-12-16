import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function GET(_request: NextRequest) {
  try {
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/eval/summary`, {
      method: "GET",
      headers,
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
    console.error("Error proxying eval summary request:", error);
    return NextResponse.json(
      { error: "Failed to fetch eval summary" },
      { status: 500 },
    );
  }
}
