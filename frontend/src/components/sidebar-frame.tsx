"use client";

import { Menu } from "lucide-react";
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
 * The left panel that holds everything: the emblem, the office, the pages, and at the bottom
 * the language, the text size and the signed-in user (there is no top bar).
 *
 * Large screens: a floating panel that can be closed to a narrow strip of icons
 * and opened again (the choice is remembered in this browser). Inside it, children style
 * themselves for the narrow strip with `group-data-[collapsed=true]/sb:` classes.
 * Phones: a round menu button at the top left of the page opens the same panel as a drawer.
 */
export function SidebarFrame({
  brand,
  children,
  labels,
}: {
  brand: ReactNode;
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
        <div className="flex h-full flex-col rounded-[1.25rem] border bg-sidebar pt-4 pb-3 shadow-[0_1px_2px_rgb(17_24_39/4%),0_10px_24px_-18px_rgb(17_24_39/25%)]">
          <div className={cn("mb-[1.125rem] flex items-center gap-2.5", collapsed ? "flex-col px-2" : "pr-3 pl-4")}>
            {brand}
            <button suppressHydrationWarning
              type="button"
              onClick={toggle}
              aria-label={collapsed ? labels.expand : labels.collapse}
              title={collapsed ? labels.expand : labels.collapse}
              aria-expanded={!collapsed}
              className="grid size-8 shrink-0 place-items-center rounded-[0.625rem] text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              <svg viewBox="0 0 24 24" className="size-[1.125rem]" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <rect x="3" y="4" width="18" height="16" rx="3" />
                <path d={collapsed ? "M9 4v16M13 10l2 2-2 2" : "M9 4v16M15 10l-2 2 2 2"} />
              </svg>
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
          className="w-[18rem] border-none bg-sidebar px-0 pt-4 pb-3"
          onClick={closeOnLink}
        >
          <SheetTitle className="sr-only">{labels.title}</SheetTitle>
          <div data-collapsed="false" className="group/sb flex h-full flex-col">
            <div className="mb-[1.125rem] flex items-center gap-2.5 pr-12 pl-4">{brand}</div>
            <div className="flex min-h-0 flex-1 flex-col">{children}</div>
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}
