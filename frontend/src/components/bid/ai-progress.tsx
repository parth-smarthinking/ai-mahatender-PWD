"use client";

import { Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Progress } from "@/components/ui/progress";
import type { BidProgress } from "@/lib/evaluation-api";

const EVERY_MS = 2000;
const STOP_AFTER_MS = 20 * 60_000;
const count = (p: BidProgress) => p.requirements.filter((r) => r.state === "done" || r.state === "failed").length;

/** A bar of how far the AI is in comparing the requirements with the bidder's files. One small request every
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
  const percent = Math.round((count(progress) / Math.max(1, progress.requirements.length)) * 100);
  return (
    <section aria-label={text} className="bd-progress">
      <div>
        <Loader2 className="size-4 shrink-0 animate-spin motion-reduce:animate-none" aria-hidden />
        <b>{text}</b>
        <span>{percent}%</span>
      </div>
      <Progress value={percent} aria-label={text} className="h-2.5 bg-[#d5e0dc] [&>*]:bg-[#2c6e68]" />
    </section>
  );
}
