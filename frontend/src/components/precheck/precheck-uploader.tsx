"use client";

import { AlertCircle, Loader2, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { fill } from "@/lib/format";

import { Button } from "../ui/button";

/**
 * Add files to a pre-check. Several at once: a bid has 8-10 documents. They go up one after
 * another (simpler to follow, and the backend reads each in the background anyway). The
 * document type is optional: the AI recognises the document if it is left on "Detect".
 */
export function PrecheckUploader({
  precheckId,
  docTypes,
  labels,
}: {
  precheckId: string;
  docTypes: { value: string; label: string }[];
  labels: { button: string; docType: string; detect: string; uploading: string; hint: string; failed: string };
}) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [docType, setDocType] = useState("");
  const [busy, setBusy] = useState<{ done: number; total: number } | null>(null);
  const [errors, setErrors] = useState<string[]>([]);

  async function upload(files: FileList) {
    const list = Array.from(files);
    const failed: string[] = [];
    setErrors([]);
    for (const [i, file] of list.entries()) {
      setBusy({ done: i + 1, total: list.length });
      const form = new FormData();
      form.append("file", file);
      form.append("precheckId", precheckId);
      if (docType) form.append("docType", docType);
      try {
        const res = await fetch("/api/uploads", { method: "POST", body: form });
        if (!res.ok) {
          const body: { detail?: string } = await res.json().catch(() => ({}));
          failed.push(`${file.name}: ${body.detail ?? labels.failed}`);
        }
      } catch {
        failed.push(`${file.name}: ${labels.failed}`);
      }
    }
    setBusy(null);
    setErrors(failed);
    if (input.current) input.current.value = "";
    router.refresh(); // the server page lists the new files and starts checking them
  }

  return (
    <div className="space-y-3 rounded-2xl border-2 border-dashed p-5">
      <div className="flex flex-wrap items-end gap-3">
        <label className="w-full min-w-0 space-y-1.5 sm:w-auto">
          <span className="block text-sm font-medium">{labels.docType}</span>
          <select suppressHydrationWarning
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            disabled={!!busy}
            className="h-11 w-full max-w-full rounded-lg border bg-background px-3 text-[15px] sm:w-auto"
          >
            <option value="">{labels.detect}</option>
            {docTypes.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <input suppressHydrationWarning
          ref={input}
          type="file"
          multiple
          accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/*"
          className="sr-only"
          id={`precheck-files-${precheckId}`}
          onChange={(e) => e.target.files?.length && upload(e.target.files)}
        />
        <Button type="button" size="lg" disabled={!!busy} onClick={() => input.current?.click()}>
          {busy ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Upload className="size-5" aria-hidden />}
          {busy ? fill(labels.uploading, { n: busy.done, total: busy.total }) : labels.button}
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">{labels.hint}</p>
      {errors.length > 0 && (
        <ul role="alert" className="space-y-1 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          {errors.map((e) => (
            <li key={e} className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              {e}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
