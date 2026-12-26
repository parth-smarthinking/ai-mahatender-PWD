"use client";

import { useState } from "react";

import type { Dictionary } from "@/i18n/dictionaries";
import { fill } from "@/lib/format";

import { BidIcon } from "./icons";
import { PageSheet } from "./page-sheet";
import { useMarks } from "./use-marks";

const ZOOMS = [100, 150, 200, 300];

/**
 * The document beside the results, open on the page that matters with the words in yellow.
 * Give it a new `key` for another place.
 */
export function SidePage({
  documentId,
  page,
  pages,
  title,
  href,
  words = [],
  values = [],
  board: b,
  viewer: v,
  pageOf,
}: {
  documentId: string;
  page: number;
  pages?: number; // of the file, if known
  title: string; // "ca_certificate.pdf · Page 3"
  href: string; // the same page in a tab of its own
  words?: string[];
  values?: string[];
  board: Dictionary["flow"]["board"];
  viewer: Dictionary["flow"]["viewer"];
  pageOf: string; // "Page {n} of {total}"
}) {
  const [shown, setShown] = useState(page);
  const [zoom, setZoom] = useState(0);
  const { marks, state } = useMarks(documentId, page, words, values);
  const label = pages ? fill(pageOf, { n: shown, total: pages }) : fill(b.bidderPage, { n: shown });
  const says = shown !== page ? null
    : state === "missing" ? fill(v.notMarked, { n: page })
    : state === "onlyWords" ? fill(v.onlyWords, { n: page })
    : state === "failed" ? v.unavailable
    : state === "looking" ? v.looking : null;
  return (
    <>
      <div className="flex items-center gap-2 text-[0.84375rem]">
        <BidIcon name="paper" size={17} stroke={1.8} className="text-[#64625d]" />
        <b className="min-w-0 flex-1 truncate font-semibold" title={title}>{title}</b>
        <a href={href} target="_blank" rel="noopener" className="rg-link text-[0.78125rem]">{b.newTab}</a>
      </div>
      <div className="bd-pagePanel">
        <div data-page-box className="bd-pageBox">
          <PageSheet documentId={documentId} page={shown} marks={marks} label={label} zoom={ZOOMS[zoom]} failedText={b.pageFailed} loadingText={v.opening} />
        </div>
        {says && <p role="status" className="bd-note">{says}</p>}
        <div className="flex flex-wrap items-center gap-2 text-[0.78125rem] text-[#64625d]">
          <button type="button" className="rg-btn2 bd-pageButton" aria-label={b.previous} disabled={shown <= 1} onClick={() => setShown(shown - 1)}>‹</button>
          <span aria-live="polite">{label}</span>
          <button type="button" className="rg-btn2 bd-pageButton" aria-label={b.next} disabled={pages !== undefined && shown >= pages} onClick={() => setShown(shown + 1)}>›</button>
          <span className="flex-1" />
          <button type="button" className="rg-btn2 bd-pageButton" disabled={zoom === 0} onClick={() => setZoom(zoom - 1)}>{b.smaller}</button>
          <button type="button" className="rg-btn2 bd-pageButton" disabled={zoom === ZOOMS.length - 1} onClick={() => setZoom(zoom + 1)}>{b.larger}</button>
        </div>
      </div>
    </>
  );
}
