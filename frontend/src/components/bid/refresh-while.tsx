"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

const STOP_AFTER_MS = 20 * 60_000;

/** While the server works in the background: ask for the page again every few seconds. */
export function RefreshWhile({ running, everyMs = 2500 }: { running: boolean; everyMs?: number }) {
  const router = useRouter();
  useEffect(() => {
    if (!running) return;
    const started = Date.now();
    const timer = setInterval(() => {
      if (Date.now() - started > STOP_AFTER_MS) clearInterval(timer);
      else router.refresh();
    }, everyMs);
    return () => clearInterval(timer);
  }, [running, everyMs, router]);
  return null;
}
