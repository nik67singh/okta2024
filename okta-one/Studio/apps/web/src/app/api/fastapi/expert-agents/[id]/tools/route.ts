import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}
const FASTAPI_BASE_URL = getFastApiBaseUrl();

async function makeHeaders(session: any): Promise<HeadersInit> {
  const headers: HeadersInit = { "Content-Type": "application/json" };
  if (session?.user) {
    const idToken = (session as any).idToken;
    if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
  }
  return headers;
}

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    const { id } = await params;
    const session = await auth();
    const headers = await makeHeaders(session);
    const response = await fetch(`${FASTAPI_BASE_URL}/api/skills/${id}/tools`, {
      headers,
    });
    if (!response.ok) throw new Error(`FastAPI failed: ${response.status}`);
    return NextResponse.json(await response.json());
  } catch (__error) {
    return NextResponse.json(
      { error: "Failed to fetch skill tools" },
      { status: 500 },
    );
  }
}

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    const { id } = await params;
    const session = await auth();
    const headers = await makeHeaders(session);
    const body = await request.json();
    const response = await fetch(`${FASTAPI_BASE_URL}/api/skills/${id}/tools`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });
    if (!response.ok) throw new Error(`FastAPI failed: ${response.status}`);
    return NextResponse.json(await response.json(), { status: 201 });
  } catch (__error) {
    return NextResponse.json(
      { error: "Failed to add tool to skill" },
      { status: 500 },
    );
  }
}
