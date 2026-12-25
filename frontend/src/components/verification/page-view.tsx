"use client";

import { ChevronLeft, ChevronRight, Loader2, ZoomIn, ZoomOut } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

const TRIES = 3; // a connection that dropped for a moment must not hide the page
const ZOOMS = [100, 150, 200, 300];

/** Words to mark in yellow: [left, top, right, bottom] of each line, as shares (0-1) of the page. */
export interface PageMark {
  id: string;
  page: number;
  boxes: [number, number, number, number][];
  active: boolean;
}

/**
 * Exactly one page of a document, as a picture made by our own server. A browser's PDF viewer
 * does not always jump to the page it is asked for. Give it a new `key` for another page.
 */
export function PageView({
  documentId,
  page,
  labels,
  marks = [],
}: {
  documentId: string;
  page: number;
  labels: { page: string; previous: string; next: string; larger: string; smaller: string; failed: string };
  marks?: PageMark[];
}) {
  const [shown, setShown] = useState(page);
  const [zoom, setZoom] = useState(0);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [tried, setTried] = useState(1);
  const go = (n: number) => { setShown(n); setState("loading"); setTried(1); };
  const failed = useCallback(() => (tried < TRIES ? setTried(tried + 1) : setState("failed")), [tried]);
  // The page's HTML asks for the picture before React listens for onLoad: it may be here already.
  const arrived = useCallback((picture: HTMLImageElement | null) => {
    if (!picture?.complete) return;
    if (picture.naturalWidth > 0) setState("ready");
    else failed();
  }, [failed]);
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <div className="flex flex-wrap items-center gap-1 border-b p-1.5">
        <Button type="button" size="sm" variant="ghost" aria-label={labels.previous} disabled={shown <= 1} onClick={() => go(shown - 1)}>
          <ChevronLeft className="size-4" aria-hidden />
        </Button>
        <span className="min-w-20 text-center text-sm font-medium" aria-live="polite">{fill(labels.page, { n: shown })}</span>
        <Button type="button" size="sm" variant="ghost" aria-label={labels.next} disabled={state === "failed"} onClick={() => go(shown + 1)}>
          <ChevronRight className="size-4" aria-hidden />
        </Button>
        {shown !== page && (
          <Button type="button" size="sm" variant="outline" onClick={() => go(page)}>{fill(labels.page, { n: page })}</Button>
        )}
        <span className="flex-1" />
        <Button type="button" size="sm" variant="ghost" aria-label={labels.smaller} disabled={zoom === 0} onClick={() => setZoom(zoom - 1)}>
          <ZoomOut className="size-4" aria-hidden />
        </Button>
        <Button type="button" size="sm" variant="ghost" aria-label={labels.larger} disabled={zoom === ZOOMS.length - 1} onClick={() => setZoom(zoom + 1)}>
          <ZoomIn className="size-4" aria-hidden />
        </Button>
      </div>
      <div data-page-box className="relative h-[75vh] min-h-96 overflow-auto bg-muted/40">
        {state === "loading" && <Loader2 className="absolute top-6 left-1/2 size-6 -translate-x-1/2 animate-spin text-muted-foreground" aria-hidden />}
        {state === "failed" ? (
          <p role="alert" className="p-6 text-center text-muted-foreground">{labels.failed}</p>
        ) : (
          // A private, per-user picture: next/image would cache it on the server.
          <div className="relative" style={{ width: `${ZOOMS[zoom]}%` }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img key={`${shown} ${tried}`} ref={arrived} src={`/api/documents/${documentId}/pages/${shown}${tried > 1 ? `?try=${tried}` : ""}`} alt={fill(labels.page, { n: shown })} className="block w-full max-w-none"
              onLoad={() => setState("ready")} onError={failed} />
            {state === "ready" && marks.filter((m) => m.page === shown).map((m) => <Mark key={m.id} mark={m} />)}
          </div>
        )}
      </div>
    </div>
  );
}

const ROOM = 0.004; // a little space around the words

/** One value's words. The chosen one is stronger, and is scrolled into view: only inside the
 *  page's own box, so that the window stays where it is. */
function Mark({ mark }: { mark: PageMark }) {
  const first = useRef<HTMLSpanElement>(null);
  const { active } = mark;
  useEffect(() => {
    const box = first.current?.closest("[data-page-box]");
    if (!active || !first.current || !box) return;
    const at = first.current.getBoundingClientRect();
    const from = box.getBoundingClientRect();
    box.scrollTo({ top: box.scrollTop + at.top - from.top - 96, left: box.scrollLeft + at.left - from.left - 96, behavior: "smooth" });
  }, [active]);
  return mark.boxes.map(([left, top, right, bottom], i) => (
    <span key={i} ref={i === 0 ? first : undefined} aria-hidden data-mark={mark.id}
      className={cn("pointer-events-none absolute rounded-[2px] mix-blend-multiply", active ? "bg-yellow-300 ring-2 ring-yellow-500" : "bg-yellow-200")}
      style={{
        left: `${100 * (left - ROOM)}%`, top: `${100 * (top - ROOM)}%`,
        width: `${100 * (right - left + 2 * ROOM)}%`, height: `${100 * (bottom - top + 2 * ROOM)}%`,
      }} />
  ));
}
