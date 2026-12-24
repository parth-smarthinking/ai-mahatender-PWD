"use client";

import { Menu, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useState, useSyncExternalStore, type MouseEvent, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "./ui/sheet";

const STORAGE_KEY = "mt-sidebar-collapsed";
const CHANGE_EVENT = "mt-sidebar-change";

// The open/closed choice lives in this browser's storage (which may be blocked: then
// the panel simply starts open and is not remembered).
function readCollapsed(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}
function writeCollapsed(value: boolean) {
  try {
    localStorage.setItem(STORAGE_KEY, value ? "1" : "0");
  } catch {}
  window.dispatchEvent(new Event(CHANGE_EVENT));
}
function subscribe(onChange: () => void) {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/**
 * The left panel that holds everything: the logo, the pages, and at the bottom the
 * sample-data note, system status, language and the signed-in user (there is no top bar).
 *
 * Large screens: a floating frosted panel that can be closed to a narrow strip of icons
 * and opened again (the choice is remembered in this browser). Inside it, children style
 * themselves for the narrow strip with `group-data-[collapsed=true]/sb:` classes.
 * Phones: a round menu button at the top left of the page opens the same panel as a drawer.
 */
export function SidebarFrame({
  brand,
  drawerBrand,
  children,
  labels,
}: {
  brand: ReactNode;
  /** The same logo for the phone drawer, with its own gradient ids (the desktop one is hidden there). */
  drawerBrand: ReactNode;
  children: ReactNode;
  labels: { collapse: string; expand: string; menu: string; title: string };
}) {
  const collapsed = useSyncExternalStore(subscribe, readCollapsed, () => false);
  const [drawerOpen, setDrawerOpen] = useState(false);

  function toggle() {
    writeCollapsed(!collapsed);
  }

  // Close the phone drawer when a link inside it is followed.
  function closeOnLink(e: MouseEvent) {
    if ((e.target as Element).closest("a")) setDrawerOpen(false);
  }

  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;

  return (
    <>
      {/* Large screens */}
      <aside
        data-collapsed={collapsed}
        className={cn(
          "group/sb sticky top-0 hidden h-svh shrink-0 p-3 pr-0 transition-[width] duration-200 ease-out lg:block print:hidden",
          collapsed ? "w-[5.5rem]" : "w-[17.5rem]",
        )}
      >
        <div className="glass flex h-full flex-col rounded-3xl py-4 text-sidebar-foreground">
          <div
            className={cn(
              "mb-5 flex items-center gap-2",
              collapsed ? "flex-col px-2" : "justify-between pr-3 pl-5",
            )}
          >
            {brand}
            <button suppressHydrationWarning
              type="button"
              onClick={toggle}
              aria-label={collapsed ? labels.expand : labels.collapse}
              title={collapsed ? labels.expand : labels.collapse}
              aria-expanded={!collapsed}
              className="grid size-9 shrink-0 place-items-center rounded-xl text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              <ToggleIcon className="size-[19px]" aria-hidden />
            </button>
          </div>
          <div className="flex min-h-0 flex-1 flex-col">{children}</div>
        </div>
      </aside>

      {/* Phones and tablets */}
      <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
        <SheetTrigger asChild>
          <button suppressHydrationWarning
            type="button"
            aria-label={labels.menu}
            className="glass absolute top-3 left-3 z-40 grid size-11 place-items-center rounded-xl text-foreground lg:hidden print:hidden"
          >
            <Menu className="size-[22px]" aria-hidden />
          </button>
        </SheetTrigger>
        <SheetContent
          side="left"
          className="w-[18rem] border-none bg-background/95 px-0 py-4 text-sidebar-foreground backdrop-blur-xl"
          onClick={closeOnLink}
        >
          <SheetTitle className="sr-only">{labels.title}</SheetTitle>
          <div data-collapsed="false" className="group/sb flex h-full flex-col">
            <div className="mb-5 pl-5">{drawerBrand}</div>
            <div className="flex min-h-0 flex-1 flex-col">{children}</div>
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}
