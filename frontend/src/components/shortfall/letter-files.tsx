"use client";

import { useState } from "react";

import { saveFile } from "@/lib/save-file";

const FORMATS = ["docx", "pdf"] as const;

/**
 * The letter to the bidder as Word (to edit) or PDF. `body` gives what is ticked in the form,
 * or null when nothing is; without `body` it is the letter of the shortfall already saved.
 */
export function LetterFiles({
  tenderId,
  bidId,
  body,
  labels,
  onProblem,
}: {
  tenderId: string;
  bidId: string;
  body?: () => object | null;
  labels: { word: string; pdf: string; downloadFailed: string };
  onProblem: (text: string | null) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);

  async function download(format: (typeof FORMATS)[number]) {
    const json = body?.();
    if (json === null) return; // the form says what is missing
    setBusy(format);
    onProblem(null);
    try {
      const res = await fetch(`/api/tenders/${tenderId}/bids/${bidId}/shortfall/letter?format=${format}`,
        json ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(json) } : { cache: "no-store" });
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail);
      saveFile(await res.blob(), res.headers.get("content-disposition"), `Shortfall-Letter.${format}`);
    } catch (err) {
      onProblem((err instanceof Error && err.message) || labels.downloadFailed);
    } finally {
      setBusy(null);
    }
  }

  return FORMATS.map((format) => (
    <button key={format} type="button" className="rg-btn2 bd-letterButton" disabled={busy !== null} aria-busy={busy === format} onClick={() => download(format)}>
      {format === "docx" ? labels.word : labels.pdf}
    </button>
  ));
}
