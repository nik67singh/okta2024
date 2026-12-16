import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}
const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function POST(request: NextRequest) {
  try {
    const session = await auth();
    const body = await request.json();

    const headers: HeadersInit = { "Content-Type": "application/json" };
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }

    const response = await fetch(
      `${FASTAPI_BASE_URL}/api/skills/generate-prompt`,
      {
        method: "POST",
        headers,
        body: JSON.stringify(body),
      },
    );

    if (!response.ok) {
      return NextResponse.json(
        { error: "Failed to generate prompt" },
        { status: response.status },
      );
    }
    return NextResponse.json(await response.json());
  } catch (__error) {
    return NextResponse.json(
      { error: "Failed to generate skill prompt" },
      { status: 500 },
    );
  }
}
