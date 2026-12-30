import "server-only";

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import type { Locale } from "@/i18n/config";

import { ApiError, apiFetch } from "./api";
import { clearTokens, PATH_HEADER, REFRESH_COOKIE, renewIn, renewTokens, saveTokens, TOKEN_COOKIE } from "./session-tokens";

/*
  Sign-in for the frontend (Data Access Layer pattern).

  The backend gives a short-lived JWT and a refresh token on login (lib/session-tokens.ts says
  how they are renewed). We keep both in httpOnly cookies:
  - httpOnly: JavaScript in the page cannot read it, so a script injected into the page
    (XSS) cannot steal it. That is why we do NOT keep it in localStorage.
  - sameSite=lax: other websites cannot make the browser send it with their requests.
  - secure (in production): only sent over HTTPS. A trial on the office network over plain
    http:// (`pnpm office`) sets COOKIE_SECURE=false, or the browser would drop the cookie
    and nobody could stay signed in. Real deployments must use HTTPS and leave it on.

  Reading the cookie happens at request time, so with Cache Components every caller must
  sit inside a <Suspense> boundary (see the officer/bidder layouts).
*/

export type Role = "admin" | "tender_officer" | "evaluator" | "bidder";
export const OFFICER_ROLES: Role[] = ["admin", "tender_officer", "evaluator"];
export const BIDDER_ROLES: Role[] = ["bidder"];

/** What the frontend needs to know about the signed-in user (no more). */
export interface SessionUser {
  id: string;
  email: string;
  fullName: string;
  role: Role;
  departmentId: string | null;
  /** Their office's name in each language; null for an account without an office. */
  office: Record<Locale, string> | null;
}

interface MeResponse {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  department_id: string | null;
  department_name: string | null;
  department_name_mr: string | null;
}

export async function getToken(): Promise<string | undefined> {
  return (await cookies()).get(TOKEN_COOKIE)?.value;
}

/**
 * getToken() for route handlers (app/api): proxy.ts does not run for them, so the sign-in is
 * renewed here if it is due. Pages can't use it: they can't set cookies while rendering.
 */
export async function getFreshToken(): Promise<string | undefined> {
  const jar = await cookies();
  const token = jar.get(TOKEN_COOKIE)?.value;
  const refreshToken = jar.get(REFRESH_COOKIE)?.value;
  if (!refreshToken || renewIn(token) > 0) return token;
  const tokens = await renewTokens(refreshToken);
  if (tokens === "unreachable") return token;
  if (tokens === "ended") {
    clearTokens(jar);
    return undefined;
  }
  saveTokens(jar, tokens);
  return tokens.access_token;
}

/**
 * The signed-in user, or null if there is no valid token. Asks the backend for every page, but
 * once per page: the frame, the role check and the page itself share the answer.
 */
export const getCurrentUser = cache(async (): Promise<SessionUser | null> => {
  const token = await getToken();
  if (!token) return null;
  try {
    const me = await apiFetch<MeResponse>("/auth/me", { token });
    const office = me.department_name ? { en: me.department_name, mr: me.department_name_mr || me.department_name } : null;
    return { id: me.id, email: me.email, fullName: me.full_name, role: me.role, departmentId: me.department_id, office };
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      // Due, but proxy.ts could not renew it: the backend was away for a moment, not the sign-in
      if (renewIn(token) <= 0 && (await cookies()).get(REFRESH_COOKIE)?.value) throw new ApiError(0, "Sign-in not renewed");
      return null; // expired or invalid
    }
    throw err; // backend down etc.: let the error page show it
  }
});

/** Where each role starts after signing in. */
export function homeFor(role: Role, locale: Locale): string {
  // BIDDER SWITCHED OFF: the pilot is officer-only, so a bidder account has no area to go to.
  // return `/${locale}/${BIDDER_ROLES.includes(role) ? "bidder" : "officer"}`;
  return BIDDER_ROLES.includes(role) ? `/${locale}/login` : `/${locale}/officer`;
}

/**
 * Use at the top of protected server code: returns the user if their role is allowed,
 * otherwise redirects (to sign-in and then back to this page, or to their own area).
 */
export async function requireUser(allowed: Role[], locale: Locale): Promise<SessionUser> {
  const user = await getCurrentUser();
  if (!user) {
    const next = (await headers()).get(PATH_HEADER);
    redirect(`/${locale}/login${next ? `?next=${encodeURIComponent(next)}` : ""}`);
  }
  if (!allowed.includes(user.role)) redirect(homeFor(user.role, locale));
  return user;
}
