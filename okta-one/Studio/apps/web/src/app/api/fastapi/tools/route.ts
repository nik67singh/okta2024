import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

// Use centralized API configuration that handles Docker Compose networking
const FASTAPI_BASE_URL =
  process.env.FASTAPI_BASE_URL || "http://localhost:8000";

export async function GET() {
  try {
    const fullUrl = `${FASTAPI_BASE_URL}/api/tools`;
    console.log("🔄 Proxying tools request to FastAPI...");
    console.log("  FASTAPI_BASE_URL:", FASTAPI_BASE_URL);
    console.log("  Full URL:", fullUrl);

    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(fullUrl, {
      method: "GET",
      headers,
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI tools request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }

    const data = await response.json();
    console.log(
      "✅ Successfully fetched tools from FastAPI:",
      data.length || 0,
      "tools",
    );

    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying tools request:", error);
    return NextResponse.json(
      { error: "Failed to fetch tools from FastAPI backend" },
      { status: 500 },
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/tools`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      const errorText = await response.text();
      console.error(
        "❌ FastAPI create tool failed:",
        response.status,
        errorText,
      );
      return NextResponse.json(
        { error: `Failed to create tool: ${response.statusText}` },
        { status: response.status },
      );
    }

    const data = await response.json();
    console.log("✅ Successfully created tool in FastAPI");
    return NextResponse.json(data, { status: 201 });
  } catch (error) {
    console.error("❌ Error proxying create tool request:", error);
    return NextResponse.json(
      { error: "Failed to create tool" },
      { status: 500 },
    );
  }
}
