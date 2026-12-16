import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

const FASTAPI_BASE_URL =
  process.env.FASTAPI_BASE_URL || "http://localhost:8000";

export async function PUT(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  try {
    const body = await request.json();
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/tools/${id}`, {
      method: "PUT",
      headers,
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      const errorText = await response.text();
      console.error(
        "❌ FastAPI update tool failed:",
        response.status,
        errorText,
      );
      return NextResponse.json(
        { error: `Failed to update tool: ${response.statusText}` },
        { status: response.status },
      );
    }

    const data = await response.json();
    console.log("✅ Successfully updated tool ", id);
    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying update tool request:", error);
    return NextResponse.json(
      { error: "Failed to update tool" },
      { status: 500 },
    );
  }
}

export async function DELETE(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  try {
    const session = await auth();
    const headers: HeadersInit = { "Content-Type": "application/json" };
    const idToken = (session as any)?.idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;

    const response = await fetch(`${FASTAPI_BASE_URL}/api/tools/${id}`, {
      method: "DELETE",
      headers,
    });

    if (!response.ok) {
      const errorText = await response.text();
      console.error(
        "❌ FastAPI delete tool failed:",
        response.status,
        errorText,
      );
      return NextResponse.json(
        { error: `Failed to delete tool: ${response.statusText}` },
        { status: response.status },
      );
    }

    const data = await response.json();
    console.log("✅ Successfully deleted tool ", id);
    return NextResponse.json(data);
  } catch (error) {
    console.error("❌ Error proxying delete tool request:", error);
    return NextResponse.json(
      { error: "Failed to delete tool" },
      { status: 500 },
    );
  }
}
