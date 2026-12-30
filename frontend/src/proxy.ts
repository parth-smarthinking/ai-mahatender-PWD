import { NextResponse, type NextRequest } from "next/server";

import { defaultLocale, locales } from "@/i18n/config";
import { clearTokens, PATH_HEADER, REFRESH_COOKIE, renewIn, renewTokens, saveTokens, TOKEN_COOKIE } from "@/lib/session-tokens";

/*
  Runs before every page request.
  1. No language in the URL ("/officer")? Send the user to "/mr/officer" or "/en/officer".
  2. Protected area (/officer, /bidder): renew the sign-in if it is due. Here, because a page
     can't set cookies while it renders, and so that a form being sent is not lost.
     Not for /api: this would hold uploads in memory and cut them off (see getFreshToken).
  3. No sign-in, or it has ended? Send them to sign-in, and then back to this page.
     This is only a quick, optimistic check (is there a cookie?). The real check (is the
     token valid, is the role allowed?) happens in RoleGate, which asks the backend.
*/
export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const locale = locales.find((l) => pathname === `/${l}` || pathname.startsWith(`/${l}/`));

  if (!locale) {
    const accepted = request.headers.get("accept-language") ?? "";
    const preferred = /\bmr\b/i.test(accepted) ? "mr" : defaultLocale;
    request.nextUrl.pathname = `/${preferred}${pathname === "/" ? "" : pathname}`;
    return NextResponse.redirect(request.nextUrl);
  }

  // BIDDER SWITCHED OFF: officer-only pilot (the bidder pages are parked in app/[lang]/_bidder)
  // const protectedArea = /^\/(en|mr)\/(officer|bidder)(\/|$)/.test(pathname);
  const protectedArea = /^\/(en|mr)\/officer(\/|$)/.test(pathname);
  if (!protectedArea) return;

  const headers = new Headers(request.headers);
  headers.set(PATH_HEADER, pathname + search);
  const response = NextResponse.next({ request: { headers } });
  let signedIn = request.cookies.has(TOKEN_COOKIE);
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
  if (refreshToken && renewIn(request.cookies.get(TOKEN_COOKIE)?.value) <= 0) {
    const tokens = await renewTokens(refreshToken);
    if (tokens === "ended") {
      clearTokens(response.cookies);
      signedIn = false;
    } else if (tokens !== "unreachable") {
      saveTokens(response.cookies, tokens); // the page or action being served reads these too
      signedIn = true;
    }
  }

  // A form button (Server Action) posts in the background and can't follow a redirect
  // sent from here: it would get the sign-in page back and crash with "An unexpected
  // response was received from the server". Let it through; the action checks sign-in
  // itself and sends the officer to sign-in the proper way (see requireUser).
  const serverAction = request.method === "POST" && request.headers.has("next-action");
  if (!signedIn && !serverAction) {
    const login = new URL(`/${locale}/login`, request.url);
    login.searchParams.set("next", pathname + search);
    const toLogin = NextResponse.redirect(login);
    if (refreshToken) clearTokens(toLogin.cookies);
    return toLogin;
  }
  return response;
}

export const config = {
  // Skip Next.js internals and files with an extension (images, favicon, ...)
  matcher: ["/((?!_next|api|.*\\..*).*)"],
};
