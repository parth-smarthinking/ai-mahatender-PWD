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

/** Saves a file the browser received, under the name the backend gave it. */
export function save(file: Blob, disposition: string | null, fallback: string) {
  const match = disposition?.match(/filename\*=UTF-8''([^;]+)/);
  const name = match ? decodeURIComponent(match[1]) : fallback;
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
