import type { ReactNode } from "react";

import { getLocale } from "@/i18n/dictionaries";
import { requireUser, type Role } from "@/lib/auth";

/**
 * Renders its children only for signed-in users with an allowed role; otherwise redirects
 * (to sign-in, or to the user's own area). It asks the backend, so a deactivated user or an
 * expired token is caught here even if the browser still has a cookie.
 *
 * Must be used inside <Suspense>: it reads the login cookie at request time.
 * Note: this protects PAGES. The DATA is protected by the backend, which checks the token
 * on every API call. Never rely on the frontend alone for security.
 */
export async function RoleGate({ allowed, children }: { allowed: Role[]; children: ReactNode }) {
  await requireUser(allowed, await getLocale());
  return <>{children}</>;
}
