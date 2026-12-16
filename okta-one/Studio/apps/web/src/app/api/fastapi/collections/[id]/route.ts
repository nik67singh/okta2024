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

interface RouteParams {
  params: Promise<{
    id: string;
  }>;
}

export async function GET(_request: NextRequest, { params }: RouteParams) {
  try {
    const { id } = await params;
    console.log("🔄 Proxying get collection request to FastAPI...", "ID:", id);

    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/collections/${id}`, {
      method: "GET",
      headers,
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI get collection request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }

    const data = await response.json();
    console.log("✅ Successfully fetched collection from FastAPI:", data);

    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying get collection request:", error);
    return NextResponse.json(
      { error: "Failed to fetch collection from FastAPI backend" },
      { status: 500 },
    );
  }
}

export async function PATCH(request: NextRequest, { params }: RouteParams) {
  try {
    const { id } = await params;
    console.log(
      "🔄 Proxying update collection request to FastAPI...",
      "ID:",
      id,
    );

    const body = await request.json();
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/collections/${id}`, {
      method: "PATCH",
      headers,
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI update collection request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }

    const data = await response.json();
    console.log("✅ Successfully updated collection via FastAPI:", data);

    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying update collection request:", error);
    return NextResponse.json(
      { error: "Failed to update collection via FastAPI backend" },
      { status: 500 },
    );
  }
}

export async function DELETE(_request: NextRequest, { params }: RouteParams) {
  try {
    const { id } = await params;
    console.log(
      "🔄 Proxying delete collection request to FastAPI...",
      "ID:",
      id,
    );

    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/collections/${id}`, {
      method: "DELETE",
      headers,
    });

    if (!response.ok) {
      console.error(
        "❌ FastAPI delete collection request failed:",
        response.status,
        response.statusText,
      );
      throw new Error(
        `FastAPI request failed: ${response.status} ${response.statusText}`,
      );
    }

    console.log("✅ Successfully deleted collection via FastAPI");

    return NextResponse.json({ success: true });
  } catch (error) {
    console.error("❌ Error proxying delete collection request:", error);
    return NextResponse.json(
      { error: "Failed to delete collection via FastAPI backend" },
      { status: 500 },
    );
  }
}
