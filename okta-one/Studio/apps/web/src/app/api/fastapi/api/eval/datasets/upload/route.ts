import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

const FASTAPI_BASE_URL = getFastApiBaseUrl();

export async function POST(request: NextRequest) {
  try {
    const session = await auth();
    const headers: HeadersInit = {};
    if (session?.user) {
      const idToken = (session as any).idToken;
      if (idToken) headers["Authorization"] = `Bearer ${idToken}`;
    }

    // Forward the multipart form data as-is to FastAPI
    const formData = await request.formData();
    const body = new FormData();
    formData.forEach((value, key) => {
      body.append(key, value);
    });

    const response = await fetch(
      `${FASTAPI_BASE_URL}/api/eval/datasets/upload`,
      { method: "POST", headers, body },
    );

    if (!response.ok) {
      const err = await response
        .json()
        .catch(() => ({ detail: "Upload failed" }));
      return NextResponse.json(
        { error: err.detail || "Upload failed" },
        { status: response.status },
      );
    }
    return NextResponse.json(await response.json());
  } catch (error) {
    console.error("Error proxying eval upload request:", error);
    return NextResponse.json(
      { error: "Failed to upload dataset" },
      { status: 500 },
    );
  }
}
