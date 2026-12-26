"use client";

import { LogOut } from "lucide-react";

import type { Locale } from "@/i18n/config";
import { logout } from "@/lib/auth-actions";
import { cn } from "@/lib/utils";

import { Avatar, AvatarFallback } from "./ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "./ui/dropdown-menu";

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
}

export function UserMenuDropdown({
  locale,
  name,
  email,
  roleLabel,
  online,
  statusLabel,
  labels,
}: {
  locale: Locale;
  name: string;
  email: string;
  roleLabel: string;
  /** The backend answers: green dot; not reachable: red dot. */
  online: boolean;
  statusLabel: string;
  labels: { signedInAs: string; signOut: string};
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        title={`${name} · ${statusLabel}`}
        className="flex w-full items-center gap-2.5 rounded-[0.875rem] border border-sidebar-border bg-white p-2 text-left transition-colors hover:border-primary focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none group-data-[collapsed=true]/sb:justify-center group-data-[collapsed=true]/sb:border-transparent group-data-[collapsed=true]/sb:bg-transparent"
      >
        <span className="relative shrink-0">
          <Avatar className="size-[2.375rem]">
            <AvatarFallback className="bg-primary text-[0.8125rem] font-bold text-white">
              {initials(name)}
            </AvatarFallback>
          </Avatar>
          <span
            className={cn(
              "absolute -right-px -bottom-px size-[0.6875rem] rounded-full border-2 border-white",
              online ? "bg-[#1e7b45]" : "bg-destructive",
            )}
            aria-hidden
          />
          <span className="sr-only">{statusLabel}</span>
        </span>
        <span className="min-w-0 flex-1 leading-[1.3] group-data-[collapsed=true]/sb:sr-only">
          <span className="block truncate text-[0.8125rem] font-bold text-foreground">{name}</span>
          <span className="block truncate text-[0.6875rem] text-muted-foreground">{roleLabel}</span>
        </span>
        <svg viewBox="0 0 24 24" className="size-4 shrink-0 text-[#8f8c86] group-data-[collapsed=true]/sb:hidden" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M8 9l4-4 4 4M16 15l-4 4-4-4" />
        </svg>
      </DropdownMenuTrigger>
      <DropdownMenuContent side="top" align="start" className="w-64">
        <DropdownMenuLabel className="space-y-0.5 font-normal">
          <span className="block text-xs text-muted-foreground">{labels.signedInAs}</span>
          <span className="block font-medium">{name}</span>
          <span className="block truncate text-xs text-muted-foreground">{email}</span>
          <span className="block text-xs text-primary">{roleLabel}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <form action={logout}>
          <input type="hidden" name="locale" value={locale} />
          <DropdownMenuItem asChild>
            <button suppressHydrationWarning type="submit" className="w-full">
              <LogOut className="size-4" aria-hidden />
              {labels.signOut}
            </button>
          </DropdownMenuItem>
        </form>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
