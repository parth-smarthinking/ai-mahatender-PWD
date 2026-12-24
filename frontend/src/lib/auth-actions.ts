"use server";

/*
  Server Actions: functions the browser can call (from a <form>), but which run on the
  Next.js server. The password goes browser -> Next.js -> FastAPI and is never stored.
*/

import { redirect } from "next/navigation";

import { isLocale, type Locale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { BIDDER_ROLES, clearToken, homeFor, saveToken, type Role } from "./auth";

export type LoginState = { error?: "missing" | "invalid" | "offline" | "bidderOff" | "wait"; email?: string };

/** Only allow returning to a page of our own app (stops "open redirect" tricks). */
function safeNext(next: string, locale: Locale): string | undefined {
  return next.startsWith(`/${locale}/`) && !next.startsWith("//") ? next : undefined;
}

export async function login(_prev: LoginState, formData: FormData): Promise<LoginState> {
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const lang = String(formData.get("locale") ?? "en");
  const locale: Locale = isLocale(lang) ? lang : "en";
  if (!email || !password) return { error: "missing", email };

  let destination: string;
  try {
    // FastAPI's OAuth2 form calls the email field "username"
    const tokenRes = await apiFetch<{ access_token: string; expires_in: number }>("/auth/login", {
      method: "POST",
      form: { username: email, password },
    });
    const me = await apiFetch<{ role: Role }>("/auth/me", { token: tokenRes.access_token });
    // BIDDER SWITCHED OFF: officer-only pilot. Refuse before saving the token, so a bidder
    // account is never signed in. Remove these two lines to bring the bidder side back.
    if (BIDDER_ROLES.includes(me.role)) return { error: "bidderOff", email };
    // "Remember me": keep the sign-in when the browser is closed (until the token expires)
    await saveToken(tokenRes.access_token, tokenRes.expires_in, formData.get("remember") === "on");
    const next = safeNext(String(formData.get("next") ?? ""), locale);
    const home = homeFor(me.role, locale);
    // Go back to the page they wanted, if it belongs to their area
    destination = next && next.startsWith(home) ? next : home;
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return { error: "invalid", email };
    if (err instanceof ApiError && err.status === 429) return { error: "wait", email };
    return { error: "offline", email };
  }
  redirect(destination); // outside try: redirect() works by throwing
}

export async function logout(formData: FormData): Promise<void> {
  const lang = String(formData.get("locale") ?? "en");
  await clearToken();
  // JWTs are stateless: the backend has nothing to "log out". Deleting the cookie is enough
  // for this browser; the token itself expires on its own (30 minutes).
  redirect(`/${isLocale(lang) ? lang : "en"}/login`);
}
