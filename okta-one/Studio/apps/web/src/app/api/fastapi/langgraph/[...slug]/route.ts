import { NextRequest } from "next/server";
import { auth } from "@/lib/auth";
import { safeJoinProxyPath } from "@/lib/proxy-path";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

const FASTAPI_BASE_URL = getFastApiBaseUrl();

async function proxyToFastApi(
  request: NextRequest,
  params: { slug: string[] },
) {
  const slug = safeJoinProxyPath(params.slug);
  if (slug === null) {
    return new Response("Not found", { status: 404 });
  }
  const targetUrl = `${FASTAPI_BASE_URL}/api/langgraph/${slug}`;

  const session = await auth();
  const accessToken = (session as any)?.accessToken;

  // The upstream FastAPI backend is trusted to reject an unauthenticated
  // request on its own, but this proxy must not forward one without at
  // least confirming a session exists first — see BTGAI-2751.
  if (!accessToken) {
    return new Response("Unauthorized", { status: 401 });
  }

  const headers: Record<string, string> = {
    Authorization: `Bearer ${accessToken}`,
  };

  const deploymentId = request.headers.get("x-deployment-id");
  if (deploymentId) {
    headers["x-deployment-id"] = deploymentId;
  }

  const contentType = request.headers.get("content-type");
  if (contentType) {
    headers["Content-Type"] = contentType;
  }

  headers["Accept"] = "application/json, text/event-stream";

  const method = request.method;
  let body: BodyInit | null = null;
  if (method !== "GET" && method !== "HEAD") {
    body = await request.arrayBuffer();
  }

  const upstream = await fetch(targetUrl, {
    method,
    headers,
    body,
    // @ts-expect-error -- Node fetch supports duplex for streaming
    duplex: "half",
  });

  const responseHeaders = new Headers();
  const upstreamContentType =
    upstream.headers.get("content-type") || "application/json";
  responseHeaders.set("Content-Type", upstreamContentType);

  if (upstreamContentType.includes("text/event-stream")) {
    responseHeaders.set("Cache-Control", "no-cache");
    responseHeaders.set("Connection", "keep-alive");
    responseHeaders.set("X-Accel-Buffering", "no");
  }

  return new Response(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ slug: string[] }> },
) {
  return proxyToFastApi(request, await params);
}

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ slug: string[] }> },
) {
  return proxyToFastApi(request, await params);
}

export async function PUT(
  request: NextRequest,
  { params }: { params: Promise<{ slug: string[] }> },
) {
  return proxyToFastApi(request, await params);
}

export async function PATCH(
  request: NextRequest,
  { params }: { params: Promise<{ slug: string[] }> },
) {
  return proxyToFastApi(request, await params);
}

export async function DELETE(
  request: NextRequest,
  { params }: { params: Promise<{ slug: string[] }> },
) {
  return proxyToFastApi(request, await params);
}
