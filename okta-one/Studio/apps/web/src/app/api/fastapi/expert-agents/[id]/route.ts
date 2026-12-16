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

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    const { id } = await params;
    console.log("🔄 Proxying get skill request to FastAPI...", "Skill ID:", id);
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

    const response = await fetch(`${FASTAPI_BASE_URL}/api/skills/${id}`, {
      method: "GET",
      headers,
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI get skill request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }
    const data = await response.json();
    console.log("✅ Successfully fetched skill ", id, " from FastAPI");

    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying get skill request:", error);
    return NextResponse.json(
      { error: "Failed to fetch skill from FastAPI backend" },
      { status: 500 },
    );
  }
}

export async function PUT(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    const { id } = await params;
    console.log(
      "🔄 Proxying update skill request to FastAPI...",
      "Skill ID:",
      id,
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
    } else {
      throw new Error("Unauthorized: No user session found");
    }
    const body = await request.json();

    // Forward the full payload to FastAPI — the backend's UpdateSkillRequest
    // expects fields like skill_name, skill_description, system_prompt_content, etc.
    const response = await fetch(`${FASTAPI_BASE_URL}/api/skills/${id}`, {
      method: "PUT",
      headers,
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI update skill request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }
    const data = await response.json();
    console.log(
      "✅ Successfully updated skill with ID ",
      data.id,
      " in FastAPI",
    );

    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    console.error("❌ Error proxying update skill request:", error);
    return NextResponse.json(
      { error: "Failed to update skill in FastAPI backend" },
      { status: 500 },
    );
  }
}

export async function DELETE(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    const { id } = await params;
    console.log(
      "🔄 Proxying delete skill request to FastAPI...",
      "Skill ID:",
      id,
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

    const response = await fetch(`${FASTAPI_BASE_URL}/api/skills/${id}`, {
      method: "DELETE",
      headers,
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI delete skill request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }
    console.log("✅ Successfully deleted skill with ID ", id, " from FastAPI");

    return NextResponse.json(
      { message: "Skill deleted successfully" },
      { status: 200 },
    );
  } catch (error) {
    console.error("❌ Error proxying delete skill request:", error);
    return NextResponse.json(
      { error: "Failed to delete skill in FastAPI backend" },
      { status: 500 },
    );
  }
}
