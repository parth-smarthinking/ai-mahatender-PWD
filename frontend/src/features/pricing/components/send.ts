/** Calls one of our /api routes; returns null when it worked, else a message for the officer
 *  (the backend's own message when it gave one). */
export async function send(url: string, init: RequestInit, failed: string): Promise<string | null> {
  try {
    const res = await fetch(url, init);
    if (res.ok) return null;
    const data = (await res.json().catch(() => ({}))) as { detail?: unknown };
    return typeof data.detail === "string" ? `${failed} ${data.detail}` : failed;
  } catch {
    return failed;
  }
}
