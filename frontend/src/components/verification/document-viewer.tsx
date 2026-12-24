"use client";

import { Highlighter, Loader2, TriangleAlert } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { PageView, type PageMark } from "@/components/verification/page-view";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

export interface ReadDetail {
  name: string; // "title" (the document's own name) or the field, as in the backend's highlights
  label: string;
  value: ReactNode;
  page: number;
  check: boolean; // the AI was not sure
  note?: ReactNode; // how the value was corrected
}

interface Highlight {
  name: string;
  page: number;
  boxes: PageMark["boxes"];
}

/**
 * One document of a bidder: its pages, with the words the AI read marked in yellow, and the
 * list of what was read. A click on a detail shows its page and marks it more strongly.
 */
export function DocumentViewer({
  documentId,
  firstPage,
  details,
  labels,
  pageLabels,
}: {
  documentId: string;
  firstPage: number;
  details: ReadDetail[];
  labels: Record<"details" | "hint" | "looking" | "notMarked" | "unavailable" | "nothing" | "check", string>;
  pageLabels: React.ComponentProps<typeof PageView>["labels"];
}) {
  const [found, setFound] = useState<Map<string, Highlight> | "failed" | null>(null); // null: still looking
  const [active, setActive] = useState("title");
  // Every click opens the page again, also when the officer has turned to another one since.
  const [view, setView] = useState({ page: firstPage, turn: 0 });

  useEffect(() => {
    const stop = new AbortController();
    fetch(`/api/documents/${documentId}/highlights`, { cache: "no-store", signal: stop.signal })
      .then(async (res) => {
        if (!res.ok) throw new Error(res.statusText);
        const rows: Highlight[] = await res.json();
        setFound(new Map(rows.map((row) => [row.name, row])));
      })
      .catch(() => {
        if (!stop.signal.aborted) setFound("failed");
      });
    return () => stop.abort();
  }, [documentId]);

  const places = found instanceof Map ? found : new Map<string, Highlight>();
  const marks: PageMark[] = [...places.values()].map((h) => ({ id: h.name, page: h.page, boxes: h.boxes, active: h.name === active }));
  const missing = (name: string) => found instanceof Map && !places.get(name)?.boxes.length;

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(18rem,1fr)]">
      <PageView key={`${view.page}-${view.turn}`} documentId={documentId} page={view.page} labels={pageLabels} marks={marks} />
      <section className="space-y-3">
        <div className="space-y-1">
          <h2 className="flex items-center gap-2 text-lg font-semibold">
            <Highlighter className="size-5 text-warning" aria-hidden />{labels.details}
          </h2>
          <p className="text-sm text-muted-foreground">{details.length > 1 ? labels.hint : labels.nothing}</p>
          <p role="status" className="text-sm">
            {found === null && <span className="flex items-center gap-2 text-info"><Loader2 className="size-4 animate-spin" aria-hidden />{labels.looking}</span>}
            {found === "failed" && <span className="text-warning">{labels.unavailable}</span>}
          </p>
        </div>
        <ul className="space-y-2">
          {details.map((d) => (
            <li key={d.name}>
              <button suppressHydrationWarning type="button" aria-pressed={d.name === active}
                onClick={() => { setActive(d.name); setView((v) => ({ page: d.page, turn: v.turn + 1 })); }}
                className={cn(
                  "w-full space-y-1 rounded-xl border bg-card p-3 text-left transition-colors hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none",
                  d.name === active && "border-yellow-500 ring-1 ring-yellow-500",
                )}>
                <span className="flex items-baseline justify-between gap-2 text-sm text-muted-foreground">
                  {d.label}<span className="shrink-0">{fill(pageLabels.page, { n: d.page })}</span>
                </span>
                <span className="block text-[15px] font-medium break-words">{d.value}</span>
                {d.note && <span className="block text-sm text-info">{d.note}</span>}
                {d.check && <span className="flex items-center gap-1 text-sm text-warning"><TriangleAlert className="size-4" aria-hidden />{labels.check}</span>}
                {missing(d.name) && <span className="block text-sm text-muted-foreground">{fill(labels.notMarked, { n: d.page })}</span>}
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
