"use client";

import { FileDown, Loader2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { saveFile } from "@/lib/save-file";

const FORMATS = ["docx", "pdf"] as const;

/**
 * The letter to the bidder as Word (to edit) or PDF. `body` gives what is ticked in the popup,
 * or null when nothing is; without `body` it is the letter of the shortfall already saved.
 */
export function LetterDownloads({
  tenderId,
  bidId,
  body,
  labels,
}: {
  tenderId: string;
  bidId: string;
  body?: () => object | null;
  labels: { word: string; pdf: string; downloadFailed: string };
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function download(format: (typeof FORMATS)[number]) {
    const json = body?.();
    if (json === null) return; // the popup says what is missing
    setBusy(format);
    setProblem(null);
    try {
      const res = await fetch(`/api/tenders/${tenderId}/bids/${bidId}/shortfall/letter?format=${format}`,
        json ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(json) } : { cache: "no-store" });
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail);
      saveFile(await res.blob(), res.headers.get("content-disposition"), `Shortfall-Letter.${format}`);
    } catch (err) {
      setProblem((err instanceof Error && err.message) || labels.downloadFailed);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {FORMATS.map((format) => (
          <Button key={format} type="button" size="sm" variant="outline" className="border border-input" disabled={busy !== null} onClick={() => download(format)}>
            {busy === format ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <FileDown className="size-4" aria-hidden />}
            {format === "docx" ? labels.word : labels.pdf}
          </Button>
        ))}
      </div>
      {problem && <p role="alert" className="text-sm text-danger">{problem}</p>}
    </div>
  );
}
