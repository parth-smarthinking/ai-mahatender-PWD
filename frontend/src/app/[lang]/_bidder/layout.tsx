import { AppShell } from "@/components/app-shell";
import type { NavGroup } from "@/components/nav-links";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { BIDDER_ROLES } from "@/lib/auth";

export default async function BidderLayout({ children }: { children: React.ReactNode }) {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const base = `/${locale}/bidder`;

  const groups: NavGroup[] = [
    {
      title: dict.nav.groups.bidder,
      items: [
        { href: base, label: dict.nav.home, icon: "home" },
        { href: `${base}/check`, label: dict.nav.checkBid, icon: "checkBid" },
        { href: `${base}/tenders`, label: dict.nav.findTenders, icon: "tenders" },
        { href: `${base}/documents`, label: dict.nav.myDocuments, icon: "myDocuments" },
      ],
    },
    { title: dict.nav.groups.support, items: [{ href: `${base}/help`, label: dict.nav.help, icon: "help" }] },
  ];

  return (
    <AppShell groups={groups} allowedRoles={BIDDER_ROLES}>
      {children}
    </AppShell>
  );
}
