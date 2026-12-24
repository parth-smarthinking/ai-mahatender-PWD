"use client";

import { ChevronsUpDown, LogOut, Users } from "lucide-react";
import Link from "next/link";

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
  isAdmin,
  online,
  statusLabel,
  labels,
}: {
  locale: Locale;
  name: string;
  email: string;
  roleLabel: string;
  isAdmin: boolean;
  /** The backend answers: green dot; not reachable: red dot. */
  online: boolean;
  statusLabel: string;
  labels: { signedInAs: string; signOut: string; manageUsers: string };
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        title={`${name} · ${statusLabel}`}
        className="flex w-full items-center gap-2.5 rounded-xl p-2 text-left transition-colors hover:bg-sidebar-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none group-data-[collapsed=true]/sb:justify-center"
      >
        <span className="relative shrink-0">
          <Avatar className="size-9">
            <AvatarFallback className="bg-[linear-gradient(160deg,#2f5180,#1a3152)] text-xs font-semibold text-white">
              {initials(name)}
            </AvatarFallback>
          </Avatar>
          <span
            className={cn(
              "absolute -right-0.5 -bottom-0.5 size-3 rounded-full ring-2 ring-card",
              online ? "bg-success" : "bg-danger",
            )}
            aria-hidden
          />
          <span className="sr-only">{statusLabel}</span>
        </span>
        <span className="min-w-0 flex-1 leading-tight group-data-[collapsed=true]/sb:sr-only">
          <span className="block truncate text-sm font-semibold text-foreground">{name}</span>
          <span className="block truncate text-xs text-muted-foreground">{roleLabel}</span>
        </span>
        <ChevronsUpDown className="size-4 shrink-0 text-muted-foreground group-data-[collapsed=true]/sb:hidden" aria-hidden />
      </DropdownMenuTrigger>
      <DropdownMenuContent side="top" align="start" className="w-64">
        <DropdownMenuLabel className="space-y-0.5 font-normal">
          <span className="block text-xs text-muted-foreground">{labels.signedInAs}</span>
          <span className="block font-medium">{name}</span>
          <span className="block truncate text-xs text-muted-foreground">{email}</span>
          <span className="block text-xs text-primary">{roleLabel}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {isAdmin && (
          <DropdownMenuItem asChild>
            <Link href={`/${locale}/officer/users`}>
              <Users className="size-4" aria-hidden />
              {labels.manageUsers}
            </Link>
          </DropdownMenuItem>
        )}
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
