"use client";

import {
  BarChart3,
  ClipboardCheck,
  FilePenLine,
  FileSearch,
  FileText,
  FolderOpen,
  House,
  LifeBuoy,
  FilePlus2,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

// Icons are looked up by name here because a server component cannot pass
// a component (a function) to a client component, only plain data.
const icons = {
  home: House,
  tenders: FolderOpen,
  evaluations: ClipboardCheck,
  reports: BarChart3,
  nit: FilePenLine,
  drafts: FilePlus2,
  help: LifeBuoy,
  checkBid: FileSearch,
  myDocuments: FileText,
} satisfies Record<string, LucideIcon>;

export type IconName = keyof typeof icons;

export interface NavItem {
  href: string;
  label: string;
  icon: IconName;
  disabled?: boolean;
  disabledHint?: string;
}

/**
 * Each entry is a rounded row with its icon in a small tile. The current page becomes a
 * raised maroon pill with white text (never colour alone: aria-current tells screen
 * readers, the raised pill shows the eye). When the side panel is closed only the icon
 * shows; the name stays for screen readers and as a hover tooltip.
 */
const itemClass = (active: boolean) =>
  cn(
    "group relative mx-3 flex items-center gap-3 rounded-xl py-2 pr-3 pl-2 text-[15px] font-semibold transition-[background-color,color,transform] duration-150 group-data-[collapsed=true]/sb:justify-center group-data-[collapsed=true]/sb:p-1.5",
    active
      ? "bg-[#f3e3e6] text-[#7a1a2a] shadow-[inset_0_0_0_1px_rgb(142_31_50/14%)]"
      : "text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
  );

function Entry({ Icon, label }: { n: number; Icon: LucideIcon; label: string }) {
  return (
    <>
      <span
        className="grid size-8 shrink-0 place-items-center rounded-lg bg-card text-primary shadow-[0_4px_10px_-6px_rgb(30_64_175/45%),inset_0_1px_1px_white] group-aria-[current=page]:bg-[linear-gradient(160deg,#a02a3e,#8e1f32)] group-aria-[current=page]:text-white group-aria-[current=page]:shadow-[0_4px_10px_-5px_rgb(122_24_41/55%),inset_0_1px_0_rgb(255_255_255/22%)]"
        aria-hidden
      >
        <Icon className="size-[17px]" />
      </span>
      <span className="min-w-0 group-data-[collapsed=true]/sb:sr-only">{label}</span>
    </>
  );
}

/**
 * Same links without the "you are here" highlight, and without reading the URL.
 * Shown inside <Suspense> while pages whose URL isn't known at build time (real tender
 * IDs) load; Next.js requires that for any component calling usePathname() there.
 */
export function NavLinksStatic({ items }: { items: NavItem[] }) {
  return (
    <nav className="flex flex-col gap-1">
      {items.map(({ href, label, icon }, i) => (
        <Link key={href} href={href} title={label} className={itemClass(false)}>
          <Entry n={i + 1} Icon={icons[icon]} label={label} />
        </Link>
      ))}
    </nav>
  );
}

export function NavLinks({ items, onNavigate }: { items: NavItem[]; onNavigate?: () => void }) {
  const pathname = usePathname();

  return (
    <nav className="flex flex-col gap-1">
      {items.map(({ href, label, icon, disabled, disabledHint }, i) => {
        const Icon = icons[icon];
        // "Home" is active only on its exact page; other items also on their sub-pages
        const isHome = /^\/(en|mr)\/(officer|bidder)$/.test(href);
        const active = isHome ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
        const classes = cn(itemClass(active), disabled && "pointer-events-none opacity-45");
        if (disabled) {
          return (
            <span key={href} className={classes} title={disabledHint} aria-disabled="true">
              <Entry n={i + 1} Icon={Icon} label={label} />
            </span>
          );
        }
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            title={label}
            aria-current={active ? "page" : undefined}
            className={classes}
          >
            <Entry n={i + 1} Icon={Icon} label={label} />
          </Link>
        );
      })}
    </nav>
  );
}
