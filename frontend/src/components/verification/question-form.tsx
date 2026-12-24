"use client";

import { AlertCircle, Loader2 } from "lucide-react";
import { startTransition, useActionState, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { answerQuestions, type ActionState } from "@/lib/evaluation-actions";
import type { Question } from "@/lib/evaluation-api";

const inputTypes: Record<string, string> = {
  valid_upto: "date",
  completion_date: "date",
  paid_at: "datetime-local",
  completed_value_inr: "number",
  paid_amount_inr: "number",
  max_turnover_inr: "number",
  total_commitments_inr: "number",
};
const YES_NO = ["qualifying_work", "payment_confirmed", "exemption_verified"];

/** The few things the AI couldn't read or judge. Answering them verifies the bidder again. */
export function QuestionForm({
  fields,
  questions,
  labels,
  errors,
}: {
  fields: Record<string, string>;
  questions: Question[];
  labels: { title: string; openFile: string; yes: string; no: string; save: string; fields: Record<string, string> };
  errors: Record<NonNullable<ActionState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(answerQuestions, {});
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const files = [...new Map(questions.map((q) => [q.document_id, q.filename]))];

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    startTransition(() => action(form));
  }

  return (
    <form onSubmit={submit} className="space-y-4 rounded-xl border-2 border-warning/50 p-4">
      <p className="font-medium">{labels.title}</p>
      {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
      {files.map(([documentId, filename]) => (
        <fieldset key={documentId} className="space-y-3">
          <legend className="text-sm text-muted-foreground">
            {filename}{" "}
            <a href={/\.(pdf|jpe?g|png)$/i.test(filename)
                ? `/${fields.locale}/officer/tenders/${fields.tender_id}/bids/${fields.bid_id}/documents/${documentId}`
                : `/api/documents/${documentId}/download?view=1`} target="_blank" rel="noopener" className="font-medium text-primary underline">
              {labels.openFile}
            </a>
          </legend>
          {questions.filter((q) => q.document_id === documentId).map(({ field }) => {
            const key = `q:${documentId}:${field}`;
            const set = (value: string) => setAnswers((old) => ({ ...old, [key]: value }));
            if (YES_NO.includes(field)) {
              return (
                <div key={field} role="group" aria-label={labels.fields[field]} className="flex flex-wrap items-center gap-2">
                  <span className="mr-2">{labels.fields[field]}</span>
                  <input type="hidden" name={key} value={answers[key] ?? ""} />
                  {(["true", "false"] as const).map((v) => (
                    <Button key={v} type="button" size="sm" aria-pressed={answers[key] === v}
                      variant={answers[key] === v ? "default" : "outline"} onClick={() => set(v)}>
                      {v === "true" ? labels.yes : labels.no}
                    </Button>
                  ))}
                </div>
              );
            }
            const type = inputTypes[field] ?? "text";
            return (
              <div key={field} className="max-w-sm space-y-1">
                <Label htmlFor={key}>{labels.fields[field] ?? field}</Label>
                <Input id={key} name={key} type={type} value={answers[key] ?? ""} onChange={(e) => set(e.target.value)}
                  min={type === "number" ? 0 : undefined} step={type === "number" ? "0.01" : undefined}
                  maxLength={type === "text" ? 300 : undefined} />
              </div>
            );
          })}
        </fieldset>
      ))}
      {state.error && (
        <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>{errors[state.error]} {state.detail}</span>
        </p>
      )}
      <Button type="submit" disabled={pending}>
        {pending && <Loader2 className="size-5 animate-spin" aria-hidden />}
        {labels.save}
      </Button>
    </form>
  );
}
