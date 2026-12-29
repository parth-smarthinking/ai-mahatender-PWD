"use client";

import { useActionState, useState } from "react";

import type { Locale } from "@/i18n/config";
import { checkFinalWord, type DraftState } from "@/lib/draft-actions";

import { CheckList, type CheckLabels } from "./check-list";
import { FormError } from "./form-error";
import { DraftIcon } from "./icons";
import { submitWithoutReset } from "./submit";

const MAX_MB = 9; // next.config.ts lets 10 MB through, with what the form adds around the file

/** The officer changed the Word file after downloading it: check it once more. Nothing is stored. */
export function CheckUpload({
  locale,
  draftId,
  labels,
  checkLabels,
  errors,
}: {
  locale: Locale;
  draftId: string;
  labels: { title: string; hint: string; file: string; check: string; checking: string; result: string; allOk: string; wrongFile: string };
  checkLabels: CheckLabels;
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(checkFinalWord, {});
  const [file, setFile] = useState<File | null>(null);
  const [checked, setChecked] = useState<File | null>(null);
  const wrong = !!file && (!/\.docx$/i.test(file.name) || file.size > MAX_MB * 1024 * 1024);
  const submit = submitWithoutReset(action);

  return (
    <section aria-labelledby="check-upload" className="dr-subWork gap-3">
      <div>
        <h3 id="check-upload">{labels.title}</h3>
        <p className="pk-hint mt-1">{labels.hint}</p>
      </div>
      <form
        onSubmit={(e) => {
          setChecked(file);
          submit(e);
        }}
        className="flex flex-col gap-3"
      >
        <input type="hidden" name="locale" value={locale} />
        <input type="hidden" name="draft_id" value={draftId} />
        <input
          suppressHydrationWarning
          type="file"
          name="file"
          accept=".docx"
          aria-label={labels.file}
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="w-full min-w-0 text-[0.8125rem] file:mr-3 file:cursor-pointer file:rounded-full file:border file:border-solid file:border-[#cfccc5] file:bg-[#f7f6f3] file:px-3.5 file:py-2 file:font-semibold"
        />
        {wrong && (
          <p role="alert" className="pk-hint dr-hintBad">
            <DraftIcon name="warning" size={0.875} /> {labels.wrongFile}
          </p>
        )}
        <div>
          <button type="submit" disabled={!file || wrong || pending} className="pk-btn2">
            <DraftIcon name="search" /> {pending ? labels.checking : labels.check}
          </button>
        </div>
        {!pending && checked === file && <FormError state={state} errors={errors} />}
      </form>
      {/* The answer is about the file that was checked, not one chosen since */}
      {state.checks && !pending && checked === file && (
        <div role="status">
          <h4 className="text-[0.8125rem] font-bold break-words">
            {labels.result}: {checked?.name}
          </h4>
          {state.checks.every((c) => c.ok) && <p className="pk-hint">{labels.allOk}</p>}
          <CheckList checks={state.checks} labels={checkLabels} />
        </div>
      )}
    </section>
  );
}
