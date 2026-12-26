"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import type { Dictionary } from "@/i18n/dictionaries";
import { fill } from "@/lib/format";

/** A file the bidder sent for one of the documents asked for; no `item`: an additional one.
 *  It is stored and checked, not read by the AI. */
export function ItemUpload({ tenderId, bidId, item, name, labels }: {
  tenderId: string;
  bidId: string;
  item?: number;
  name: string;
  labels: Dictionary["upload"];
}) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function send(file: File) {
    const form = new FormData();
    form.set("file", file);
    form.set("tenderId", tenderId);
    form.set("bidId", bidId);
    form.set("shortfall", "1");
    if (item !== undefined) form.set("item", String(item));
    setProblem(null);
    setBusy(labels.uploading);
    try {
      const res = await fetch("/api/uploads", { method: "POST", body: form });
      const body: { job_id?: string; detail?: string } = await res.json().catch(() => ({}));
      if (res.status === 422 && body.detail) return setProblem(fill(labels.errors.rejected, { detail: body.detail }));
      if (res.status !== 201 || !body.job_id) return setProblem(body.detail ?? labels.errors.failed);
      setBusy(labels.checking);
      setProblem(await checked(body.job_id));
      router.refresh();
    } catch {
      setProblem(labels.errors.failed);
    } finally {
      setBusy(null);
    }
  }

  /** Follows the background check; the problem it found, if any. */
  async function checked(job: string): Promise<string | null> {
    for (let i = 0; i < 60; i++) {
      await new Promise((r) => setTimeout(r, 1000));
      const res = await fetch(`/api/jobs/${job}`);
      if (!res.ok) break;
      const now: { status: string; result?: { readable?: boolean } } = await res.json();
      if (now.status === "failed" || (now.status === "succeeded" && now.result?.readable === false)) return labels.errors.inspection;
      if (now.status === "succeeded") return null;
    }
    return labels.errors.status;
  }

  return (
    <>
      <button type="button" className="rg-btn2 bd-mini" disabled={busy !== null} aria-busy={busy !== null} aria-label={`${labels.button}: ${name}`} onClick={() => input.current?.click()}>
        {busy ?? labels.button}
      </button>
      <input ref={input} suppressHydrationWarning type="file" hidden accept=".pdf,.xlsx,.jpg,.jpeg,.png"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) void send(file);
          e.target.value = ""; // allow choosing the same file again
        }} />
      {problem && <p role="alert" className="bd-refused basis-full">{problem}</p>}
    </>
  );
}
