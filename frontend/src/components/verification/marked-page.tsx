"use client";

import { Highlighter, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

import { PageView, type PageMark } from "@/components/verification/page-view";
import { fill } from "@/lib/format";

export type MarkLabels = Record<"looking" | "notMarked" | "unavailable" | "matched" | "onlyWords", string>;

/**
 * One page of a document with the matched words marked in yellow, and in them the checked
 * value itself in a stronger yellow. Give it a new `key` for another page or other words.
 */
export function MarkedPage({
  documentId,
  page,
  words,
  values = [],
  labels,
  pageLabels,
}: {
  documentId: string;
  page: number;
  words: string[];
  values?: string[];
  labels: MarkLabels;
  pageLabels: React.ComponentProps<typeof PageView>["labels"];
}) {
  const [found, setFound] = useState<PageMark[] | "failed" | null>(null); // null: still looking
  const query = new URLSearchParams({ page: String(page) });
  // An empty text is no text to look for: the server refuses the whole question because of one.
  for (const text of words.filter((t) => t.trim()).slice(0, 10)) query.append("words", text.slice(0, 1000));
  for (const text of values.filter((t) => t.trim()).slice(0, 10)) query.append("value", text.slice(0, 1000));
  const url = query.has("words") || query.has("value") ? `/api/documents/${documentId}/find?${query}` : null;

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
        setFound([
          ...around.map((row, i) => ({ id: row.name, page: row.page, boxes: row.boxes, active: exact.length === 0 && i === 0 })),
          // One mark, so the page scrolls once: to the first of the values.
          ...(exact.length > 0 ? [{ id: "value", page, boxes: exact.flatMap((row) => row.boxes), active: true }] : []),
        ]);
      })
      .catch(() => {
        if (!stop.signal.aborted) setFound("failed");
      });
    return () => stop.abort();
  }, [url, page]);

  return (
    <div className="space-y-2">
      {url && (
        <p role="status" className="flex items-start gap-2 text-sm text-muted-foreground">
          {found === null ? <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin" aria-hidden />
            : <Highlighter className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />}
          {found === null ? labels.looking
            : found === "failed" ? labels.unavailable
            : found.length === 0 ? fill(labels.notMarked, { n: page })
            : fill(values.length > 0 && !found.some((m) => m.id === "value") ? labels.onlyWords : labels.matched, { n: page })}
        </p>
      )}
      <PageView documentId={documentId} page={page} labels={pageLabels} marks={Array.isArray(found) ? found : []} />
    </div>
  );
}
