"use client";

import { AlertCircle, AlertTriangle, CircleCheck, Loader2, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { startTransition, useActionState, useState, type FormEvent, type ReactNode } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { addCriterion, confirmAndVerify, deleteCriterion, type ActionState } from "@/lib/evaluation-actions";
import { fill, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

export interface ChecklistRow {
  id: string;
  title: string;
  sentence: string; // "Tender fee of ₹{required_amount} is paid on time."
  detail: string | null; // a custom requirement's own wording, or a special deadline
  proof: PlaceLink | null; // where the AI read it
  params: Record<string, unknown>;
  unclear: boolean; // the tender gives two values, or another one than was entered
  standard: string[]; // values that came from the department's template: to be checked
  choices: { value: number; places: PlaceLink[] }[]; // the tender prints more than one amount
  offer: { values: Record<string, string | number>; place: PlaceLink } | null; // what the tender prints
  notes: { text: string; place: PlaceLink | null }[]; // how a value was calculated or found
}

export interface PlaceLink {
  href: string;
  label: string;
  quote: string | null;
}

type Errors = Record<NonNullable<ActionState["error"]>, string>;

const PERCENTS = ["one_work_percent", "two_works_percent", "three_works_percent"];
const REQUIRED = [
  "required_amount", "exemption_allowed", "required_class", "similar_work_definition",
  "percent_of_estimated_cost", "turnover_years", "M",
];

function Problem({ state, errors }: { state: ActionState; errors: Errors }) {
  if (!state.error) return null;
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

// Marathi in an old font is copied out of a PDF with foreign signs inside the words ("कोण¾याही"):
// such words are not shown, only the link to their page.
const BROKEN = /[\u0900-\u0963\u0970-\u097F][\u00A1-\u02FF]|[\u00A1-\u02FF][\u0900-\u0963\u0970-\u097F]/;

/** "Page 4 “… its words …”", opening that page with the words marked. */
function Place({ place }: { place: PlaceLink }) {
  return (
    <>
      <a href={place.href} target="_blank" rel="noopener" className="text-primary underline">{place.label}</a>
      {place.quote && !BROKEN.test(place.quote) && ` “${place.quote}”`}
    </>
  );
}

/**
 * The tender's checklist in plain sentences, with the values to fill in inside the sentence.
 * Confirming it verifies the bidder straight away. What the officer types is kept in React
 * state, so nothing is lost when a requirement is added, or when the backend refuses.
 */
export function ChecklistForm({
  fields,
  rows,
  closing,
  closingPlace,
  estimatedCost,
  yearlyValue,
  canEdit,
  paramNames,
  labels,
  errors,
}: {
  fields: Record<string, string>;
  rows: ChecklistRow[];
  closing: string | null;
  closingPlace: (PlaceLink & { value: string }) | null; // where the tender gives the closing
  estimatedCost: number;
  yearlyValue: number | null; // null: the tender's completion period is not known
  canEdit: boolean;
  paramNames: Record<string, string>;
  labels: {
    closing: string;
    fillThis: string;
    checkThis: string;
    checkThese: string;
    twoAmounts: string;
    otherAmount: string;
    otherValues: string;
    useValues: string;
    use: string;
    used: string;
    noPeriod: string;
    otherClosing: string;
    useClosing: string;
    unclear: string;
    onePercent: string;
    yes: string;
    no: string;
    choose: string;
    remove: string;
    removeConfirm: string;
    confirm: string;
    confirming: string;
  };
  errors: Errors;
}) {
  const ask = useConfirm();
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [state, action, pending] = useActionState(confirmAndVerify, {});
  const [removed, remove, removing] = useActionState(deleteCriterion, {});

  const valueOf = (row: ChecklistRow, name: string) =>
    typed[`${row.id}:${name}`] ?? (row.params[name] === null || row.params[name] === undefined ? "" : String(row.params[name]));

  const missing = (row: ChecklistRow) => {
    const names = [...row.sentence.matchAll(/\{(\w+)\}/g)].map((m) => m[1]);
    if (names.some((n) => REQUIRED.includes(n) && valueOf(row, n).trim() === "")) return labels.fillThis;
    const percents = names.filter((n) => PERCENTS.includes(n));
    return percents.length > 0 && percents.every((n) => valueOf(row, n).trim() === "") ? labels.onePercent : null;
  };

  function input(row: ChecklistRow, name: string): ReactNode {
    const value = valueOf(row, name);
    const common = {
      name: `p:${row.id}:${name}`,
      "aria-label": paramNames[name] ?? name,
      value,
      disabled: !canEdit,
      required: REQUIRED.includes(name),
      onChange: (e: { target: { value: string } }) => setTyped((old) => ({ ...old, [`${row.id}:${name}`]: e.target.value })),
    };
    const look = cn("mx-1 inline-block h-9 align-middle", common.required && !value && "border-2 border-warning");
    if (name === "required_class" || name === "exemption_allowed") {
      const options = name === "required_class"
        ? ["A", "B", "C", "D"].map((v) => [v, v])
        : [["yes", labels.yes], ["no", labels.no]];
      return (
        <select suppressHydrationWarning {...common} className={cn(look, "rounded-md border bg-card px-2")}>
          <option value="">{labels.choose}</option>
          {options.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
        </select>
      );
    }
    if (name === "percent_of") {
      return (
        <select suppressHydrationWarning {...common} value={value || "estimated_cost"} className={cn(look, "rounded-md border bg-card px-2")}>
          {["estimated_cost", "yearly_value"].map((v) => <option key={v} value={v}>{paramNames[v] ?? v}</option>)}
        </select>
      );
    }
    if (name === "similar_work_definition") {
      return <Textarea {...common} maxLength={2000} className={cn("mt-2 min-h-16 text-base", common.required && !value && "border-2 border-warning")} />;
    }
    const money = name === "required_amount";
    const percent = PERCENTS.includes(name) || name === "percent_of_estimated_cost";
    const yearly = name === "percent_of_estimated_cost" && valueOf(row, "percent_of") === "yearly_value";
    const base = yearly ? yearlyValue : estimatedCost;
    return (
      <>
        <Input {...common} type="number" min={0} max={percent ? 100 : undefined}
          step={name.endsWith("years") ? 1 : "any"} className={cn(look, money ? "w-36" : "w-20")} />
        {percent && "% "}
        {percent && value && base !== null && (
          <span className="text-sm text-muted-foreground">({formatINR((base * Number(value)) / 100)}) </span>
        )}
      </>
    );
  }

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); // the browser has already checked the required boxes
    const form = new FormData(e.currentTarget);
    startTransition(() => action(form));
  }

  async function removeRow(row: ChecklistRow) {
    const message = fill(labels.removeConfirm, { title: row.title });
    if (!(await ask({ title: labels.remove, message, action: labels.remove, danger: true }))) return;
    const form = new FormData();
    for (const [name, v] of Object.entries(fields)) form.set(name, v);
    form.set("criterion_id", row.id);
    startTransition(() => remove(form));
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
      <div className="max-w-xs space-y-1">
        <Label htmlFor="closing">{labels.closing}</Label>
        <Input id="closing" name="closing" type="datetime-local" required disabled={!canEdit}
          value={typed.closing ?? closing ?? ""}
          onChange={(e) => setTyped((old) => ({ ...old, closing: e.target.value }))} className="h-11" />
      </div>
      {closingPlace && (
        <div className="-mt-3 space-y-1 text-sm text-muted-foreground">
          <p><Place place={closingPlace} /></p>
          {canEdit && (typed.closing ?? closing) !== closingPlace.value && (
            <p className="flex flex-wrap items-center gap-2 font-medium text-warning">
              {labels.otherClosing}
              <Button type="button" variant="outline" size="sm"
                onClick={() => setTyped((old) => ({ ...old, closing: closingPlace.value }))}>
                {labels.useClosing}
              </Button>
            </p>
          )}
        </div>
      )}
      <ol className="divide-y rounded-2xl border bg-card">
        {rows.map((row) => {
          const decided = Object.keys(typed).some((key) => key.startsWith(`${row.id}:`));
          const noPeriod = valueOf(row, "percent_of") === "yearly_value" && yearlyValue === null;
          // The officer may keep other values on purpose: shown, but it stops nothing
          const offered = Object.entries(row.offer?.values ?? {}).filter(([name, value]) =>
            (valueOf(row, name) || (name === "percent_of" ? "estimated_cost" : "")) !== String(value));
          const problem = row.choices.length > 0 && !decided
            ? (row.choices.length > 1 ? labels.twoAmounts : labels.otherAmount)
            : missing(row) ?? (noPeriod ? labels.noPeriod : row.unclear && !decided ? labels.unclear : null);
          const standard = !problem && !decided && canEdit && row.standard.length > 0; // not confirmed by this tender
          return (
            <li key={row.id} className="flex items-start gap-3 p-4">
              <input type="hidden" name="item" value={row.id} />
              {problem || standard || offered.length > 0
                ? <AlertTriangle className="mt-1 size-5 shrink-0 text-warning" aria-hidden />
                : <CircleCheck className="mt-1 size-5 shrink-0 text-success" aria-hidden />}
              <div className="min-w-0 flex-1 space-y-1">
                <div className={cn("text-base", /\{\w+\}/.test(row.sentence) && "leading-10")}>
                  {row.sentence.split(/(\{\w+\})/).map((part, i) => {
                    const name = /^\{(\w+)\}$/.exec(part)?.[1];
                    return <span key={i}>{name ? input(row, name) : part}</span>;
                  })}
                </div>
                {row.detail && <p className="text-sm text-muted-foreground">{row.detail}</p>}
                {row.proof && (
                  <p className="text-sm text-muted-foreground">
                    <Place place={row.proof} />
                  </p>
                )}
                {row.notes.map((note) => (
                  <p key={note.text} className="text-sm text-muted-foreground">
                    {note.text}{note.place && <> <Place place={note.place} /></>}
                  </p>
                ))}
                {problem && <p className="text-sm font-medium text-warning">{problem}</p>}
                {row.offer && offered.length > 0 && (
                  <div className="space-y-2 py-1 text-sm">
                    <p className="font-medium text-warning">
                      {fill(labels.otherValues, { values: offered.map(([name, value]) => `${paramNames[name] ?? name}: ${paramNames[value] ?? value}`).join(" · ") })}
                    </p>
                    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-muted-foreground">
                      <Button type="button" size="sm" variant="outline" disabled={!canEdit} className="border border-input"
                        onClick={() => setTyped((old) => ({ ...old, ...Object.fromEntries(offered.map(([name, value]) => [`${row.id}:${name}`, String(value)])) }))}>
                        {labels.useValues}
                      </Button>
                      <span className="min-w-0"><Place place={row.offer.place} /></span>
                    </p>
                  </div>
                )}
                {row.choices.length > 0 && (
                  <ul className="space-y-2 py-1">
                    {row.choices.map((choice) => {
                      const chosen = Number(valueOf(row, "required_amount") || NaN) === choice.value;
                      return (
                        <li key={choice.value} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                          <Button type="button" size="sm" variant={chosen ? "default" : "outline"} disabled={!canEdit} aria-pressed={chosen}
                            className={chosen ? undefined : "border border-input"}
                            onClick={() => setTyped((old) => ({ ...old, [`${row.id}:required_amount`]: String(choice.value) }))}>
                            {fill(chosen ? labels.used : labels.use, { amount: formatINR(choice.value) })}
                          </Button>
                          <span className="min-w-0 text-muted-foreground">
                            {choice.places.map((place, i) => (
                              <span key={place.href}>{i > 0 && " · "}<Place place={place} /></span>
                            ))}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                )}
                {standard && (
                  <p className="text-sm text-warning">
                    {row.standard.every((name) => name in paramNames)
                      ? fill(labels.checkThese, { names: row.standard.map((name) => paramNames[name]).join(", ") })
                      : labels.checkThis}
                  </p>
                )}
              </div>
              {canEdit && (
                <Button type="button" variant="ghost" size="sm" disabled={removing} onClick={() => removeRow(row)}
                  aria-label={`${labels.remove}: ${row.title}`}>
                  <Trash2 className="size-4" aria-hidden />
                </Button>
              )}
            </li>
          );
        })}
      </ol>
      <Problem state={removed} errors={errors} />
      <Problem state={state} errors={errors} />
      {canEdit && (
        <Button type="submit" size="lg" disabled={pending || rows.length === 0}>
          {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <ShieldCheck className="size-5" aria-hidden />}
          {pending ? labels.confirming : labels.confirm}
        </Button>
      )}
    </form>
  );
}

/** One more requirement: a document that must be there, or something the officer checks. */
export function AddRequirement({
  fields,
  code,
  docTypes,
  labels,
  errors,
}: {
  fields: Record<string, string>;
  code: string;
  docTypes: { value: string; label: string }[];
  labels: { add: string; requirement: string; document: string; noDocument: string; save: string };
  errors: Errors;
}) {
  const [state, action, pending] = useActionState(addCriterion, {});
  const [documentType, setDocumentType] = useState("");
  return (
    <details className="rounded-2xl border bg-card">
      <summary className="flex cursor-pointer items-center gap-2 p-4 font-medium">
        <Plus className="size-5" aria-hidden />
        {labels.add}
      </summary>
      <form action={action} className="space-y-4 border-t p-4">
        {Object.entries(fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
        <input type="hidden" name="code" value={code} />
        <input type="hidden" name="mandatory" value="on" />
        {documentType && (
          <>
            <input type="hidden" name="required_documents" value="on" />
            <input type="hidden" name="evidence" value={documentType} />
          </>
        )}
        <div className="space-y-1">
          <Label htmlFor="requirement">{labels.requirement}</Label>
          <Input id="requirement" name="title" required minLength={3} maxLength={500} defaultValue={state.values?.title} className="h-11" />
        </div>
        <div className="space-y-1">
          <Label htmlFor="requirement-document">{labels.document}</Label>
          <select suppressHydrationWarning id="requirement-document" value={documentType} onChange={(e) => setDocumentType(e.target.value)}
            className="h-11 w-full rounded-md border bg-card px-2">
            <option value="">{labels.noDocument}</option>
            {docTypes.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
        </div>
        <Problem state={state} errors={errors} />
        <Button type="submit" variant="outline" disabled={pending}>
          {pending && <Loader2 className="size-5 animate-spin" aria-hidden />}
          {labels.save}
        </Button>
      </form>
    </details>
  );
}
