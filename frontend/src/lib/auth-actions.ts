"use server";

/*
  Server Actions: functions the browser can call (from a <form>), but which run on the
  Next.js server. The password goes browser -> Next.js -> FastAPI and is never stored.
*/

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { isLocale, type Locale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { BIDDER_ROLES, homeFor, type Role } from "./auth";
import { clearTokens, REFRESH_COOKIE, saveTokens, type Tokens } from "./session-tokens";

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
    // "Remember me": keep the sign-in when the browser is closed (the backend says how long)
    const tokens = await apiFetch<Tokens>("/auth/login", {
      method: "POST",
      form: { username: email, password, remember: String(formData.get("remember") === "on") },
    });
    const me = await apiFetch<{ role: Role }>("/auth/me", { token: tokens.access_token });
    // BIDDER SWITCHED OFF: officer-only pilot. Refuse before saving the token, so a bidder
    // account is never signed in. Remove these two lines to bring the bidder side back.
    if (BIDDER_ROLES.includes(me.role)) return { error: "bidderOff", email };
    saveTokens(await cookies(), tokens);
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
  const jar = await cookies();
  const refreshToken = jar.get(REFRESH_COOKIE)?.value;
  if (refreshToken) {
    try {
      await apiFetch("/auth/logout", { method: "POST", json: { refresh_token: refreshToken } });
    } catch {
      /* backend down: still sign out in this browser */
    }
  }
  clearTokens(jar);
  redirect(`/${isLocale(lang) ? lang : "en"}/login`);
}
