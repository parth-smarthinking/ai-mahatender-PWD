import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getBackendHealth } from "@/lib/api";
import { getCurrentUser } from "@/lib/auth";

import { UserMenuDropdown } from "./user-menu-dropdown";

/** Signed-in user's name and menu at the foot of the side panel, with the system status as a dot on the avatar. Streams in (wrap in <Suspense>). */
export async function UserMenu() {
  const [user, dict, locale, health] = await Promise.all([getCurrentUser(), getDictionary(), getLocale(), getBackendHealth()]);
  if (!user) return null;
  return (
    <UserMenuDropdown
      locale={locale}
      name={user.fullName}
      email={user.email}
      roleLabel={dict.roles[user.role]}
      isAdmin={user.role === "admin"}
      online={health === "online"}
      statusLabel={health === "online" ? dict.status.online : dict.status.offline}
      labels={{ signedInAs: dict.auth.signedInAs, signOut: dict.auth.signOut, manageUsers: dict.users.menuLink }}
    />
  );
}
