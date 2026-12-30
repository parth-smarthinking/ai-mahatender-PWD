import "server-only";

import { ApiError, apiRaw } from "./api";
import { getFreshToken } from "./auth";
import { isUuid } from "./tenders-api";

/** A GET of the backend passed on as JSON to a component in the browser, with the user's token. */
export async function forwardJson(path: string, ids: string[]): Promise<Response> {
  const token = await getFreshToken();
  if (!token) return Response.json({ detail: "Not signed in" }, { status: 401 });
  if (!ids.every(isUuid)) return Response.json({ detail: "Not found" }, { status: 404 });
  try {
    const res = await apiRaw(path, { token });
    return new Response(res.body, {
      status: res.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "private, no-store" },
    });
  } catch (err) {
    if (err instanceof ApiError) return Response.json({ detail: err.detail }, { status: 502 });
    throw err;
  }
}
