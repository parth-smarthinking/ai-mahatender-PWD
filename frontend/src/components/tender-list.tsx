"use client";

import { ChevronRight, MapPin, Search, Sparkles, Upload } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import type { Region } from "@/lib/regions";
import { matchesFilter, parseFilter } from "@/lib/tender-filters";
import type { ApiTenderStatus, TenderSource } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

import { IdTag } from "./page-header";
import { Pill, TenderStatusBadge } from "./status-badge";
import { TenderFilters, type TenderFilterLabels } from "./tender-filters";
import { Input } from "./ui/input";

export interface TenderRow {
  id: string;
  href: string;
  reference: string;
  name: string;
  status: ApiTenderStatus;
  statusLabel: string;
  source: TenderSource; // uploaded by an officer, or made by Create tender
  cost: string;
  bidEnd: string;
  extra?: string;
  // For the region and date filters
  region: Region | null;
  bidEndDate: string | null; // YYYY-MM-DD
  createdAt: string; // YYYY-MM-DD
}

// Most active first
const order: ApiTenderStatus[] = [
  "under_evaluation",
  "bid_closed",
  "published",
  "draft",
  "evaluated",
  "awarded",
  "cancelled",
];

/** Searchable, filterable list of tenders. Filtering happens in the browser: no reload. The
 *  region and date filters are kept in the page address (see lib/tender-filters.ts). */
export function TenderList({
  rows,
  labels,
}: {
  rows: TenderRow[];
  labels: {
    searchPlaceholder: string;
    all: string;
    noResults: string;
    empty: string;
    status: Record<string, string>;
    estimatedCost: string;
    bidEnd: string;
    sources: Record<TenderSource, string>;
    allSources: string;
    filters: TenderFilterLabels;
    regionNames: Record<Region, string>;
  };
}) {
  const filter = parseFilter(useSearchParams());
  const inRange = useMemo(
    () => rows.filter((r) => matchesFilter({ region: r.region, bidEnd: r.bidEndDate, createdAt: r.createdAt }, filter)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, filter.region, filter.from, filter.to],
  );
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<ApiTenderStatus | "all">("all");
  const [source, setSource] = useState<TenderSource | "all">("all");

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return inRange
      .filter((r) => status === "all" || r.status === status)
      .filter((r) => source === "all" || r.source === source)
      .filter((r) => !q || `${r.reference} ${r.name}`.toLowerCase().includes(q))
      .sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status));
  }, [inRange, query, status, source]);

  // Only offer chips for statuses that actually occur; source chips only when both kinds exist
  const statuses = order.filter((s) => rows.some((r) => r.status === s));
  const mixed = rows.some((r) => r.source === "generated") && rows.some((r) => r.source === "uploaded");
  const count = (keep: (r: TenderRow) => boolean) => inRange.filter(keep).length;

  if (rows.length === 0) {
    return <p className="rounded-2xl border border-dashed p-10 text-center text-muted-foreground">{labels.empty}</p>;
  }

  const chip = (on: boolean, text: string, n: number, onClick: () => void, key: string) => (
    <button suppressHydrationWarning
      key={key}
      type="button"
      onClick={onClick}
      aria-pressed={on}
      className={cn(
        "rounded-full border px-3.5 py-1.5 text-sm font-semibold transition-colors duration-150",
        on ? "border-primary bg-primary text-primary-foreground" : "bg-card text-muted-foreground hover:text-foreground",
      )}
    >
      {text} <span className="opacity-70">({n})</span>
    </button>
  );

  return (
    <div className="space-y-5">
      <TenderFilters
        filter={filter}
        regionNames={labels.regionNames}
        labels={labels.filters}
        shown={shown.length}
        total={rows.length}
        otherActive={(query.trim() ? 1 : 0) + (status !== "all" ? 1 : 0) + (source !== "all" ? 1 : 0)}
        onClearOther={() => {
          setQuery("");
          setStatus("all");
          setSource("all");
        }}
        search={
          <div className="relative">
            <Search className="absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-muted-foreground" aria-hidden />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={labels.searchPlaceholder}
              className="h-11 rounded-xl bg-card pl-11 text-[15px]"
              aria-label={labels.searchPlaceholder}
            />
          </div>
        }
        chips={
          <>
            {chip(status === "all" && source === "all", labels.all, inRange.length, () => {
              setStatus("all");
              setSource("all");
            }, "all")}
            {mixed &&
              (["generated", "uploaded"] as TenderSource[]).map((f) =>
                chip(source === f, labels.sources[f], count((r) => r.source === f), () => setSource(source === f ? "all" : f), `source-${f}`),
              )}
            {statuses.map((f) =>
              chip(status === f, labels.status[f], count((r) => r.status === f), () => setStatus(status === f ? "all" : f), `status-${f}`),
            )}
          </>
        }
      />

      {shown.length === 0 ? (
        <p className="rounded-2xl border border-dashed p-10 text-center text-muted-foreground">{labels.noResults}</p>
      ) : (
        <ul className="space-y-3">
          {shown.map((r) => (
            <li key={r.id}>
              <Link
                href={r.href}
                className="group flex items-center gap-4 rounded-2xl border bg-card p-5 shadow-xs transition-all hover:border-primary/40 hover:shadow-md"
              >
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <IdTag>{r.reference}</IdTag>
                    <TenderStatusBadge status={r.status} label={r.statusLabel} />
                    <Pill
                      tone={r.source === "generated" ? "info" : "neutral"}
                      Icon={r.source === "generated" ? Sparkles : Upload}
                      label={labels.sources[r.source]}
                    />
                  </div>
                  <p className="text-base leading-snug font-semibold">{r.name}</p>
                  <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted-foreground">
                    <span>
                      {labels.estimatedCost}: <b className="font-semibold text-foreground">{r.cost}</b>
                    </span>
                    <span>
                      {labels.bidEnd}: <b className="font-semibold text-foreground">{r.bidEnd}</b>
                    </span>
                    {r.extra && <span>{r.extra}</span>}
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="size-3.5" aria-hidden />
                      {r.region ? labels.regionNames[r.region] : labels.filters.notSet}
                    </span>
                  </div>
                </div>
                <ChevronRight className="size-5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
