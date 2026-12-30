/*
  Staying signed in: the access token works for some minutes and is renewed with the refresh
  token, which works once and is replaced each time. Both are in httpOnly cookies.

  Used by proxy.ts (pages and Server Actions, before they run: a page can't set cookies while
  it renders) and by lib/auth.ts (route handlers). No "server-only" here, or proxy.ts could not
  import it; nothing in it may be used in the browser.
*/

// No NEXT_PUBLIC_ prefix, so this value never reaches the browser.
export const API_BASE_URL = process.env.API_BASE_URL ?? "http://localhost:8000";

export const TOKEN_COOKIE = "mt_token";
export const REFRESH_COOKIE = "mt_refresh";
/** The page a request is for, set by proxy.ts, so that sign-in can lead back to it. */
export const PATH_HEADER = "x-mt-path";

/** The backend's answer to a login or a renewal. */
export interface Tokens {
  access_token: string;
  refresh_token?: string; // missing: a backend from before refresh tokens
  refresh_expires_in?: number; // seconds until the whole sign-in ends
  remember?: boolean;
}

const COOKIE = {
  httpOnly: true,
  secure: process.env.COOKIE_SECURE ? process.env.COOKIE_SECURE !== "false" : process.env.NODE_ENV === "production",
  sameSite: "lax",
  path: "/",
} as const;

interface CookieJar {
  set(name: string, value: string, options: typeof COOKIE & { maxAge?: number }): unknown;
  delete(name: string): unknown;
}

/**
 * remember = true: the cookies survive closing the browser, until the sign-in ends.
 * remember = false: browser-session cookies, gone when the browser is closed.
 */
export function saveTokens(jar: CookieJar, tokens: Tokens): void {
  const options = tokens.remember ? { ...COOKIE, maxAge: tokens.refresh_expires_in } : COOKIE;
  jar.set(TOKEN_COOKIE, tokens.access_token, options);
  if (tokens.refresh_token) jar.set(REFRESH_COOKIE, tokens.refresh_token, options);
}

export function clearTokens(jar: CookieJar): void {
  jar.delete(TOKEN_COOKIE);
  jar.delete(REFRESH_COOKIE);
}

/**
 * Seconds until the access token should be renewed: when a third of its time is left, so it
 * does not run out during a request. 0 or less: now. Only reads the token; the backend checks it.
 */
export function renewIn(token: string | undefined): number {
  try {
    const { iat, exp } = JSON.parse(Buffer.from(token!.split(".")[1], "base64url").toString()) as { iat: number; exp: number };
    return exp - (exp - iat) / 3 - Date.now() / 1000 || 0;
  } catch {
    return 0; // no token, or not one of ours
  }
}

/** New tokens; "ended": sign in again; "unreachable": the backend gave no answer, try later. */
export async function renewTokens(refreshToken: string): Promise<Tokens | "ended" | "unreachable"> {
  try {
    const res = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (res.ok) return (await res.json()) as Tokens;
    return res.status === 401 || res.status === 422 ? "ended" : "unreachable";
  } catch {
    return "unreachable";
  }
}
