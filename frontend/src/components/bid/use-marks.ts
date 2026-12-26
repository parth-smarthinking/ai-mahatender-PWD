"use client";

import { useEffect, useState } from "react";

import type { PageMark } from "./page-sheet";

export type MarkState = "none" | "looking" | "found" | "onlyWords" | "missing" | "failed";

/** Where these words are on one page, and in them the checked value itself. */
export function useMarks(documentId: string, page: number, words: string[], values: string[] = []): { marks: PageMark[]; state: MarkState } {
  const [answer, setAnswer] = useState<{ url: string; marks: PageMark[] | "failed" } | null>(null);
  const query = new URLSearchParams({ page: String(page) });
  for (const text of words.slice(0, 10)) query.append("words", text.slice(0, 1000));
  for (const text of values.slice(0, 10)) query.append("value", text.slice(0, 1000));
  const url = words.length + values.length > 0 ? `/api/documents/${documentId}/find?${query}` : null;

  useEffect(() => {
    if (!url) return;
    const stop = new AbortController();
    fetch(url, { cache: "no-store", signal: stop.signal })
      .then(async (res) => {
        if (!res.ok) throw new Error(res.statusText);
        const rows: { name: string; page: number; boxes: PageMark["boxes"] }[] = await res.json();
        const marked = rows.filter((row) => row.boxes.length > 0);
        const exact = marked.filter((row) => row.name.startsWith("value"));
        const around = marked.filter((row) => !row.name.startsWith("value"));
        const marks = [
          ...around.map((row, i) => ({ id: row.name, page: row.page, boxes: row.boxes, active: exact.length === 0 && i === 0 })),
          // One mark, so the page scrolls once: to the first of the values.
          ...(exact.length > 0 ? [{ id: "value", page, boxes: exact.flatMap((row) => row.boxes), active: true }] : []),
        ];
        setAnswer({ url, marks });
      })
      .catch(() => {
        if (!stop.signal.aborted) setAnswer({ url, marks: "failed" });
      });
    return () => stop.abort();
  }, [url, page]);

  const found = answer?.url === url ? answer?.marks ?? null : null; // null: still looking
  const marks = Array.isArray(found) ? found : [];
  const state: MarkState = !url ? "none"
    : found === null ? "looking"
    : found === "failed" ? "failed"
    : marks.length === 0 ? "missing"
    : values.length > 0 && !marks.some((m) => m.id === "value") ? "onlyWords" : "found";
  return { marks, state };
}
