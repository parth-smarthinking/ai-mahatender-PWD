"use client";

import { CalendarRange, Check, ChevronDown, ListFilter, MapPin, Search, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition, type ReactNode } from "react";

import { fill } from "@/lib/format";
import { REGIONS, type Region } from "@/lib/regions";
import {
  activePreset,
  filterQuery,
  isFiltering,
  presetRange,
  type Preset,
  type TenderFilter,
} from "@/lib/tender-filters";
import { cn } from "@/lib/utils";

export interface TenderFilterLabels {
  region: string;
  allRegions: string;
  notSet: string;
  date: string;
  allTime: string;
  custom: string;
  created: string;
  from: string;
  to: string;
  presets: Record<Preset, string>;
  filter: string;
  clear: string;
  noFilters: string;
  showing: string; // "Showing {n} of {total} tenders"
}

const button =
  "inline-flex h-11 items-center gap-2 rounded-xl border bg-card px-3.5 text-[15px] shadow-xs transition-colors hover:border-foreground/25 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none";

/** A small panel under a button; closes on a click outside or Escape. */
function Popover({ label, children, align = "left" }: { label: ReactNode; children: (close: () => void) => ReactNode; align?: "left" | "right" }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  return (
    <div ref={box} className="relative">
      <button suppressHydrationWarning type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={button}>
        {label}
        <ChevronDown className={cn("size-4 text-muted-foreground transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {open && (
        <div
          className={cn(
            "absolute top-full z-30 mt-2 w-72 rounded-xl border bg-popover p-2 text-popover-foreground shadow-lg",
            align === "right" ? "right-0" : "left-0",
          )}
        >
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}

function Option({ chosen, onClick, children }: { chosen: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button suppressHydrationWarning
      type="button"
      onClick={onClick}
      className={cn(
        "flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-[15px] hover:bg-accent",
        chosen && "font-semibold text-primary",
      )}
    >
      {children}
      {chosen && <Check className="size-4" aria-hidden />}
    </button>
  );
}

/**
 * One compact bar for a list of tenders: (search) · Region · Date · Filter (how many are on).
 * Region and date live in the page address, so the list follows them and a refresh keeps them.
 * `chips` (status, source) go on the row below with "Showing n of N".
 */
export function TenderFilters({
  filter,
  regionNames,
  labels,
  shown,
  total,
  search,
  chips,
  otherActive = 0,
  onClearOther,
  urlSearch,
}: {
  filter: TenderFilter;
  regionNames: Record<Region, string>;
  labels: TenderFilterLabels;
  shown: number;
  total: number;
  search?: ReactNode;
  chips?: ReactNode;
  otherActive?: number; // filters the list keeps itself (search, status, source)
  onClearOther?: () => void;
  urlSearch?: string; // a search box kept in the page address (?q=), with this placeholder
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();
  const preset = activePreset(filter);
  const custom = (filter.from || filter.to) && !preset;
  const active = (filter.region ? 1 : 0) + (filter.from || filter.to ? 1 : 0) + (filter.q ? 1 : 0) + otherActive;
  const [typed, setTyped] = useState(filter.q ?? "");

  // The address search follows what is typed, after a short pause
  useEffect(() => {
    if (urlSearch === undefined || typed.trim() === (filter.q ?? "")) return;
    const timer = setTimeout(() => go({ q: typed.trim() || null }), 350);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typed]);

  function go(next: Partial<TenderFilter>) {
    const query = filterQuery({ ...filter, ...next });
    startTransition(() => router.replace(`${pathname}${query}`, { scroll: false }));
  }
  function clearAll() {
    onClearOther?.();
    setTyped("");
    if (isFiltering(filter)) go({ region: null, from: null, to: null, q: null });
  }

  const regionText = filter.region === "none" ? labels.notSet : filter.region ? regionNames[filter.region] : labels.allRegions;
  const dateText = preset
    ? labels.presets[preset]
    : custom
      ? [filter.from, filter.to].map((d) => d?.split("-").reverse().join("/") ?? "…").join(" – ")
      : labels.allTime;

  return (
    <div className="space-y-4">
      <div className={cn("flex flex-wrap items-center gap-3 rounded-2xl border bg-card/70 p-3 shadow-xs transition-opacity", pending && "opacity-70")}>
        {search && <div className="min-w-60 flex-1 basis-72">{search}</div>}
        {urlSearch !== undefined && (
          <div className="relative min-w-60 flex-1 basis-72">
            <Search className="absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-muted-foreground" aria-hidden />
            <input suppressHydrationWarning
              type="search"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              placeholder={urlSearch}
              aria-label={urlSearch}
              className="h-11 w-full rounded-xl border bg-card pr-3 pl-11 text-[15px] shadow-xs outline-none placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
        )}

        <Popover label={<><MapPin className="size-4 text-muted-foreground" aria-hidden /><span className="text-muted-foreground">{labels.region}:</span><b className="font-semibold">{regionText}</b></>}>
          {(close) => (
            <div className="max-h-80 overflow-y-auto">
              {[null, ...REGIONS, "none" as const].map((r) => (
                <Option key={r ?? "all"} chosen={filter.region === r} onClick={() => { go({ region: r }); close(); }}>
                  {r === null ? labels.allRegions : r === "none" ? labels.notSet : regionNames[r]}
                </Option>
              ))}
            </div>
          )}
        </Popover>

        <Popover label={<><CalendarRange className="size-4 text-muted-foreground" aria-hidden /><span className="text-muted-foreground">{labels.date}:</span><b className="font-semibold">{dateText}</b></>}>
          {(close) => (
            <div className="space-y-2">
              <p className="px-3 pt-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">{labels.created}</p>
              <div>
                <Option chosen={!filter.from && !filter.to} onClick={() => { go({ from: null, to: null }); close(); }}>{labels.allTime}</Option>
                {(["thisMonth", "last3Months", "thisFy"] as Preset[]).map((p) => (
                  <Option key={p} chosen={preset === p} onClick={() => { go(presetRange(p)); close(); }}>{labels.presets[p]}</Option>
                ))}
              </div>
              <div className="space-y-2 border-t px-1 pt-2 pb-1">
                <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{labels.custom}</p>
                <div className="grid grid-cols-2 gap-2">
                  <label className="space-y-1 text-xs text-muted-foreground">
                    {labels.from}
                    <input suppressHydrationWarning type="date" value={filter.from ?? ""} max={filter.to ?? undefined}
                      onChange={(e) => go({ from: e.target.value || null })}
                      className="h-9 w-full rounded-md border bg-card px-2 text-sm text-foreground" />
                  </label>
                  <label className="space-y-1 text-xs text-muted-foreground">
                    {labels.to}
                    <input suppressHydrationWarning type="date" value={filter.to ?? ""} min={filter.from ?? undefined}
                      onChange={(e) => go({ to: e.target.value || null })}
                      className="h-9 w-full rounded-md border bg-card px-2 text-sm text-foreground" />
                  </label>
                </div>
              </div>
            </div>
          )}
        </Popover>

        <div className="ml-auto">
          <Popover
            align="right"
            label={
              <>
                <ListFilter className={cn("size-4", active ? "text-primary" : "text-muted-foreground")} aria-hidden />
                <span className={cn("font-semibold", active && "text-primary")}>{labels.filter}</span>
                {active > 0 && (
                  <span className="grid size-5 place-items-center rounded-full border border-primary text-xs font-bold text-primary">{active}</span>
                )}
              </>
            }
          >
            {(close) =>
              active === 0 ? (
                <p className="px-3 py-2 text-sm text-muted-foreground">{labels.noFilters}</p>
              ) : (
                <div className="space-y-1">
                  {filter.region && <p className="px-3 py-1.5 text-sm">{labels.region}: <b>{regionText}</b></p>}
                  {(filter.from || filter.to) && (
                    <p className="px-3 py-1.5 text-sm">
                      {labels.created}: <b>{dateText}</b>
                    </p>
                  )}
                  <button suppressHydrationWarning type="button" onClick={() => { clearAll(); close(); }}
                    className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-[15px] font-semibold text-primary hover:bg-accent">
                    <X className="size-4" aria-hidden />
                    {labels.clear}
                  </button>
                </div>
              )
            }
          </Popover>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">{chips}</div>
        <span className="text-sm text-muted-foreground" aria-live="polite">{fill(labels.showing, { n: shown, total })}</span>
      </div>
    </div>
  );
}
