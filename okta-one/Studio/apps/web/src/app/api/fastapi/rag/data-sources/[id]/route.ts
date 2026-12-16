import { NextRequest } from "next/server";
import { proxyRag, readJson } from "../../_proxy";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(request: NextRequest, ctx: Ctx) {
  const { id } = await ctx.params;
  return proxyRag(`/data-sources/${id}`, {});
}

export async function PATCH(request: NextRequest, ctx: Ctx) {
  const { id } = await ctx.params;
  return proxyRag(`/data-sources/${id}`, {
    method: "PATCH",
    body: await readJson(request),
  });
}

export async function DELETE(request: NextRequest, ctx: Ctx) {
  const { id } = await ctx.params;
  return proxyRag(`/data-sources/${id}`, { method: "DELETE" });
}
