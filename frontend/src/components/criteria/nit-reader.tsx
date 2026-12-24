"use client";

import { AlertCircle, FileText, Loader2, ScanText } from "lucide-react";
import { useRouter } from "next/navigation";
import { useActionState, useState } from "react";

import { useConfirmSubmit } from "@/components/confirm-dialog";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { startNitRead, type ActionState } from "@/lib/evaluation-actions";

const POLL_MS = 2500;
const GIVE_UP_MS = 3 * 60 * 1000;

/**
 * "Read criteria from the NIT" (feature A).
 * 1. A Server Action asks the backend to start the AI job (202 + job id).
 * 2. We poll /api/jobs/{id} every 2.5 s (the AI takes 20-40 s), showing its progress.
 * 3. When it has succeeded, we put the job id in the URL (?nit_job=...) and refresh: the
 *    server page then reads the job's result (mismatches, criteria to verify) and shows it.
 *    Keeping it in the URL means the summary survives a reload and can be linked to.
 */
export function NitReader({
  locale,
  tenderId,
  hasCriteria,
  labels,
  errors,
}: {
  locale: Locale;
  tenderId: string;
  hasCriteria: boolean;
  labels: { button: string; confirm: string; reading: string; failed: string };
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const router = useRouter();
  const [progress, setProgress] = useState(0);

  const [state, action, pending] = useActionState(async (prev: ActionState, formData: FormData): Promise<ActionState> => {
    const started = await startNitRead(prev, formData);
    if (!started.jobId) return started;
    setProgress(5);
    const deadline = Date.now() + GIVE_UP_MS;
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, POLL_MS));
      const res = await fetch(`/api/jobs/${started.jobId}`);
      if (!res.ok) continue; // a hiccup: try again on the next tick
      const job: { status: string; progress: number; error: string | null } = await res.json();
      setProgress(job.progress);
      if (job.status === "succeeded") {
        router.replace(`/${locale}/officer/tenders/${tenderId}/criteria?nit_job=${started.jobId}`);
        router.refresh();
        return { ok: true };
      }
      if (job.status === "failed") return { error: "conflict", detail: `${labels.failed} ${job.error ?? ""}`.trim() };
    }
    return { error: "offline" };
  }, {});

  const askFirst = useConfirmSubmit(hasCriteria ? { title: labels.button, message: labels.confirm, action: labels.button } : null);
  return (
    <form
      action={action}
      onSubmit={askFirst}
      className="space-y-3"
    >
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="tender_id" value={tenderId} />
      <Button type="submit" size="lg" disabled={pending}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <ScanText className="size-5" aria-hidden />}
        {labels.button}
      </Button>
      {pending && (
        <div role="status" className="max-w-md space-y-2">
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <FileText className="size-4" aria-hidden />
            {labels.reading}
          </p>
          <div className="h-2 overflow-hidden rounded-full bg-muted">
            <div className="h-full bg-primary transition-all duration-700" style={{ width: `${Math.max(progress, 5)}%` }} />
          </div>
        </div>
      )}
      {state.error && (
        <p role="alert" className="flex max-w-xl items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            {errors[state.error]}
            {state.detail && <span className="block font-medium">{state.detail}</span>}
          </span>
        </p>
      )}
    </form>
  );
}
