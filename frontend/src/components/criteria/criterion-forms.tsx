"use client";

import { AlertCircle, CheckCircle2, Loader2, Plus, Save } from "lucide-react";
import { useActionState, useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Locale } from "@/i18n/config";
import { addCriterion, updateCriterion, type ActionState } from "@/lib/evaluation-actions";
import type { ClauseReference, ParamKind } from "@/lib/evaluation-api";

type Errors = Record<NonNullable<ActionState["error"]>, string>;
type ClauseFieldsProps = {
  sources: { id: string; name: string }[];
  labels: { sourceDocument: string; sourcePage: string; clauseReference: string; mandatory: string };
};

function ClauseFields({
  sources, labels, id, clause, mandatory = true, typed,
}: ClauseFieldsProps & {
  id: string; clause?: ClauseReference | null; mandatory?: boolean; typed?: Record<string, string>;
}) {
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-[1fr_7rem]">
        <div className="space-y-1">
          <Label htmlFor={`${id}-source`}>{labels.sourceDocument}</Label>
          <select suppressHydrationWarning id={`${id}-source`} name="clause_document" className="h-11 w-full rounded-md border bg-card px-2"
            defaultValue={typed?.clause_document ?? clause?.document_id ?? ""}>
            <option value="">—</option>
            {sources.map((source) => <option key={source.id} value={source.id}>{source.name}</option>)}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={`${id}-page`}>{labels.sourcePage}</Label>
          <Input id={`${id}-page`} name="clause_page" type="number" min={1}
            defaultValue={typed?.clause_page ?? clause?.page} className="h-11" />
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor={`${id}-clause`}>{labels.clauseReference}</Label>
        <Input id={`${id}-clause`} name="clause_reference" maxLength={200}
          defaultValue={typed?.clause_reference ?? clause?.reference} className="h-11" />
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input suppressHydrationWarning type="checkbox" name="mandatory" defaultChecked={typed ? typed.mandatory === "true" : mandatory} />
        {labels.mandatory}
      </label>
    </div>
  );
}

function FormMessage({ state, errors, done }: { state: ActionState; errors: Errors; done: string }) {
  if (state.error) {
    return (
      <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
        <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
        <span>
          {errors[state.error]}
          {state.detail && <span className="block font-medium">{state.detail}</span>}
        </span>
      </p>
    );
  }
  if (state.ok) {
    return (
      <p role="status" className="flex items-center gap-2 text-sm text-success">
        <CheckCircle2 className="size-4" aria-hidden />
        {done}
      </p>
    );
  }
  return null;
}

/**
 * Edit one criterion: its title, rule in words, and its values (percentages, years, class).
 * Each value is checked again by the backend, which explains what's wrong (422).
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
  labels: { titleLabel: string; ruleLabel: string; paramsLabel: string; save: string; saved: string };
  errors: Errors;
  sourceFields: ClauseFieldsProps;
}) {
  const [state, action, pending] = useActionState(updateCriterion, {});
  const typed = state.error ? state.values : undefined; // after an error, show what was typed
  const params = Object.entries(criterion.params);
  const id = (name: string) => `${criterion.id}-${name}`;

  return (
    <form action={action} className="space-y-4">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="tender_id" value={tenderId} />
      <input type="hidden" name="criterion_id" value={criterion.id} />
      <div className="space-y-2">
        <Label htmlFor={id("title")}>{labels.titleLabel}</Label>
        <Input
          id={id("title")}
          name="title"
          required
          minLength={3}
          maxLength={500}
          defaultValue={typed?.title ?? criterion.title}
          className="h-11"
        />
      </div>
      {params.length > 0 && (
        <fieldset className="space-y-3">
          <legend className="mb-2 text-sm font-medium">{labels.paramsLabel}</legend>
          <div className="grid gap-4 sm:grid-cols-2">
            {params.map(([name, value]) => {
              const kind = paramKinds[name] ?? "text";
              const numeric = kind === "percent" || kind === "positive" || kind === "years" || kind === "money";
              const original = value === null || value === undefined ? "" : String(value);
              return (
                <div key={name} className={kind === "text" ? "space-y-2 sm:col-span-2" : "space-y-2"}>
                  <Label htmlFor={id(name)} className="text-muted-foreground">
                    {paramNames[name] ?? name}
                  </Label>
                  <input type="hidden" name={`was:${name}`} value={original} />
                  {kind === "base" ? (
                    <select suppressHydrationWarning id={id(name)} name={`param:${name}`}
                      defaultValue={typed?.[`param:${name}`] ?? (original || "estimated_cost")}
                      className="h-11 w-full rounded-md border bg-card px-3">
                      {["estimated_cost", "yearly_value"].map((v) => <option key={v} value={v}>{paramNames[v] ?? v}</option>)}
                    </select>
                  ) : <Input
                    id={id(name)}
                    name={`param:${name}`}
                    type={numeric ? "number" : "text"}
                    step={numeric ? "any" : undefined}
                    min={numeric ? 0 : undefined}
                    max={kind === "percent" ? 100 : undefined}
                    defaultValue={typed?.[`param:${name}`] ?? original}
                    className="h-11"
                  />}
                </div>
              );
            })}
          </div>
        </fieldset>
      )}
      <div className="space-y-2">
        <Label htmlFor={id("rule")}>{labels.ruleLabel}</Label>
        <Textarea
          id={id("rule")}
          name="rule_text"
          maxLength={4000}
          defaultValue={typed?.rule_text ?? criterion.rule_text ?? ""}
          className="min-h-20 text-[15px]"
        />
      </div>
      <ClauseFields {...sourceFields} id={criterion.id} clause={criterion.clause} mandatory={criterion.mandatory} typed={typed} />
      <FormMessage state={state} errors={errors} done={labels.saved} />
      <Button type="submit" disabled={pending}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Save className="size-5" aria-hidden />}
        {labels.save}
      </Button>
    </form>
  );
}

/** A criterion the template doesn't have. Without a rule, officers decide it by hand. */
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
  labels: {
    codeLabel: string;
    codeHint: string;
    titleLabel: string;
    ruleLabel: string;
    evidenceLabel: string;
    addButton: string;
    added: string;
  };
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
    <form ref={form} action={action} className="space-y-4">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="tender_id" value={tenderId} />
      <div className="grid gap-4 sm:grid-cols-[140px_1fr]">
        <div className="space-y-2">
          <Label htmlFor="new-code">{labels.codeLabel}</Label>
          <Input
            id="new-code"
            name="code"
            required
            maxLength={20}
            pattern="[A-Za-z0-9][A-Za-z0-9_.\-]{0,19}"
            placeholder="C9"
            title={labels.codeHint}
            defaultValue={typed?.code}
            className="h-11 uppercase font-bold"
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="new-title">{labels.titleLabel}</Label>
          <Input id="new-title" name="title" required minLength={3} maxLength={500} defaultValue={typed?.title} className="h-11" />
        </div>
      </div>
      <div className="space-y-2">
        <Label htmlFor="new-rule">{labels.ruleLabel}</Label>
        <Textarea id="new-rule" name="rule_text" maxLength={4000} defaultValue={typed?.rule_text} className="min-h-20 text-[15px]" />
      </div>
      <fieldset>
        <legend className="mb-2 text-sm font-medium">{labels.evidenceLabel}</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {docTypes.map((t) => (
            <label key={t.value} className="flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2.5 text-[15px] hover:bg-accent">
              <input suppressHydrationWarning type="checkbox" name="evidence" value={t.value} className="size-4 accent-primary" />
              {t.label}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="flex items-center gap-2 text-sm">
        <input suppressHydrationWarning type="checkbox" name="required_documents" defaultChecked={typed?.required_documents === "true"} />
        {documentCheckLabel}
      </label>
      <ClauseFields {...sourceFields} id="new-criterion" typed={typed} />
      <FormMessage state={state} errors={errors} done={labels.added} />
      <Button type="submit" size="lg" disabled={pending}>
        {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Plus className="size-5" aria-hidden />}
        {labels.addButton}
      </Button>
    </form>
  );
}
