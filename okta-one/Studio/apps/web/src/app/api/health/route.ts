import { NextResponse } from "next/server";

export async function GET() {
  try {
    // Basic health check - verify app is running
    const healthData = {
      status: "healthy",
      timestamp: new Date().toISOString(),
      version: process.env.npm_package_version || "unknown",
      environment: process.env.NODE_ENV || "unknown",
      uptime: process.uptime(),
      memory: process.memoryUsage(),
      pid: process.pid,
    };

    return NextResponse.json(healthData, { status: 200 });
  } catch (error) {
    console.error("Health check failed:", error);
    return NextResponse.json(
      {
        status: "unhealthy",
        timestamp: new Date().toISOString(),
        error: String(error),
      },
      { status: 500 },
    );
  }
}
