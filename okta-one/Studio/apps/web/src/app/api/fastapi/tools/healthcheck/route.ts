import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

const FASTAPI_BASE_URL =
  process.env.FASTAPI_BASE_URL || "http://localhost:8000";

export async function GET(request: NextRequest) {
  const mcpUrl = request.nextUrl.searchParams.get("mcp_url");
  if (!mcpUrl) {
    return NextResponse.json(
      { error: "mcp_url query parameter is required" },
      { status: 400 },
    );
  }

  try {
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const upstream = `${FASTAPI_BASE_URL}/api/tools/healthcheck?mcp_url=${encodeURIComponent(mcpUrl)}`;
    const response = await fetch(upstream, {
      method: "GET",
      headers,
    });

    const data = await response.json();
    return NextResponse.json(data, {
      status: response.ok ? 200 : response.status,
    });
  } catch (error) {
    console.error("❌ Error proxying healthcheck request:", error);
    return NextResponse.json(
      { error: "Failed to perform health check", healthy: false },
      { status: 500 },
    );
  }
}
