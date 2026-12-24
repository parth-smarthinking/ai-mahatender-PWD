"use client";

import { Loader2 } from "lucide-react";
import { useEffect } from "react";

import { runPrecheck } from "@/lib/bidder-actions";

const EVERY_MS = 6000;
const MAX_RUNS = 30; // about 3 minutes; then the bidder can press "Check again" themself

// Runs per pre-check in this browser tab (kept outside React so re-renders don't reset it)
const runs = new Map<string, number>();

/**
 * While files are still being read (30-60 s after upload), build the checklist again every
 * 6 seconds so the bidder doesn't have to keep clicking. Each run re-renders the page with
 * the new result; when nothing is left to read, `active` turns false and this stops.
 * The page renders this with a `key` that changes on every result, so each result gets
 * exactly one timer (no loop inside the browser that could run forever).
 */
export function AutoRun({ active, fields, label }: { active: boolean; fields: Record<string, string>; label: string }) {
  const id = fields.precheck_id;
  useEffect(() => {
    if (!active || (runs.get(id) ?? 0) >= MAX_RUNS) return;
    const timer = setTimeout(() => {
      runs.set(id, (runs.get(id) ?? 0) + 1);
      const form = new FormData();
      for (const [k, v] of Object.entries(fields)) form.append(k, v);
      void runPrecheck({}, form);
    }, EVERY_MS);
    return () => clearTimeout(timer);
  }, [active, fields, id]);

  if (!active) return null;
  return (
    <p role="status" className="flex items-center gap-2 text-sm text-info">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {label}
    </p>
  );
}
