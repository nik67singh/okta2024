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

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 60_000);

    const response = await fetch(
      `${FASTAPI_BASE_URL}/api/skills/check-collisions`,
      {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal: controller.signal,
      },
    );

    clearTimeout(timeout);

    if (!response.ok) {
      const errorText = await response.text();
      console.error("Collision check failed:", errorText);
      return NextResponse.json(
        { error: "Failed to check collisions" },
        { status: response.status },
      );
    }

    return NextResponse.json(await response.json());
  } catch (error) {
    console.error("Error checking collisions:", error);
    return NextResponse.json(
      { error: "Failed to check collisions" },
      { status: 500 },
    );
  }
}
