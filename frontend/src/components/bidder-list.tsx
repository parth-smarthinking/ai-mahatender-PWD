"use client";

import { ChevronRight, Search, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useState, type ComponentProps } from "react";

import { deleteBid } from "@/lib/evaluation-actions";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ActionButton } from "./action-button";
import { Pill, type Tone } from "./status-badge";
import { Input } from "./ui/input";

export interface BidderRow {
  id: string;
  href: string;
  company: string;
  officialBidId: string | null;
  state: string;
  stateLabel: string;
  tone: Tone;
  removeConfirm: string | null; // the question before removing this bidder; null: can't be removed
}

/**
 * A tender's bidders with a search box (company or bid ID) and a Status list naming every status
 * with its count, side by side. Filtering runs in the browser, so it is instant.
 */
export function BidderList({
  rows,
  order,
  labels,
  fields,
  errors,
}: {
  rows: BidderRow[];
  order: string[]; // status chips in this order
  labels: { searchPlaceholder: string; all: string; status: string; showing: string; noResults: string; clear: string; remove: string; states: Record<string, string> };
  fields: { locale: string; tender_id: string };
  errors: ComponentProps<typeof ActionButton>["errors"];
}) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");

  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const matched = rows.filter((r) => {
    const hay = `${r.company} ${r.officialBidId ?? ""}`.toLowerCase();
    return words.every((w) => hay.includes(w));
  });
  const shown = status === "all" ? matched : matched.filter((r) => r.state === status);
  // Every status a bidder can have, always listed (with its count), not only those that occur
  const labelOf = (st: string) => labels.states[st] ?? st;
  const filtering = words.length > 0 || status !== "all";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-80">
          <Search className="absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={labels.searchPlaceholder}
            className="h-11 rounded-xl bg-card pl-11 text-[15px]"
            aria-label={labels.searchPlaceholder}
          />
        </div>
        <label className="sr-only" htmlFor="bidder-status">{labels.status}</label>
        <select suppressHydrationWarning
          id="bidder-status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className={cn(
            "h-11 rounded-xl border bg-card px-3 text-sm font-semibold shadow-xs",
            status !== "all" ? "border-primary text-primary" : "text-foreground",
          )}
        >
          <option value="all">{labels.status}: {labels.all} ({matched.length})</option>
          {order.map((st) => (
            <option key={st} value={st}>
              {labelOf(st)} ({matched.filter((r) => r.state === st).length})
            </option>
          ))}
        </select>
        {filtering && (
          <button suppressHydrationWarning type="button" onClick={() => { setQuery(""); setStatus("all"); }}
            className="inline-flex items-center gap-1 px-1 text-sm font-medium text-primary hover:underline">
            <X className="size-3.5" aria-hidden />
            {labels.clear}
          </button>
        )}
        <span className="ml-auto text-sm text-muted-foreground" aria-live="polite">
          {fill(labels.showing, { n: shown.length, total: rows.length })}
        </span>
      </div>

      {shown.length === 0 ? (
        <p className="rounded-2xl border border-dashed p-10 text-center text-muted-foreground">{labels.noResults}</p>
      ) : (
        <ul className="divide-y rounded-2xl border bg-card">
          {shown.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center hover:bg-accent sm:flex-nowrap">
              <Link href={r.href} className="flex min-w-0 flex-[1_1_100%] flex-wrap items-center gap-3 p-4 sm:flex-1">
                <span className="min-w-0 flex-1">
                  <span className="block text-lg font-semibold">{r.company}</span>
                  <span className="block font-mono text-sm text-muted-foreground">{r.officialBidId}</span>
                </span>
                <Pill tone={r.tone} label={r.stateLabel} />
                <ChevronRight className="size-5 text-muted-foreground" aria-hidden />
              </Link>
              {r.removeConfirm && (
                <ActionButton
                  action={deleteBid}
                  fields={{ ...fields, bid_id: r.id }}
                  label={labels.remove}
                  icon={<Trash2 className="size-4" aria-hidden />}
                  confirm={r.removeConfirm}
                  danger
                  variant="ghost"
                  size="sm"
                  className="ml-auto shrink-0 pr-4 pb-3 text-danger sm:pb-0"
                  errors={errors}
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
