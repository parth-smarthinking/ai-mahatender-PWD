"use client";

import { ChevronRight, Search, ScanText } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import type { Locale } from "@/i18n/config";
import { fill, formatShortINR } from "@/lib/format";

import { IdTag } from "./page-header";
import { Pill } from "./status-badge";
import { Input } from "./ui/input";

interface Row {
  id: string;
  href: string;
  reference: string;
  name: string;
  estimatedCost: number;
  cost: string;
  bidEnd: string;
}

// Filler words people type around what they want ("under 50 lakh in Nashik")
const FILLER = /\b(under|below|upto|up to|less than|in|for|the|and|tender|tenders|work|works)\b|पेक्षा|कमी|मधील|साठी|निविदा/gi;

/** Understand a plain-language query: an amount limit ("under 50 lakh") plus words to find. */
function parseQuery(q: string) {
  const text = q.replace(/[०-९]/g, (d) => String("०१२३४५६७८९".indexOf(d))); // Marathi digits -> 0-9
  const money = text.match(/(\d+(?:\.\d+)?)\s*(lakh|lac|लाख|crore|cr|कोटी)/i);
  const maxCost = money ? Number(money[1]) * (/crore|cr|कोटी/i.test(money[2]) ? 1e7 : 1e5) : undefined;
  const words = (money ? text.replace(money[0], " ") : text)
    .replace(FILLER, " ")
    .split(/\s+/)
    .map((w) => w.trim().toLowerCase())
    .filter((w) => w.length >= 3);
  return { maxCost, words };
}

/**
 * Tender search for bidders. A small parser in the browser understands an amount limit and
 * looks for the other words in the title and reference. (An AI search can replace it later.)
 */
export function TenderSearch({
  rows,
  locale,
  labels,
}: {
  rows: Row[];
  locale: Locale;
  labels: {
    searchPlaceholder: string;
    examples: string;
    ex1: string;
    ex2: string;
    count: string;
    details: string;
    estimatedCost: string;
    bidEnd: string;
    noResults: string;
  };
}) {
  const [query, setQuery] = useState("");
  const parsed = useMemo(() => parseQuery(query), [query]);

  const shown = rows.filter((r) => {
    const haystack = `${r.name} ${r.reference}`.toLowerCase();
    return (!parsed.maxCost || r.estimatedCost <= parsed.maxCost) && parsed.words.every((w) => haystack.includes(w));
  });

  return (
    <div className="space-y-5">
      <div className="space-y-3 rounded-2xl border bg-card p-5 shadow-xs">
        <div className="relative">
          <Search className="absolute top-1/2 left-4 size-5 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={labels.searchPlaceholder}
            className="h-14 rounded-xl pl-12 text-base"
            aria-label={labels.searchPlaceholder}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted-foreground">{labels.examples}:</span>
          {[labels.ex1, labels.ex2].map((ex) => (
            <button suppressHydrationWarning key={ex} type="button" onClick={() => setQuery(ex)} className="rounded-full border bg-card/70 px-3 py-1 hover:bg-accent">
              {ex}
            </button>
          ))}
        </div>
        {parsed.maxCost && (
          <div className="flex flex-wrap items-center gap-2">
            <ScanText className="size-4 text-brand-accent" aria-hidden />
            <Pill tone="info" label={`≤ ${formatShortINR(parsed.maxCost, locale)}`} />
          </div>
        )}
      </div>

      <p className="font-medium">{fill(labels.count, { n: shown.length })}</p>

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
                  <IdTag>{r.reference}</IdTag>
                  <p className="text-base leading-snug font-semibold">{r.name}</p>
                  <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted-foreground">
                    <span>
                      {labels.estimatedCost}: <b className="font-semibold text-foreground">{r.cost}</b>
                    </span>
                    <span>
                      {labels.bidEnd}: <b className="font-semibold text-foreground">{r.bidEnd}</b>
                    </span>
                  </div>
                </div>
                <span className="hidden items-center gap-1 text-sm font-medium text-primary sm:inline-flex">
                  {labels.details}
                  <ChevronRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
