import { NextRequest, NextResponse } from "next/server";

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
      "🔄 Proxying datatypemappings request to FastAPI...",
      "URL:",
      FASTAPI_BASE_URL,
    );

    const response = await fetch(`${FASTAPI_BASE_URL}/api/datatypemappings`, {
      method: "GET",
      headers: {
        "Content-Type": "application/json",
      },
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI datatypemappings request failed:",
        response.status,
        response.statusText,
      );
      return NextResponse.json(
        { error: `FastAPI request failed: ${response.statusText}` },
        { status: response.status },
      );
    }

    const data = await response.json();
    console.log("✅ Successfully proxied datatypemappings from FastAPI");

    return NextResponse.json(data);
  } catch (error) {
    console.error(
      "❌ Error proxying datatypemappings request to FastAPI:",
      error,
    );
    return NextResponse.json(
      { error: "Failed to connect to FastAPI backend" },
      { status: 500 },
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    console.log("🔄 Proxying POST datatypemappings request to FastAPI...");

    const response = await fetch(`${FASTAPI_BASE_URL}/api/datatypemappings`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI POST datatypemappings request failed:",
        response.status,
        response.statusText,
      );
      return NextResponse.json(
        { error: `FastAPI request failed: ${response.statusText}` },
        { status: response.status },
      );
    }

    const data = await response.json();
    console.log("✅ Successfully proxied POST datatypemappings to FastAPI");

    return NextResponse.json(data);
  } catch (error) {
    console.error(
      "❌ Error proxying POST datatypemappings request to FastAPI:",
      error,
    );
    return NextResponse.json(
      { error: "Failed to connect to FastAPI backend" },
      { status: 500 },
    );
  }
}
