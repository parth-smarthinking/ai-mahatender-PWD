"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/**
 * While files are being checked or read, re-render the server page every few
 * seconds (router.refresh() fetches fresh server data; the page doesn't reload or lose
 * scroll position). Stops after a few minutes if a job is still pending.
 *
 * Why not poll the job? The upload only returns the *inspect* job's id; the extract job
 * is started by the backend afterwards, so the document's own state is what we watch.
 */
export function AutoRefresh({ active, label, everyMs = 4000, maxMinutes = 5 }: { active: boolean; label: string; everyMs?: number; maxMinutes?: number }) {
  const router = useRouter();
  useEffect(() => {
    if (!active) return;
    const started = Date.now();
    const timer = setInterval(() => {
      if (Date.now() - started > maxMinutes * 60_000) return clearInterval(timer);
      router.refresh();
    }, everyMs);
    return () => clearInterval(timer);
  }, [active, everyMs, maxMinutes, router]);

  if (!active) return null;
  return (
    <p role="status" className="rg-box rg-teal">
      {label}
    </p>
  );
}
