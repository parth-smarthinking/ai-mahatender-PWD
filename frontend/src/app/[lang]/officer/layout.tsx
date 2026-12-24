import { AppShell } from "@/components/app-shell";
import type { NavItem } from "@/components/nav-links";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { OFFICER_ROLES } from "@/lib/auth";

// Every page under /officer gets the same sidebar and top bar.
export default async function OfficerLayout({ children }: LayoutProps<"/[lang]/officer">) {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const base = `/${locale}/officer`;

  const items: NavItem[] = [
    { href: base, label: dict.nav.home, icon: "home" },
    { href: `${base}/tenders`, label: dict.nav.tenders, icon: "tenders" },
    { href: `${base}/evaluations`, label: dict.nav.evaluations, icon: "evaluations" },
    { href: `${base}/reports`, label: dict.nav.reports, icon: "reports" },
    { href: `${base}/drafts`, label: dict.nav.drafts, icon: "drafts" },
    // Replaced by "Create tender with AI" (feature D, live). The old sample-data page still
    // exists at /officer/nit; uncomment to show it in the menu again.
    // { href: `${base}/nit`, label: dict.nav.nit, icon: "nit" },
    { href: `${base}/help`, label: dict.nav.help, icon: "help" },
  ];

  return (
    <AppShell items={items} roleLabel={dict.welcome.officer.title} allowedRoles={OFFICER_ROLES}>
      {children}
    </AppShell>
  );
}
