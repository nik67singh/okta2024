import { NextRequest } from "next/server";
import { passthroughQuery, proxyRag } from "../_proxy";

export async function GET(request: NextRequest) {
  return proxyRag("/connectors", {
    query: passthroughQuery(request),
  });
}
