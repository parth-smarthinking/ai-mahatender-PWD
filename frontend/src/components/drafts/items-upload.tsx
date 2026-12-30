"use client";

import { useRef, useState } from "react";

import { formatPaise, type ItemRow } from "@/lib/draft-items";
import { fill } from "@/lib/format";

import { DraftIcon } from "./icons";

type NoteKind = "left_out" | "no_description" | "no_quantity" | "no_unit" | "no_rate" | "too_long" | "letters" | "amount_differs" | "other_tables";

export interface ItemsUploadLabels {
  button: string;
  reading: string;
  hint: string;
  ask: string; // "{n} items were read from {file}. The table already has items."
  replace: string;
  addAfter: string;
  cancel: string;
  done: string; // "{n} items were put in from {file}. Check them, then save."
  total: string; // "Total worked out: {total}."
  same: string;
  differs: string; // "The file says {file}."
  look: string;
  signedOut: string;
  failed: string;
  notes: Record<NoteKind, string>; // with {item} and {text}
}

interface Found {
  rows: ItemRow[];
  notes: { kind: NoteKind; item: number | null; text: string }[];
  total: string;
  file_total: string | null;
}

/**
 * Fills a table of Schedule B from the officer's Excel file. The rows are only put into the
 * form: the officer checks them, corrects any, and saves. What was not clear in the file is listed.
 */
export function ItemsUpload({ count, onRows, labels }: { count: number; onRows: (rows: ItemRow[], replace: boolean) => void; labels: ItemsUploadLabels }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // `first`: how many items stood in the table before these, so the notes name the right row
  const [found, setFound] = useState<(Found & { file: string; first: number | null }) | null>(null);

  async function read(file: File) {
    setBusy(true);
    setError(null);
    setFound(null);
    try {
      const body = new FormData();
      body.append("file", file);
      const res = await fetch("/api/drafts/read-items", { method: "POST", body });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data) {
        setError(res.status === 401 ? labels.signedOut : typeof data?.detail === "string" ? data.detail : labels.failed);
        return;
      }
      const next = data as Found;
      if (count === 0) onRows(next.rows, true);
      setFound({ ...next, file: file.name, first: count === 0 ? 0 : null });
    } catch {
      setError(labels.failed);
    } finally {
      setBusy(false);
    }
  }

  function put(replace: boolean) {
    if (!found) return;
    onRows(found.rows, replace);
    setFound({ ...found, first: replace ? 0 : count });
  }

  const same = found?.file_total != null && Math.abs(Number(found.file_total) - Number(found.total)) <= 1;

  return (
    <div className="flex flex-col gap-2 pt-2">
      <input
        ref={input}
        suppressHydrationWarning
        type="file"
        accept=".xls,.xlsx"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // the same file can be chosen again after a correction
          if (file) void read(file);
        }}
      />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <button type="button" disabled={busy} onClick={() => input.current?.click()} className="pk-btn">
          <DraftIcon name="upload" /> {busy ? labels.reading : labels.button}
        </button>
        <span className="pk-hint flex-1 basis-64">{labels.hint}</span>
      </div>
      {error && (
        <p role="alert" className="pk-note pk-note-red">
          <DraftIcon name="warning" /> {error}
        </p>
      )}
      {found && found.first === null && (
        <div role="status" className="pk-note pk-note-info flex-col gap-2.5">
          <p className="break-words">{fill(labels.ask, { n: found.rows.length, file: found.file })}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => put(true)} className="pk-btn2 dr-low">{labels.replace}</button>
            <button type="button" onClick={() => put(false)} className="pk-btn2 dr-low">{labels.addAfter}</button>
            <button type="button" onClick={() => setFound(null)} className="pk-btn2 dr-low">{labels.cancel}</button>
          </div>
        </div>
      )}
      {found && found.first !== null && (
        <div role="status" className="pk-note pk-note-info flex-col gap-1.5">
          <p className="break-words">
            <b>{fill(labels.done, { n: found.rows.length, file: found.file })}</b>
          </p>
          <p>
            {fill(labels.total, { total: formatPaise(Number(found.total)) })}{" "}
            {found.file_total != null && (same ? labels.same : <b className="text-danger">{fill(labels.differs, { file: formatPaise(Number(found.file_total)) })}</b>)}
          </p>
          {found.notes.length > 0 && (
            <>
              <p className="font-semibold">{labels.look}</p>
              <ul className="flex max-h-56 w-full list-disc flex-col gap-1 overflow-y-auto pl-5 break-words">
                {found.notes.map((n, i) => (
                  <li key={i}>{fill(labels.notes[n.kind], { item: (n.item ?? 0) + (found.first ?? 0), text: n.text })}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  );
}
