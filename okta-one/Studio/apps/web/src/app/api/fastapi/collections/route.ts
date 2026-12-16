import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

// Use centralized API configuration that handles Docker Compose networking
function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function GET() {
  try {
    console.log(
      "🔄 Proxying collections request to FastAPI...",
      "URL:",
      FASTAPI_BASE_URL,
    );

    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/collections`, {
      method: "GET",
      headers,
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI collections request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }

    const data = await response.json();
    console.log(
      "✅ Successfully fetched collections from FastAPI:",
      data.length || 0,
      "collections",
    );

    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying collections request:", error);
    return NextResponse.json(
      { error: "Failed to fetch collections from FastAPI backend" },
      { status: 500 },
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    console.log("🔄 Proxying create collection request to FastAPI...");

    const body = await request.json();
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/collections`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI create collection request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }

    const data = await response.json();
    console.log("✅ Successfully created collection via FastAPI:", data);

    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying create collection request:", error);
    return NextResponse.json(
      { error: "Failed to create collection via FastAPI backend" },
      { status: 500 },
    );
  }
}
