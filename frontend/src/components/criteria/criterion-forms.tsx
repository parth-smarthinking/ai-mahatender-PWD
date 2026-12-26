"use client";

import { useActionState, useEffect, useRef } from "react";

import type { Locale } from "@/i18n/config";
import { addCriterion, updateCriterion, type ActionState } from "@/lib/evaluation-actions";
import type { ClauseReference, ParamKind } from "@/lib/evaluation-api";

type Errors = Record<NonNullable<ActionState["error"]>, string>;
type ClauseFieldsProps = {
  sources: { id: string; name: string }[];
  labels: { sourceDocument: string; sourcePage: string; clauseReference: string; mandatory: string };
};

function ClauseFields({
  sources,
  labels,
  clause,
  mandatory = true,
  typed,
}: ClauseFieldsProps & { clause?: ClauseReference | null; mandatory?: boolean; typed?: Record<string, string> }) {
  return (
    <>
      <div className="flex flex-wrap gap-3">
        <label className="rg-field flex-[2_1_14rem]" data-plain>
          {labels.sourceDocument}
          <select suppressHydrationWarning name="clause_document" className="rg-input" defaultValue={typed?.clause_document ?? clause?.document_id ?? ""}>
            <option value="">—</option>
            {sources.map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </select>
        </label>
        <label className="rg-field flex-[0_1_6rem]" data-plain>
          {labels.sourcePage}
          <input suppressHydrationWarning name="clause_page" type="number" min={1} defaultValue={typed?.clause_page ?? clause?.page} className="rg-input" />
        </label>
        <label className="rg-field flex-[2_1_14rem]" data-plain>
          {labels.clauseReference}
          <input suppressHydrationWarning name="clause_reference" maxLength={200} defaultValue={typed?.clause_reference ?? clause?.reference} className="rg-input" />
        </label>
      </div>
      <label className="flex items-center gap-2 text-[0.8125rem]">
        <input suppressHydrationWarning type="checkbox" name="mandatory" defaultChecked={typed ? typed.mandatory === "true" : mandatory} className="size-4 accent-primary" />
        {labels.mandatory}
      </label>
    </>
  );
}

function FormMessage({ state, errors, done }: { state: ActionState; errors: Errors; done: string }) {
  if (state.error) {
    return (
      <p role="alert" className="rg-box rg-red">
        {errors[state.error]}
        {state.detail && <span className="block font-semibold">{state.detail}</span>}
      </p>
    );
  }
  return state.ok ? (
    <p role="status" className="text-[0.8125rem] font-semibold text-success">
      ✓ {done}
    </p>
  ) : null;
}

/**
 * Edit one requirement: its title, its rule in words, and its values (percentages, years, class).
 * Each value is checked again by the backend, which explains what is wrong (422).
 */
export function EditCriterionForm({
  locale,
  tenderId,
  criterion,
  paramKinds,
  paramNames,
  labels,
  errors,
  sourceFields,
}: {
  locale: Locale;
  tenderId: string;
  criterion: { id: string; title: string; rule_text: string | null; params: Record<string, unknown>; clause: ClauseReference | null; mandatory: boolean };
  paramKinds: Record<string, ParamKind>;
  paramNames: Record<string, string>;
  labels: { titleLabel: string; ruleLabel: string; save: string; saved: string };
  errors: Errors;
  sourceFields: ClauseFieldsProps;
}) {
  const [state, action, pending] = useActionState(updateCriterion, {});
  const typed = state.error ? state.values : undefined; // after an error, show what was typed

  return (
    <form action={action} className="flex flex-col gap-3">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="tender_id" value={tenderId} />
      <input type="hidden" name="criterion_id" value={criterion.id} />
      <label className="rg-field" data-plain>
        {labels.titleLabel}
        <input suppressHydrationWarning name="title" required minLength={3} maxLength={500} defaultValue={typed?.title ?? criterion.title} className="rg-input" />
      </label>
      {Object.keys(criterion.params).length > 0 && (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(14rem,1fr))] gap-3">
          {Object.entries(criterion.params).map(([name, value]) => {
            const kind = paramKinds[name] ?? "text";
            const numeric = kind === "percent" || kind === "positive" || kind === "years" || kind === "money";
            const original = value === null || value === undefined ? "" : String(value);
            return (
              <label key={name} data-plain className={kind === "text" ? "rg-field col-span-full" : "rg-field"}>
                {paramNames[name] ?? name}
                <input type="hidden" name={`was:${name}`} value={original} />
                {kind === "base" ? (
                  <select suppressHydrationWarning name={`param:${name}`} defaultValue={typed?.[`param:${name}`] ?? (original || "estimated_cost")} className="rg-input">
                    {["estimated_cost", "yearly_value"].map((v) => (
                      <option key={v} value={v}>
                        {paramNames[v] ?? v}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input suppressHydrationWarning
                    name={`param:${name}`}
                    type={numeric ? "number" : "text"}
                    step={numeric ? "any" : undefined}
                    min={numeric ? 0 : undefined}
                    max={kind === "percent" ? 100 : undefined}
                    defaultValue={typed?.[`param:${name}`] ?? original}
                    className="rg-input"
                  />
                )}
              </label>
            );
          })}
        </div>
      )}
      <label className="rg-field" data-plain>
        {labels.ruleLabel}
        <textarea suppressHydrationWarning name="rule_text" rows={3} maxLength={4000} defaultValue={typed?.rule_text ?? criterion.rule_text ?? ""} className="rg-input" />
      </label>
      <ClauseFields {...sourceFields} clause={criterion.clause} mandatory={criterion.mandatory} typed={typed} />
      <FormMessage state={state} errors={errors} done={labels.saved} />
      <button suppressHydrationWarning type="submit" disabled={pending} className="rg-btn h-9 self-start">
        {labels.save}
      </button>
    </form>
  );
}

/** A requirement the template doesn't have. Without a rule, officers decide it by hand. */
export function AddCriterionForm({
  locale,
  tenderId,
  docTypes,
  labels,
  errors,
  sourceFields,
  documentCheckLabel,
}: {
  locale: Locale;
  tenderId: string;
  docTypes: { value: string; label: string }[];
  labels: { codeLabel: string; codeHint: string; titleLabel: string; ruleLabel: string; evidenceLabel: string; addButton: string; added: string };
  errors: Errors;
  sourceFields: ClauseFieldsProps;
  documentCheckLabel: string;
}) {
  const [state, action, pending] = useActionState(addCriterion, {});
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (state.ok) form.current?.reset();
  }, [state]);
  const typed = state.error ? state.values : undefined;

  return (
    <form ref={form} action={action} className="flex flex-col gap-3">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="tender_id" value={tenderId} />
      <div className="flex flex-wrap gap-3">
        <label className="rg-field flex-[0_1_7rem]" data-plain>
          {labels.codeLabel}
          <input suppressHydrationWarning name="code" required maxLength={20} pattern="[A-Za-z0-9][A-Za-z0-9_.\-]{0,19}" placeholder="C9" title={labels.codeHint} defaultValue={typed?.code}
            className="rg-input uppercase" />
        </label>
        <label className="rg-field flex-[1_1_16rem]" data-plain>
          {labels.titleLabel}
          <input suppressHydrationWarning name="title" required minLength={3} maxLength={500} defaultValue={typed?.title} className="rg-input" />
        </label>
      </div>
      <label className="rg-field" data-plain>
        {labels.ruleLabel}
        <textarea suppressHydrationWarning name="rule_text" rows={3} maxLength={4000} defaultValue={typed?.rule_text} className="rg-input" />
      </label>
      <fieldset>
        <legend className="mb-1 text-[0.75rem] font-bold text-[#3a3935]">{labels.evidenceLabel}</legend>
        <div className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-x-3 gap-y-1.5 text-[0.8125rem]">
          {docTypes.map((t) => (
            <label key={t.value} className="flex items-center gap-2">
              <input suppressHydrationWarning type="checkbox" name="evidence" value={t.value} className="size-4 shrink-0 accent-primary" />
              {t.label}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="flex items-center gap-2 text-[0.8125rem]">
        <input suppressHydrationWarning type="checkbox" name="required_documents" defaultChecked={typed?.required_documents === "true"} className="size-4 accent-primary" />
        {documentCheckLabel}
      </label>
      <ClauseFields {...sourceFields} typed={typed} />
      <FormMessage state={state} errors={errors} done={labels.added} />
      <button suppressHydrationWarning type="submit" disabled={pending} className="rg-btn h-9 self-start">
        {labels.addButton}
      </button>
    </form>
  );
}
