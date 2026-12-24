import { AppShell } from "@/components/app-shell";
import type { NavItem } from "@/components/nav-links";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { BIDDER_ROLES } from "@/lib/auth";

export default async function BidderLayout({ children }: { children: React.ReactNode }) {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const base = `/${locale}/bidder`;

  const items: NavItem[] = [
    { href: base, label: dict.nav.home, icon: "home" },
    { href: `${base}/check`, label: dict.nav.checkBid, icon: "checkBid" },
    { href: `${base}/tenders`, label: dict.nav.findTenders, icon: "tenders" },
    { href: `${base}/documents`, label: dict.nav.myDocuments, icon: "myDocuments" },
    { href: `${base}/help`, label: dict.nav.help, icon: "help" },
  ];

  return (
    <AppShell items={items} roleLabel={dict.welcome.bidder.title} allowedRoles={BIDDER_ROLES}>
      {children}
    </AppShell>
  );
}
