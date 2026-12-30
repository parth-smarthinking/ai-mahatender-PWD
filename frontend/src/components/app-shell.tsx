import Image from "next/image";
import { Suspense, type ReactNode } from "react";

import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser, type Role } from "@/lib/auth";

import { KeepSignedIn } from "./keep-signed-in";
import { LanguageSwitcher, LanguageSwitcherStatic } from "./language-switcher";
import { NavLinks, NavLinksStatic, type NavGroup } from "./nav-links";
import { PageLoaderView } from "./page-skeleton";
import { RoleGate } from "./role-gate";
import { SidebarFrame } from "./sidebar-frame";
import { TextSize } from "./text-size";
import { Skeleton } from "./ui/skeleton";
import { UserMenu } from "./user-menu";

/**
 * The frame around every signed-in page: one left panel (closable on large screens, a
 * drawer on phones) with the office, the pages, the language, the text size and the user.
 * There is no top bar, so pages get the full height.
 *
 * The frame itself is static (prerendered, instant). Everything that depends on WHO is
 * signed in (the desk, the menu's admin pages, the user card, and the page behind the role
 * check) streams in behind <Suspense>, as Next.js requires for anything that reads cookies.
 */
export async function AppShell({
  groups,
  liveGroups,
  allowedRoles,
  children,
}: {
  groups: NavGroup[];
  /** The groups for the person who is signed in: more pages for an admin. */
  liveGroups?: () => Promise<NavGroup[]>;
  allowedRoles: Role[];
  children: ReactNode;
}) {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);

  const emblem = (
    <Image
      src="/pwd-logo.png"
      alt={dict.app.emblem}
      width={96}
      height={96}
      loading="eager"
      className="size-[2.625rem] shrink-0 rounded-full bg-white object-cover shadow-[0_0_0_1px_#d9d7d1,0_5px_10px_-6px_rgb(28_49_80/40%)]"
    />
  );
  const brand = (
    <>
      {emblem}
      <span className="flex min-w-0 flex-1 flex-col leading-[1.2] group-data-[collapsed=true]/sb:sr-only">
        <span className="text-[1.0625rem] font-extrabold tracking-[-0.01em] whitespace-nowrap">{dict.app.name}</span>
        <span className="text-[0.6875rem] whitespace-nowrap text-muted-foreground">{dict.app.panelTagline}</span>
      </span>
    </>
  );

  return (
    <div className="flex min-h-svh">
      <KeepSignedIn />
      <SidebarFrame
        brand={brand}
        labels={{ collapse: dict.nav.collapse, expand: dict.nav.expand, menu: dict.nav.menu, title: dict.app.name }}
      >
        <Suspense fallback={<Skeleton className="mx-3 mb-3.5 h-[3.375rem] rounded-xl group-data-[collapsed=true]/sb:hidden" />}>
          <Desk />
        </Suspense>
        <div className="min-h-0 flex-1 overflow-y-auto">
          <Suspense fallback={<NavLinksStatic groups={groups} label={dict.nav.sections} />}>
            <LiveNav groups={groups} liveGroups={liveGroups} label={dict.nav.sections} />
          </Suspense>
        </div>

        <div className="mt-3 flex flex-col gap-2.5 border-t border-sidebar-border px-3 pt-3">
          <div className="flex items-center justify-between px-1 group-data-[collapsed=true]/sb:justify-center group-data-[collapsed=true]/sb:px-0">
            <Suspense fallback={<LanguageSwitcherStatic current={locale} label={dict.language.label} />}>
              <LanguageSwitcher current={locale} label={dict.language.label} />
            </Suspense>
            <TextSize labels={dict.textSize} />
          </div>
          <Suspense fallback={<Skeleton className="h-14 w-full rounded-[0.875rem]" />}>
            <UserMenu />
          </Suspense>
        </div>
      </SidebarFrame>

      <main id="main" className="mx-auto w-full max-w-[110rem] min-w-0 flex-1 overflow-x-clip px-4 pt-3 pb-10 sm:px-6 lg:px-7 lg:pt-6 print:p-0">
        {/* Phones: the name beside the floating menu button */}
        <div className="mb-4 flex h-11 w-fit items-center gap-2.5 pl-14 lg:hidden print:hidden">
          {emblem}
          <span className="text-[1.0625rem] font-extrabold tracking-[-0.01em] whitespace-nowrap">{dict.app.name}</span>
        </div>
        <Suspense fallback={<PageLoaderView label={dict.status.loading} />}>
          <RoleGate allowed={allowedRoles}>{children}</RoleGate>
        </Suspense>
      </main>
    </div>
  );
}

async function LiveNav({ groups, liveGroups, label }: { groups: NavGroup[]; liveGroups?: () => Promise<NavGroup[]>; label: string }) {
  return <NavLinks groups={liveGroups ? await liveGroups() : groups} label={label} />;
}

/** Whose desk this is, and the office. An admin without an office sees every division. */
async function Desk() {
  const [user, dict, locale] = await Promise.all([getCurrentUser(), getDictionary(), getLocale()]);
  if (!user) return null;
  return (
    <div className="mx-3 mb-3.5 flex flex-col gap-0.5 rounded-xl border border-[#cfe0d9] bg-accent px-3 py-2.5 group-data-[collapsed=true]/sb:sr-only">
      <span className="text-[0.625rem] font-bold tracking-[0.12em] text-primary uppercase">{dict.desk[user.role]}</span>
      <span className="text-xs font-bold text-accent-foreground">{user.office?.[locale] ?? dict.desk.allOffices}</span>
    </div>
  );
}
