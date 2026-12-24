import { NextResponse, type NextRequest } from "next/server";

import { defaultLocale, locales } from "@/i18n/config";

// Same name as TOKEN_COOKIE in lib/auth.ts (that file is server-only, so not imported here).
const TOKEN_COOKIE = "mt_token";

/*
  Runs before every page request.
  1. No language in the URL ("/officer")? Send the user to "/mr/officer" or "/en/officer".
  2. Protected area (/officer, /bidder) and no login cookie at all? Send them to sign-in.
     This is only a quick, optimistic check (is there a cookie?). The real check (is the
     token valid, is the role allowed?) happens in RoleGate, which asks the backend.
*/
export function proxy(request: NextRequest) {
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
  // A form button (Server Action) posts in the background and can't follow a redirect
  // sent from here: it would get the sign-in page back and crash with "An unexpected
  // response was received from the server". Let it through; the action checks sign-in
  // itself and sends the officer to sign-in the proper way (see requireUser).
  const serverAction = request.method === "POST" && request.headers.has("next-action");
  if (protectedArea && !serverAction && !request.cookies.has(TOKEN_COOKIE)) {
    const login = new URL(`/${locale}/login`, request.url);
    login.searchParams.set("next", pathname + search);
    return NextResponse.redirect(login);
  }
}

export const config = {
  // Skip Next.js internals and files with an extension (images, favicon, ...)
  matcher: ["/((?!_next|api|.*\\..*).*)"],
};
