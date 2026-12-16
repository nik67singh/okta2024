import { NextResponse } from "next/server";

const FASTAPI_BASE_URL = "http://localhost:8000";

export async function GET() {
  try {
    console.log("🩺 Health check: Testing FastAPI connection...");

    // Try to connect to FastAPI health endpoint
    const response = await fetch(`${FASTAPI_BASE_URL}/health`, {
      method: "GET",
      signal: AbortSignal.timeout(5000), // 5 second timeout
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI health check failed:",
        response.status,
        response.statusText,
      );
      return NextResponse.json(
        {
          status: "error",
          fastapi_reachable: false,
          fastapi_status: response.status,
          fastapi_error: response.statusText,
          container_info: {
            hostname: process.env.HOSTNAME || "unknown",
            node_env: process.env.NODE_ENV || "unknown",
          },
        },
        { status: 500 },
      );
    }

    const data = await response.text();
    console.log("✅ FastAPI health check passed");

    return NextResponse.json({
      status: "ok",
      fastapi_reachable: true,
      fastapi_response: data,
      container_info: {
        hostname: process.env.HOSTNAME || "unknown",
        node_env: process.env.NODE_ENV || "unknown",
      },
    });
  } catch (error) {
    console.error("❌ Health check error:", error);
    return NextResponse.json(
      {
        status: "error",
        fastapi_reachable: false,
        error: error instanceof Error ? error.message : "Unknown error",
        container_info: {
          hostname: process.env.HOSTNAME || "unknown",
          node_env: process.env.NODE_ENV || "unknown",
        },
      },
      { status: 500 },
    );
  }
}
