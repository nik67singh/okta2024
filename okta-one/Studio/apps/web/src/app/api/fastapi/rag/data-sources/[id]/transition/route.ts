import { NextRequest } from "next/server";
import { proxyRag, readJson } from "../../../_proxy";

type Ctx = { params: Promise<{ id: string }> };

export async function POST(request: NextRequest, ctx: Ctx) {
  const { id } = await ctx.params;
  return proxyRag(`/data-sources/${id}/transition`, {
    method: "POST",
    body: await readJson(request),
  });
}
