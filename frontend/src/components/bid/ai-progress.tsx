"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import type { BidProgress } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";

const EVERY_MS = 2000;
const STOP_AFTER_MS = 20 * 60_000;
const count = (p: BidProgress) => p.requirements.filter((r) => r.state === "done" || r.state === "failed").length;

/** How many requirements the AI has compared with the bidder's files. One small request every
 *  two seconds; the page itself is asked for again when the work is finished. */
export function AiProgress({ tenderId, bidId, first, text }: { tenderId: string; bidId: string; first: BidProgress; text: string }) {
  const router = useRouter();
  const [progress, setProgress] = useState(first);
  useEffect(() => {
    const started = Date.now();
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function look() {
      let next: BidProgress | null = null;
      try {
        const res = await fetch(`/api/tenders/${tenderId}/bids/${bidId}/progress`, { cache: "no-store" });
        if (res.ok) next = await res.json();
      } catch {
        // no connection for a moment: the next look may work
      }
      if (stopped) return;
      if (next) setProgress(next);
      if (next && !next.running) return router.refresh();
      if (Date.now() - started < STOP_AFTER_MS) timer = setTimeout(look, EVERY_MS);
    }
    timer = setTimeout(look, EVERY_MS);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [tenderId, bidId, router]);
  return <span role="status">{fill(text, { n: count(progress), total: progress.requirements.length })}</span>;
}
