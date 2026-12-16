import { NextRequest } from "next/server";
import { passthroughQuery, proxyRag, readJson } from "../_proxy";

export async function GET(request: NextRequest) {
  return proxyRag("/collections", {
    query: passthroughQuery(request),
  });
}

export async function POST(request: NextRequest) {
  return proxyRag("/collections", {
    method: "POST",
    body: await readJson(request),
  });
}
