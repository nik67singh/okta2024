import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function GET(request: NextRequest) {
  try {
    console.log(
      "🔄 Proxying skills request to FastAPI...",
      "URL:",
      FASTAPI_BASE_URL,
    );
    const session = await auth();

    const headers: HeadersInit = {
      "Content-Type": "application/json",
    };

    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) {
        headers["Authorization"] = `Bearer ${idToken}`;
      }
    }

    const response = await fetch(`${FASTAPI_BASE_URL}/api/skills`, {
      method: "GET",
      headers,
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI skills request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }
    const data = await response.json();
    console.log(
      "✅ Successfully fetched ",
      data.length,
      " skills from FastAPI",
    );

    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying skills request:", error);
    return NextResponse.json(
      { error: "Failed to fetch skills from FastAPI backend" },
      { status: 500 },
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const session = await auth();
    const body = await request.json();

    const headers: HeadersInit = { "Content-Type": "application/json" };
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }

    const response = await fetch(`${FASTAPI_BASE_URL}/api/skills`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });

    const responseText = await response.text();
    let responseBody: unknown;
    if (!responseText) {
      responseBody = response.ok ? {} : { error: response.statusText };
    } else {
      try {
        responseBody = JSON.parse(responseText);
      } catch {
        responseBody = { error: responseText };
      }
    }

    if (!response.ok) {
      console.error("❌ FastAPI skill create failed:", {
        status: response.status,
        body: responseBody,
      });
      return NextResponse.json(responseBody, { status: response.status });
    }

    return NextResponse.json(responseBody, { status: 201 });
  } catch (error) {
    console.error("❌ Error creating skill:", error);
    return NextResponse.json(
      {
        error:
          error instanceof Error ? error.message : "Failed to create skill",
      },
      { status: 500 },
    );
  }
}
