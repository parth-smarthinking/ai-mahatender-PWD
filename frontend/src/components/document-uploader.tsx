"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { fill } from "@/lib/format";

type Phase =
  | { name: "idle" }
  | { name: "uploading"; pct: number }
  | { name: "checking" }
  | { name: "done" }
  | { name: "error"; message: string };

/**
 * Upload one file to a tender (or to a bid), then follow the backend's background check.
 *
 * 1. XMLHttpRequest, not fetch: only XHR reports upload progress (the % bar).
 * 2. The backend answers at once with a job id; the real inspection runs in the worker.
 * 3. We poll /api/jobs/{id} every second until it succeeds or fails ("polling").
 * 4. router.refresh() then re-renders the server page, so the new file appears with its result.
 */
export function DocumentUploader({
  tenderId,
  bidId,
  docTypes,
  labels,
  onBusyChange,
  shortfall = false,
  compact = false,
}: {
  tenderId: string;
  bidId?: string;
  // A remaining document of a shortfall: stored, not read by the AI. The list then names the
  // documents asked for ("0", "1"...) and "other"; the backend works out the type.
  shortfall?: boolean;
  // One inline row (label, list, button) with no hint line; progress shows only while busy.
  compact?: boolean;
  docTypes: { value: string; label: string }[];
  onBusyChange?: (busy: boolean) => void;
  labels: {
    button: string;
    docType: string;
    uploading: string;
    checking: string;
    done: string;
    hint: string;
    errors: { rejected: string; failed: string; inspection: string; status: string };
  };
}) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [docType, setDocType] = useState(docTypes[0]?.value ?? "");
  const [phase, setPhase] = useState<Phase>({ name: "idle" });
  const busy = phase.name === "uploading" || phase.name === "checking";

  function finish(next: Phase) {
    setPhase(next);
    onBusyChange?.(false);
  }

  async function followJob(jobId: string) {
    setPhase({ name: "checking" });
    try {
      for (let i = 0; i < 60; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        const res = await fetch(`/api/jobs/${jobId}`);
        if (!res.ok) break;
        const job: { status: string; result?: { readable?: boolean } } = await res.json();
        if (job.status === "succeeded" && job.result?.readable !== false) {
          finish({ name: "done" });
          return;
        }
        if (job.status === "succeeded" || job.status === "failed") {
          finish({ name: "error", message: labels.errors.inspection });
          return;
        }
      }
    } catch {
      // The upload was accepted. Refresh the list so its actual status can be followed there.
    } finally {
      router.refresh();
    }
    finish({ name: "error", message: labels.errors.status });
  }

  function upload(file: File) {
    const form = new FormData();
    form.append("file", file);
    form.append("tenderId", tenderId);
    if (bidId) form.append("bidId", bidId);
    if (shortfall) {
      form.append("shortfall", "1");
      if (docType !== "other") form.append("item", docType);
    } else if (docType) {
      form.append("docType", docType);
    }

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/uploads");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) setPhase({ name: "uploading", pct: Math.round((e.loaded / e.total) * 100) });
    };
    xhr.onload = () => {
      let body: { job_id?: string; detail?: string } = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* not JSON */
      }
      if (xhr.status === 201 && body.job_id) {
        void followJob(body.job_id);
      } else if (xhr.status === 422 && body.detail) {
        finish({ name: "error", message: fill(labels.errors.rejected, { detail: body.detail }) });
      } else {
        finish({ name: "error", message: labels.errors.failed });
      }
    };
    xhr.onerror = () => finish({ name: "error", message: labels.errors.failed });
    onBusyChange?.(true);
    setPhase({ name: "uploading", pct: 0 });
    xhr.send(form);
  }

  return (
    <div className="flex flex-col gap-1.5">
      <div className={compact ? "flex flex-wrap items-center gap-2" : "flex flex-wrap items-end gap-2.5"}>
        <label className={compact ? "flex items-center gap-2 text-[0.8125rem] text-muted-foreground" : "rg-field flex-[0_1_18rem]"}>
          {labels.docType}
          <select suppressHydrationWarning value={docType} onChange={(e) => setDocType(e.target.value)} disabled={busy} className="rg-input w-auto max-w-full bg-card">
            {docTypes.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <button suppressHydrationWarning type="button" disabled={busy} onClick={() => input.current?.click()} className="rg-btn2 h-9">
          {labels.button}
        </button>
        <input suppressHydrationWarning
          ref={input}
          type="file"
          hidden
          accept={`.pdf,.xlsx,.jpg,.jpeg,.png${!bidId && docType === "boq" ? ",.xls" : ""}`}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) upload(f);
            e.target.value = ""; // allow choosing the same file again
          }}
        />
      </div>
      <div aria-live="polite" className="text-[0.75rem] text-muted-foreground">
        {phase.name === "idle" && !compact && labels.hint}
        {phase.name === "uploading" && `${labels.uploading} ${phase.pct}%`}
        {phase.name === "checking" && labels.checking}
        {phase.name === "done" && <span className="font-semibold text-success">{labels.done}</span>}
        {phase.name === "error" && (
          <span role="alert" className="font-semibold text-danger">
            {phase.message}
          </span>
        )}
      </div>
    </div>
  );
}
