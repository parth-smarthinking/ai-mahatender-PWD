import { AppShell } from "@/components/app-shell";
import type { NavGroup } from "@/components/nav-links";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser, OFFICER_ROLES } from "@/lib/auth";
import { getPipeline } from "@/lib/dashboard-api";

/** The side panel's pages. `toEvaluate`: tenders in their technical evaluation. */
async function navGroups({ admin = false, toEvaluate = 0 } = {}): Promise<NavGroup[]> {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const base = `/${locale}/officer`;
  const { groups } = dict.nav;
  return [
    {
      title: groups.work,
      items: [
        { href: base, label: dict.nav.home, icon: "home" },
        { href: `${base}/tenders`, label: dict.nav.tenders, icon: "tenders", badge: toEvaluate },
        { href: `${base}/evaluations`, label: dict.nav.evaluations, icon: "evaluations" },
        { href: `${base}/reports`, label: dict.nav.reports, icon: "reports" },
        // The old sample-data page /officer/nit was replaced by this one and now leads here.
        { href: `${base}/drafts`, label: dict.nav.drafts, icon: "drafts" },
      ],
    },
    { title: groups.support, items: [{ href: `${base}/help`, label: dict.nav.help, icon: "help" }] },
    ...(admin ? [{ title: groups.admin, items: [{ href: `${base}/users`, label: dict.nav.users, icon: "users" as const }] }] : []),
  ];
}

async function liveNavGroups(): Promise<NavGroup[]> {
  const user = await getCurrentUser().catch(() => null); // the page itself says what is wrong
  if (!user || !OFFICER_ROLES.includes(user.role)) return navGroups();
  const stages = await getPipeline().catch(() => []); // without the number the menu still works
  return navGroups({
    admin: user.role === "admin",
    toEvaluate: stages.find((s) => s.stage === "technical")?.total,
  });
}

// Every page under /officer gets the same side panel.
export default async function OfficerLayout({ children }: LayoutProps<"/[lang]/officer">) {
  return (
    <AppShell groups={await navGroups()} liveGroups={liveNavGroups} allowedRoles={OFFICER_ROLES}>
      {children}
    </AppShell>
  );
}
