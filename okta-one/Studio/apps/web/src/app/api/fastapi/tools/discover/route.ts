import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

const FASTAPI_BASE_URL =
  process.env.FASTAPI_BASE_URL || "http://localhost:8000";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/tools/discover`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      const errorText = await response.text();
      console.error(
        "❌ FastAPI discover tools failed:",
        response.status,
        errorText,
      );
      return NextResponse.json(
        { error: `Tool discovery failed: ${response.statusText}` },
        { status: response.status },
      );
    }

    const data = await response.json();
    console.log("✅ Successfully discovered tools from MCP server");
    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying discover tools request:", error);
    return NextResponse.json(
      { error: "Failed to discover tools" },
      { status: 500 },
    );
  }
}
