import { Suspense, type ReactNode } from "react";

import { getDictionary, getLocale } from "@/i18n/dictionaries";
import type { Role } from "@/lib/auth";

import { LanguageSwitcher, LanguageSwitcherStatic } from "./language-switcher";
import { Logo } from "./logo";
import { NavLinks, NavLinksStatic, type NavItem } from "./nav-links";
import { PageLoaderView } from "./page-skeleton";
import { RoleGate } from "./role-gate";
import { SidebarFrame } from "./sidebar-frame";
import { Skeleton } from "./ui/skeleton";
import { UserMenu } from "./user-menu";

/**
 * The frame around every signed-in page: one left panel (closable on large screens, a
 * drawer on phones) holding the pages, the language switch and the user menu (with the
 * system status as a dot on the avatar). There is no top bar, so pages get the full height.
 *
 * The frame itself is static (prerendered, instant). Everything that depends on WHO is
 * signed in (the user menu, and the page behind the role check) streams in behind
 * <Suspense>, as Next.js requires for anything that reads cookies.
 */
export async function AppShell({
  items,
  roleLabel,
  allowedRoles,
  children,
}: {
  items: NavItem[];
  roleLabel: string;
  allowedRoles: Role[];
  children: ReactNode;
}) {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);

  // The logo in the panel is just a name plate, not a link (Home is in the page list).
  const brand = (id: string) => (
    <div className="text-sidebar-accent-foreground">
      <Logo name={dict.app.name} id={id} nameClassName="group-data-[collapsed=true]/sb:hidden" />
    </div>
  );

  return (
    <div className="flex min-h-svh">
      <SidebarFrame
        brand={brand("rail")}
        drawerBrand={brand("drawer")}
        labels={{ collapse: dict.nav.collapse, expand: dict.nav.expand, menu: dict.nav.menu, title: dict.app.name }}
      >
        <p className="mb-2 px-6 text-[11px] font-bold tracking-[0.14em] text-muted-foreground uppercase group-data-[collapsed=true]/sb:sr-only">
          {roleLabel}
        </p>
        <div className="min-h-0 flex-1 overflow-y-auto pb-3">
          <Suspense fallback={<NavLinksStatic items={items} />}>
            <NavLinks items={items} />
          </Suspense>
        </div>

        {/* What used to sit in the top bar */}
        <div className="space-y-2 border-t border-sidebar-border px-3 pt-3">
          <div className="flex justify-start px-1 group-data-[collapsed=true]/sb:justify-center group-data-[collapsed=true]/sb:px-0">
            <Suspense fallback={<LanguageSwitcherStatic current={locale} label={dict.language.label} />}>
              <LanguageSwitcher current={locale} label={dict.language.label} />
            </Suspense>
          </div>
          <Suspense fallback={<Skeleton className="mx-auto h-12 w-full rounded-xl" />}>
            <UserMenu />
          </Suspense>
        </div>
      </SidebarFrame>

      <main className="mx-auto w-full max-w-[90rem] min-w-0 flex-1 overflow-x-clip px-4 pt-3 pb-10 sm:px-6 lg:px-8 lg:pt-6 print:p-0">
        {/* Phones: the logo beside the floating menu button */}
        <div className="mb-4 flex h-11 w-fit items-center pl-14 lg:hidden print:hidden">
          <Logo name={dict.app.name} id="bar" />
        </div>
        <Suspense fallback={<PageLoaderView label={dict.status.loading} />}>
          <RoleGate allowed={allowedRoles}>{children}</RoleGate>
        </Suspense>
      </main>
    </div>
  );
}
