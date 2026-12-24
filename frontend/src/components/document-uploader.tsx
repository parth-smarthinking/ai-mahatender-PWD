"use client";

import { AlertCircle, CircleCheck, Loader2, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { fill } from "@/lib/format";

import { Button } from "./ui/button";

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
    <div className={compact ? "space-y-1" : "space-y-2"}>
      <div className="flex flex-wrap items-center gap-2">
        <label className={compact ? "text-sm text-muted-foreground" : "text-sm font-medium"} htmlFor={`doctype-${bidId ?? tenderId}`}>
          {labels.docType}
          {compact && ":"}
        </label>
        <select suppressHydrationWarning
          id={`doctype-${bidId ?? tenderId}`}
          value={docType}
          onChange={(e) => setDocType(e.target.value)}
          disabled={busy}
          className={
            compact
              ? "h-9 max-w-full rounded-lg border border-primary/70 bg-card px-3 text-sm shadow-xs"
              : "h-10 max-w-full rounded-md border bg-card px-3 text-sm"
          }
        >
          {docTypes.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
        <Button type="button" variant="outline" size={compact ? "sm" : "default"} disabled={busy}
          className={compact ? "bg-card shadow-sm" : undefined} onClick={() => input.current?.click()}>
          {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Upload className="size-4" aria-hidden />}
          {labels.button}
        </Button>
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

      <div aria-live="polite" className={compact ? "text-xs" : "text-sm"}>
        {phase.name === "idle" && !compact && <p className="text-muted-foreground">{labels.hint}</p>}
        {phase.name === "uploading" && (
          <div className="space-y-1">
            <p className="text-muted-foreground">
              {labels.uploading} {phase.pct}%
            </p>
            <div className="h-1.5 max-w-xs overflow-hidden rounded-full bg-muted">
              <div className="h-full bg-primary transition-[width]" style={{ width: `${phase.pct}%` }} />
            </div>
          </div>
        )}
        {phase.name === "checking" && (
          <p className="flex items-center gap-1.5 text-info">
            <Loader2 className="size-4 animate-spin" aria-hidden />
            {labels.checking}
          </p>
        )}
        {phase.name === "done" && (
          <p className="flex items-center gap-1.5 text-success">
            <CircleCheck className="size-4" aria-hidden />
            {labels.done}
          </p>
        )}
        {phase.name === "error" && (
          <p role="alert" className="flex items-start gap-1.5 text-danger">
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {phase.message}
          </p>
        )}
      </div>
    </div>
  );
}
