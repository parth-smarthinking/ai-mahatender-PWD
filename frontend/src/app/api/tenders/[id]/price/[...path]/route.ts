/*
  /api/tenders/{id}/price/...: the browser's way to the price evaluation endpoints, with the
  login added (the token is an httpOnly cookie only the server can read). FastAPI checks the
  role, the rules and audits; this only forwards. Nothing is stored here.

    POST   bids/{bidId}/boq   upload a bidder's priced BOQ (form field "file")
    DELETE bids/{bidId}/boq   remove it
    POST   rank               rank the bids
    POST   reopen             undo the ranking ({reason})
    POST   comparative        the comparative statement (.xlsx), downloaded
*/

import { ApiError, apiRaw } from "@/lib/api";
import { getFreshToken } from "@/lib/auth";
import { isUuid } from "@/lib/tenders-api";

type Ctx = RouteContext<"/api/tenders/[id]/price/[...path]">;

function allowed(method: string, path: string[]): boolean {
  if (path.length === 3 && path[0] === "bids" && isUuid(path[1]) && path[2] === "boq") {
    return method === "POST" || method === "DELETE";
  }
  return method === "POST" && path.length === 1 && ["rank", "reopen", "comparative"].includes(path[0]);
}

async function forward(request: Request, ctx: Ctx): Promise<Response> {
  const { id, path } = await ctx.params;
  if (!(await getFreshToken())) return Response.json({ detail: "Not signed in" }, { status: 401 });
  if (!isUuid(id) || !allowed(request.method, path)) return Response.json({ detail: "Not found" }, { status: 404 });

  let body: BodyInit | undefined;
  const headers: Record<string, string> = {};
  if (request.method === "POST") {
    if ((request.headers.get("content-type") ?? "").startsWith("multipart/form-data")) {
      const file = (await request.formData()).get("file");
      if (!(file instanceof File)) return Response.json({ detail: "Choose a file" }, { status: 400 });
      const form = new FormData();
      form.append("file", file, file.name);
      body = form;
    } else {
      headers["Content-Type"] = "application/json";
      body = (await request.text()) || "{}";
    }
  }

  const token = await getFreshToken(); // asked again: a slow upload can outlast the token
  try {
    const res = await apiRaw(`/tenders/${id}/price/${path.join("/")}`, {
      token,
      method: request.method,
      headers,
      body,
    });
    const out = new Headers({ "Cache-Control": "private, no-store" });
    for (const h of ["content-type", "content-length", "content-disposition", "x-content-type-options"]) {
      const v = res.headers.get(h);
      if (v) out.set(h, v);
    }
    // Success, or FastAPI's own message (e.g. "No rate for item(s) 1.03"), passed straight back
    return new Response(res.body, { status: res.status, headers: out });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: "Backend not reachable" }, { status: 502 });
    throw err;
  }
}

export const POST = forward;
export const DELETE = forward;
