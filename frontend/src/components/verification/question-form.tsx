"use client";

import { startTransition, useActionState, useState, type FormEvent } from "react";

import { Refused, type ActionErrors } from "@/components/bid/bid-action";
import { answerQuestions } from "@/lib/evaluation-actions";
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
  errors: ActionErrors;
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
    <form onSubmit={submit} className="bd-questions">
      <span className="bd-over">{labels.title}</span>
      {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
      {files.map(([documentId, filename]) => (
        <fieldset key={documentId} className="flex flex-col gap-2">
          <legend className="mb-1 text-[0.75rem] text-[#64625d]">
            {filename}{" "}
            <a className="rg-link font-semibold" target="_blank" rel="noopener"
              href={/\.(pdf|jpe?g|png)$/i.test(filename)
                ? `/${fields.locale}/officer/tenders/${fields.tender_id}/bids/${fields.bid_id}/documents/${documentId}`
                : `/api/documents/${documentId}/download?view=1`}>
              {labels.openFile}
            </a>
          </legend>
          {questions.filter((q) => q.document_id === documentId).map(({ field }) => {
            const key = `q:${documentId}:${field}`;
            const set = (value: string) => setAnswers((old) => ({ ...old, [key]: value }));
            if (YES_NO.includes(field)) {
              return (
                <div key={field} role="group" aria-label={labels.fields[field]} className="flex flex-wrap items-center gap-2">
                  <span className="text-[0.75rem] font-bold text-[#3a3935]">{labels.fields[field]}</span>
                  <input type="hidden" name={key} value={answers[key] ?? ""} />
                  {(["true", "false"] as const).map((v) => (
                    <button key={v} type="button" aria-pressed={answers[key] === v} className={`${answers[key] === v ? "rg-btn3" : "rg-btn2"} bd-mini`} onClick={() => set(v)}>
                      {v === "true" ? labels.yes : labels.no}
                    </button>
                  ))}
                </div>
              );
            }
            const type = inputTypes[field] ?? "text";
            return (
              <label key={field} className="rg-field max-w-80" data-plain="true">
                {labels.fields[field] ?? field}
                <input name={key} type={type} value={answers[key] ?? ""} onChange={(e) => set(e.target.value)} className="rg-input"
                  min={type === "number" ? 0 : undefined} step={type === "number" ? "0.01" : undefined}
                  maxLength={type === "text" ? 300 : undefined} />
              </label>
            );
          })}
        </fieldset>
      ))}
      <Refused state={state} errors={errors} />
      <button type="submit" disabled={pending} aria-busy={pending} className="rg-btn2 bd-decide self-start">{labels.save}</button>
    </form>
  );
}
