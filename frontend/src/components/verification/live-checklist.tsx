"use client";

import { Loader2, Square, SquareCheckBig, SquareX } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Progress } from "@/components/ui/progress";
import type { BidProgress, StepState } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

const EVERY_MS = 1500;
const REFRESH_MS = 4000; // the page around the list is heavier: brought up to date less often
const STOP_AFTER_MS = 20 * 60_000;

type Labels = Record<
  | "title" | "finished" | "opened" | "openedPages" | "finding" | "findingEnd" | "findingWait" | "percent" | "found" | "findingFailed" | "reading" | "readingWait"
  | "seenOn" | "requirements",
  string
> & { states: Record<StepState, string> };

const ICON = { waiting: Square, running: Loader2, done: SquareCheckBig, failed: SquareX } as const;
const COLOUR = { waiting: "text-muted-foreground", running: "text-info animate-spin", done: "text-success", failed: "text-danger" } as const;

const ended = (state: StepState) => state === "done" || state === "failed";
const count = (steps: { state: StepState }[]) => steps.filter((s) => ended(s.state)).length;

/** What the page around the list shows too: when this changes, the page is refreshed. */
const outline = (p: BidProgress) => p.files.map((f) => `${f.id}${f.opened}${f.finding}${count(f.documents)}`).join();

/**
 * The work on a bidder's files as a checklist that ticks itself: the steps of every file
 * (part "files"), or the tender's requirements while the AI compares them (part
 * "requirements"). Asks the server every 1.5 seconds while work is going on; `first` is what
 * the page was made with.
 */
export function LiveChecklist({
  part,
  tenderId,
  bidId,
  first,
  labels,
  docTypes,
}: {
  part: "files" | "requirements";
  tenderId: string;
  bidId: string;
  first: BidProgress;
  labels: Labels;
  docTypes: Record<string, string>;
}) {
  const router = useRouter();
  const [latest, setLatest] = useState<BidProgress | null>(null);
  const running = first.running;

  useEffect(() => {
    if (!running) return;
    const started = Date.now();
    let refreshed = started;
    let shown = "";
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
      if (next) {
        setLatest(next);
        const now = outline(next);
        shown ||= now;
        if (!next.running || (now !== shown && Date.now() - refreshed > REFRESH_MS)) {
          shown = now;
          refreshed = Date.now();
          router.refresh();
        }
        if (!next.running) return;
      }
      if (Date.now() - started < STOP_AFTER_MS) timer = setTimeout(look, EVERY_MS);
    }
    timer = setTimeout(look, EVERY_MS);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [running, tenderId, bidId, router]);

  // After the last tick the finished list stays until the officer leaves the page.
  const progress = latest ?? (running ? first : null);
  if (!progress) return null;
  if (part === "requirements") {
    const items = progress.requirements;
    if (items.length === 0) return null;
    return (
      <Panel title={labels.title} summary={fill(labels.requirements, { n: count(items), total: items.length })} value={(100 * count(items)) / items.length}>
        <ul className="grid gap-x-6 gap-y-2 lg:grid-cols-2">
          {items.map((r) => <Step key={r.id} state={r.state} labels={labels}>{r.title}</Step>)}
        </ul>
      </Panel>
    );
  }
  if (progress.files.length === 0) return null;
  const typeName = (type: string | null) => (type ? (docTypes[type] ?? type) : "");
  return (
    <Panel title={labels.title} summary={progress.running ? undefined : labels.finished}>
      {progress.files.map((f) => (
        <section key={f.id} className="space-y-2">
          <div className="flex items-baseline justify-between gap-3">
            <p className="min-w-0 truncate font-medium" title={f.filename}>{f.filename}</p>
            <p className="shrink-0 text-sm font-semibold tabular-nums">{fill(labels.percent, { n: f.percent })}</p>
          </div>
          {/* Moves with the pages read, then with the documents read */}
          <Progress value={f.percent} aria-label={f.filename} />
          <ul className="space-y-2">
            <Step state={f.opened} labels={labels}>{f.pages ? fill(labels.openedPages, { n: f.pages }) : labels.opened}</Step>
            {f.finding && (
              <Step state={f.finding} labels={labels}>
                {f.finding === "done" ? fill(labels.found, { n: f.pages ?? f.pages_read })
                  : f.finding === "failed" ? labels.findingFailed
                  : f.finding === "running" && f.pages && f.pages_read >= f.pages ? fill(labels.findingEnd, { total: f.pages })
                  : f.finding === "running" && f.pages ? fill(labels.finding, { n: Math.min(f.pages_read, f.pages), total: f.pages })
                  : labels.findingWait}
                {f.found.length > 0 && (
                  <ul className="mt-2 grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
                    {f.found.map((d) => (
                      <Step key={d.doc_type} state="done" labels={labels}>{typeName(d.doc_type)} · {fill(labels.seenOn, { n: d.page })}</Step>
                    ))}
                  </ul>
                )}
              </Step>
            )}
            {f.documents.length > 0 ? (
              <Step state={count(f.documents) === f.documents.length ? "done" : "running"} labels={labels}>
                {fill(labels.reading, { n: count(f.documents), total: f.documents.length })}
                <ul className="mt-2 grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
                  {f.documents.map((d) => (
                    <Step key={d.id} state={d.state} labels={labels}>
                      {typeName(d.doc_type)}{d.page ? ` · ${fill(labels.seenOn, { n: d.page })}` : ""}
                    </Step>
                  ))}
                </ul>
              </Step>
            ) : (
              progress.running && f.finding && !ended(f.finding) && <Step state="waiting" labels={labels}>{labels.readingWait}</Step>
            )}
          </ul>
        </section>
      ))}
    </Panel>
  );
}

function Panel({ title, summary, value, children }: { title: string; summary?: string; value?: number; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-4 rounded-2xl border border-info/30 bg-info-soft/40 p-4">
      <div className="space-y-2">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="font-semibold">{title}</h3>
          {summary && <p role="status" className="text-sm text-muted-foreground">{summary}</p>}
        </div>
        {value !== undefined && <Progress value={value} aria-label={title} />}
      </div>
      {children}
    </section>
  );
}

function Step({ state, labels, children }: { state: StepState; labels: Labels; children: ReactNode }) {
  const Icon = ICON[state];
  return (
    <li className="flex items-start gap-2 text-[15px]">
      <Icon className={cn("mt-0.5 size-5 shrink-0", COLOUR[state])} role="img" aria-label={labels.states[state]} />
      <div className={cn("min-w-0 flex-1 break-words", state === "waiting" && "text-muted-foreground")}>{children}</div>
    </li>
  );
}
