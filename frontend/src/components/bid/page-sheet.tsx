"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

/** Words to mark in yellow: [left, top, right, bottom] of each line, as shares (0-1) of the page. */
export interface PageMark {
  id: string;
  page: number;
  boxes: [number, number, number, number][];
  active: boolean;
  unsure?: boolean; // the AI could not read it well: a red dashed line around it
}

/**
 * Exactly one page of a document, as a picture made by our own server, with words marked. A
 * browser's PDF viewer does not always jump to the page it is asked for.
 */
export function PageSheet({
  documentId,
  page,
  marks = [],
  label,
  failedText,
  loadingText,
  zoom = 100,
  className,
}: {
  documentId: string;
  page: number;
  marks?: PageMark[];
  label: string; // "Page 3"
  failedText: string;
  loadingText: string;
  zoom?: number; // percent of the width
  className?: string;
}) {
  // What became of which page: another page starts from the beginning
  const [seen, setSeen] = useState<{ page: number; state: "ready" | "failed" } | null>(null);
  const state = seen?.page === page ? seen.state : "loading";
  // The page's HTML asks for the picture before React listens for onLoad: it may be here already.
  const arrived = useCallback((picture: HTMLImageElement | null) => {
    if (picture?.complete) setSeen({ page, state: picture.naturalWidth > 0 ? "ready" : "failed" });
  }, [page]);
  return (
    <div className={cn("bd-sheet", className)} style={{ width: `${zoom}%` }} data-state={state}>
      {state === "loading" && <p role="status" className="bd-sheetSays">{loadingText}</p>}
      {state === "failed" ? (
        <p role="alert" className="bd-sheetSays">{failedText}</p>
      ) : (
        <>
          {/* A private, per-user picture: next/image would cache it on the server. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img key={page} ref={arrived} src={`/api/documents/${documentId}/pages/${page}`} alt={label} className="block w-full"
            onLoad={() => setSeen({ page, state: "ready" })} onError={() => setSeen({ page, state: "failed" })} />
          {state === "ready" && marks.filter((m) => m.page === page).map((m) => <Mark key={m.id} mark={m} />)}
        </>
      )}
    </div>
  );
}

const ROOM = 0.004; // a little space around the words

/** One value's words. The chosen one is brought into view: only inside the page's own box if it
 *  has one, so that the window stays where it is. */
function Mark({ mark }: { mark: PageMark }) {
  const first = useRef<HTMLSpanElement>(null);
  const { active } = mark;
  useEffect(() => {
    if (!active || !first.current) return;
    const box = first.current.closest("[data-page-box]");
    if (!box) {
      first.current.scrollIntoView({ block: "nearest", behavior: "smooth" });
      return;
    }
    const at = first.current.getBoundingClientRect();
    const from = box.getBoundingClientRect();
    box.scrollTo({ top: box.scrollTop + at.top - from.top - 96, left: box.scrollLeft + at.left - from.left - 96, behavior: "smooth" });
  }, [active]);
  return mark.boxes.map(([left, top, right, bottom], i) => (
    <span key={i} ref={i === 0 ? first : undefined} aria-hidden className="bd-mark" data-active={active} data-unsure={mark.unsure}
      style={{
        left: `${100 * (left - ROOM)}%`, top: `${100 * (top - ROOM)}%`,
        width: `${100 * (right - left + 2 * ROOM)}%`, height: `${100 * (bottom - top + 2 * ROOM)}%`,
      }} />
  ));
}
