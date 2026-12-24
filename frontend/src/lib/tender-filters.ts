/*
  Region and date filters for tender lists (Technical and Price Evaluation). The choice lives in
  the page address (?region=nashik&from=2026-11-01&to=2026-11-30), so a refresh, the
  back button or a shared link keeps it. Pure functions: used in the browser and on the server.
*/

import { isRegion, type Region } from "./regions";

export interface TenderFilter {
  region: Region | "none" | null; // "none": tenders whose region is not set
  from: string | null; // YYYY-MM-DD, inclusive: the date the tender was created
  to: string | null;
  q: string | null; // search words (Price Evaluation; Technical Evaluation searches in the browser)
}

type Params = { get(name: string): string | null } | Record<string, string | string[] | undefined>;

const DATE = /^\d{4}-\d{2}-\d{2}$/;

function read(params: Params, name: string): string | null {
  if (typeof (params as { get?: unknown }).get === "function") return (params as { get(n: string): string | null }).get(name);
  const value = (params as Record<string, string | string[] | undefined>)[name];
  return Array.isArray(value) ? (value[0] ?? null) : (value ?? null);
}

/** The filter in the address; anything odd is ignored. */
export function parseFilter(params: Params): TenderFilter {
  const region = read(params, "region");
  const from = read(params, "from");
  const to = read(params, "to");
  const q = (read(params, "q") ?? "").trim().slice(0, 100);
  return {
    region: region === "none" ? "none" : isRegion(region) ? region : null,
    from: from && DATE.test(from) ? from : null,
    to: to && DATE.test(to) ? to : null,
    q: q || null,
  };
}

export function isFiltering(f: TenderFilter): boolean {
  return f.region !== null || f.from !== null || f.to !== null || f.q !== null;
}

/** The address for a filter (only what is set). */
export function filterQuery(f: TenderFilter): string {
  const q = new URLSearchParams();
  if (f.q) q.set("q", f.q);
  if (f.region) q.set("region", f.region);
  if (f.from || f.to) {
    if (f.from) q.set("from", f.from);
    if (f.to) q.set("to", f.to);
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

export interface Filterable {
  region: string | null;
  bidEnd: string | null; // YYYY-MM-DD
  createdAt: string; // YYYY-MM-DD
  text?: string; // what the search looks in (reference, name of work, bidders)
}

export function matchesFilter(t: Filterable, f: TenderFilter): boolean {
  if (f.q && t.text !== undefined) {
    const text = t.text.toLowerCase();
    if (!f.q.toLowerCase().split(/\s+/).every((word) => text.includes(word))) return false;
  }
  if (f.region === "none" ? t.region !== null : f.region !== null && t.region !== f.region) return false;
  if (f.from || f.to) {
    const day = t.createdAt; // for now the date filter is the date the tender was created
    if (f.from && day < f.from) return false;
    if (f.to && day > f.to) return false;
  }
  return true;
}

// ---------------------------------------------------------------- quick ranges (India time)

export type Preset = "thisMonth" | "last3Months" | "thisFy";

const iso = (d: Date) => d.toISOString().slice(0, 10);

function today(): Date {
  const now = new Date(Date.now() + 5.5 * 3600 * 1000); // India date
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
}

export function presetRange(p: Preset): { from: string; to: string } {
  const t = today();
  const y = t.getUTCFullYear();
  const m = t.getUTCMonth();
  if (p === "thisMonth") return { from: iso(new Date(Date.UTC(y, m, 1))), to: iso(new Date(Date.UTC(y, m + 1, 0))) };
  if (p === "last3Months") return { from: iso(new Date(Date.UTC(y, m - 2, 1))), to: iso(new Date(Date.UTC(y, m + 1, 0))) };
  const start = m >= 3 ? y : y - 1; // financial year: 1 April to 31 March
  return { from: `${start}-04-01`, to: `${start + 1}-03-31` };
}

export function activePreset(f: TenderFilter): Preset | null {
  for (const p of ["thisMonth", "last3Months", "thisFy"] as const) {
    const r = presetRange(p);
    if (f.from === r.from && f.to === r.to) return p;
  }
  return null;
}
