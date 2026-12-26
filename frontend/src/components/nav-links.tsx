"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

// The design's own line drawings. They are looked up by name because a server component
// can only hand plain data to a client component.
const icons = {
  home: "M3 11l9-7 9 7v9a1 1 0 01-1 1h-5v-6h-6v6H4a1 1 0 01-1-1z",
  tenders: "M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z",
  evaluations: "M9 11l3 3 8-8M20 12v7a2 2 0 01-2 2H6a2 2 0 01-2-2V5a2 2 0 012-2h9",
  reports: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  drafts: "M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8zM14 3v5h5M12 12v6M9 15h6",
  help: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 8a4 4 0 100 8 4 4 0 000-8zM5.6 5.6l3.6 3.6M14.8 14.8l3.6 3.6M18.4 5.6l-3.6 3.6M9.2 14.8l-3.6 3.6",
  users: "M9 11a4 4 0 100-8 4 4 0 000 8zM2 21c.8-3.5 3.6-5.5 7-5.5s6.2 2 7 5.5M17 4a4 4 0 010 7M22 21c-.5-2.5-2-4.2-4-5",
  checkBid: "M11 18a7 7 0 100-14 7 7 0 000 14zM21 21l-5-5M8 11h6",
  myDocuments: "M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8zM14 3v5h5M9 13h6M9 17h4",
} satisfies Record<string, string>;

export interface NavItem {
  href: string;
  label: string;
  icon: keyof typeof icons;
  /** How many wait there. Not shown when it is 0. */
  badge?: number;
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

/**
 * A row with its icon in a small tile. The current page has a tinted row and a filled tile
 * (never colour alone: aria-current tells screen readers). When the side panel is closed only
 * the icon shows; the name stays for screen readers and as a tooltip.
 */
function Entry({ item: { href, label, icon, badge }, active }: { item: NavItem; active: boolean }) {
  return (
    <Link
      href={href}
      title={label}
      aria-current={active ? "page" : undefined}
      className={cn(
        "mx-3 flex items-center gap-3 rounded-xl py-[0.4375rem] pr-2.5 pl-[0.4375rem] text-sm transition-colors group-data-[collapsed=true]/sb:justify-center group-data-[collapsed=true]/sb:p-[0.4375rem] focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none",
        active
          ? "bg-[#e2e6e1] font-bold text-accent-foreground shadow-[inset_0_0_0_1px_rgb(44_110_104/18%)]"
          : "font-semibold text-sidebar-foreground hover:bg-sidebar-accent",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "grid size-8 shrink-0 place-items-center rounded-[0.5625rem]",
          active
            ? "bg-[linear-gradient(160deg,#37847c,#2c6e68)] text-white shadow-[0_4px_10px_-5px_rgb(31_79_75/60%),inset_0_1px_0_rgb(255_255_255/22%)]"
            : "bg-white text-primary shadow-[0_4px_10px_-7px_rgb(31_79_75/55%),inset_0_0_0_1px_#e4e2dd]",
        )}
      >
        <svg viewBox="0 0 24 24" className="size-[1.0625rem]" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round">
          <path d={icons[icon]} />
        </svg>
      </span>
      <span className="min-w-0 flex-1 group-data-[collapsed=true]/sb:sr-only">{label}</span>
      {badge ? (
        <span className="figures inline-flex h-5 min-w-[1.375rem] items-center justify-center rounded-full bg-primary px-[0.4375rem] text-[0.6875rem] font-bold text-white group-data-[collapsed=true]/sb:hidden">
          {badge}
        </span>
      ) : null}
    </Link>
  );
}

function Groups({ groups, label, isActive }: { groups: NavGroup[]; label: string; isActive: (href: string) => boolean }) {
  return (
    <nav aria-label={label} className="flex flex-col gap-0.5">
      {groups.map((group) => (
        <div key={group.title} className="flex flex-col gap-0.5">
          <p className="px-6 pt-2.5 pb-1.5 text-[0.625rem] font-bold tracking-[0.14em] text-[#73706a] uppercase group-data-[collapsed=true]/sb:sr-only">
            {group.title}
          </p>
          {group.items.map((item) => (
            <Entry key={item.href} item={item} active={isActive(item.href)} />
          ))}
        </div>
      ))}
    </nav>
  );
}

/**
 * The same links without the "you are here" mark, and without reading the URL. Shown inside
 * <Suspense> while pages whose URL isn't known at build time (real tender IDs) load; Next.js
 * requires that for any component calling usePathname() there.
 */
export function NavLinksStatic({ groups, label }: { groups: NavGroup[]; label: string }) {
  return <Groups groups={groups} label={label} isActive={() => false} />;
}

export function NavLinks({ groups, label }: { groups: NavGroup[]; label: string }) {
  const pathname = usePathname();
  // "Home" is active only on its exact page; the others also on their sub-pages
  const isActive = (href: string) =>
    pathname === href || (!/^\/(en|mr)\/(officer|bidder)$/.test(href) && pathname.startsWith(`${href}/`));
  return <Groups groups={groups} label={label} isActive={isActive} />;
}
