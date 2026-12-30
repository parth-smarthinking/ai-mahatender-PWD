"use client";

import { useRef, useState, type ComponentProps } from "react";

import type { ItemColumn, ItemRow } from "@/lib/draft-items";
import type { FieldSource, FieldType, RequirementRow } from "@/lib/drafts-api";
import { fill, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

import { DraftIcon } from "./icons";
import { Meeting, type MeetingLabels } from "./meeting";
import { ItemsBySubWork, type SubWorkItems, type SubWorkLabels } from "./items-by-subwork";
import { ItemsTable, type ItemsLabels } from "./items-table";
import { RequirementsTable, type RequirementLabels } from "./requirements-table";
import { SourceBadge } from "./source-badge";

export interface FormField {
  name: string;
  label: string;
  type: FieldType;
  required: boolean;
  example: string | null;
  help: string | null;
  maxLength: number | null;
  options?: { value: string; label: string }[]; // a drop-down instead of a box
  meeting?: boolean; // applicable or not, then the date, time and place
  value: string; // "" for the tables, whose rows are in the next three
  rows?: ItemRow[]; // the items of work: one table,
  subWorks?: SubWorkItems[]; // or one per kind of work, in a draft with a setup
  requirements?: RequirementRow[];
  columns?: ItemColumn[];
  suggestion?: string; // the cost box: the Schedule B total, taken with one click
  source: FieldSource | null;
  quote: string | null;
  confidence: number | null;
  error: string | null;
  warnings: string[];
}

export interface FieldLabels {
  optional: string;
  example: string;
  amountHint: string;
  dateHint: string;
  sure: string;
  choose: string;
  meeting: MeetingLabels;
  source: Record<FieldSource, string>;
  sourceHint: Record<FieldSource, string>;
  items: ItemsLabels;
  useTotal: string;
  subWorks: SubWorkLabels;
  requirements: RequirementLabels;
  docTypes?: Record<string, string>;
  paramNames?: Record<string, string>;
}

const isAmount = (text: string) => /^\d+$/.test(text.trim());

/** What the input sends: "f:<name>", and the value as loaded in "was:<name>", so that only changes are saved. */
function useField(f: FormField) {
  const id = `f-${f.name}`;
  const [amount, setAmount] = useState(f.value);
  const ref = useRef<HTMLInputElement>(null);
  const area = {
    id,
    name: `f:${f.name}`,
    defaultValue: f.value,
    maxLength: f.maxLength ?? undefined,
    "data-source": f.source && f.value ? f.source : undefined,
    "aria-invalid": f.error ? true : undefined,
    "aria-describedby": `${id}-note`,
    suppressHydrationWarning: true,
  };
  const kind: ComponentProps<"input"> =
    f.type === "datetime"
      ? { type: "datetime-local" }
      : f.type === "amount"
        ? { inputMode: "numeric", autoComplete: "off", onChange: (e) => setAmount(e.target.value) }
        : {};
  const take = (value: string) => {
    if (ref.current) ref.current.value = value;
    setAmount(value);
  };
  return { id, amount, take, area, input: { ...area, ...kind, ref } };
}

/** The box of a field with fixed answers. A value from before that is not in the list stays in it. */
function Choice({ f, area, labels }: { f: FormField; area: ReturnType<typeof useField>["area"]; labels: FieldLabels }) {
  const box = { id: area.id, name: area.name, defaultValue: area.defaultValue, "data-source": area["data-source"], "aria-invalid": area["aria-invalid"], "aria-describedby": area["aria-describedby"] };
  const options = f.options ?? [];
  const known = !f.value || options.some((o) => o.value === f.value);
  return (
    <select {...box} suppressHydrationWarning className="pk-input dr-short">
      <option value="">{labels.choose}</option>
      {!known && <option value={f.value}>{f.value}</option>}
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

/** The line under a box: what is wrong, or what to confirm, or the words the AI read it from, or how to fill it. */
function Hint({ f, labels, short }: { f: FormField; labels: FieldLabels; short?: boolean }) {
  const help = [
    !f.required && labels.optional,
    f.type === "amount" && labels.amountHint,
    f.type === "datetime" && labels.dateHint,
    f.example && !f.options && !f.meeting && fill(labels.example, { example: f.example }),
    f.help,
  ].filter(Boolean);
  return (
    <>
      {f.error && (
        <span className="pk-hint dr-hintBad">
          <DraftIcon name="warning" size={0.875} /> {f.error}
        </span>
      )}
      {f.warnings.map((w) => (
        <span key={w} className="pk-hint dr-hintWarn">
          <DraftIcon name="warning" size={0.875} /> {w}
        </span>
      ))}
      {!short && f.warnings.length === 0 && (
        f.source === "ai" && f.quote ? (
          <span className="pk-hint dr-hintAi">
            <i>“{f.quote}”</i>
            {f.confidence != null && ` · ${fill(labels.sure, { pct: Math.round(f.confidence * 100) })}`}
          </span>
        ) : (
          help.length > 0 && <span className="pk-hint">{help.join(" · ")}</span>
        )
      )}
    </>
  );
}

const source = (f: FormField, labels: FieldLabels, small?: boolean) =>
  f.source && f.value && (
    <SourceBadge source={f.source} small={small} label={labels.source[f.source]} hint={fill(labels.sourceHint[f.source], { quote: f.quote ?? "" })} />
  );

/** A box of the form in steps: its name and where the value came from, the box, a line of help. */
export function DraftField({ f, labels }: { f: FormField; labels: FieldLabels }) {
  const { id, amount, take, area, input } = useField(f);
  if (f.requirements) {
    return (
      <RequirementsTable name={f.name} help={f.help} initial={f.requirements} error={f.error} labels={labels.requirements} docTypes={labels.docTypes ?? {}} paramNames={labels.paramNames ?? {}} />
    );
  }
  if (f.subWorks) {
    return <ItemsBySubWork name={f.name} help={f.help} works={f.subWorks} columns={f.columns ?? []} error={f.error} labels={labels.subWorks} items={labels.items} />;
  }
  if (f.type === "items") {
    return <ItemsTable name={f.name} help={f.help} initial={f.rows ?? []} columns={f.columns ?? []} error={f.error} labels={labels.items} />;
  }
  const long = f.type === "text" && (f.maxLength ?? 0) > 60;
  // The two figures everything else depends on have a line of their own
  const full = long || f.name === "estimated_cost" || f.name === "emd";
  return (
    <div id={`field-${f.name}`} className={cn("dr-field", full && "dr-full")}>
      <input type="hidden" name={`was:${f.name}`} value={f.value} />
      <div className="dr-fieldName">
        <label htmlFor={id}>{f.label}</label>
        {source(f, labels)}
      </div>
      {f.type === "amount" ? (
        <div className="dr-amount">
          <input {...input} className="pk-input dr-money" />
          {isAmount(amount) && <b>{formatINR(Number(amount))}</b>}
          {f.suggestion && (
            <button type="button" onClick={() => take(f.suggestion!)} className="pk-btn2 dr-low text-[0.78125rem]">
              <DraftIcon name="calculator" /> {labels.useTotal}
            </button>
          )}
        </div>
      ) : f.meeting ? (
        <Meeting id={id} name={`f:${f.name}`} value={f.value} maxLength={f.maxLength ?? 150} invalid={!!f.error} labels={labels.meeting} />
      ) : f.options ? (
        <Choice f={f} area={area} labels={labels} />
      ) : (f.maxLength ?? 0) > 120 ? (
        <textarea {...area} rows={3} className="pk-input" />
      ) : (
        <input {...input} className={cn("pk-input", !long && "dr-short")} />
      )}
      <div id={`${id}-note`} className="flex flex-col gap-1 empty:hidden">
        <Hint f={f} labels={labels} />
      </div>
    </div>
  );
}

/** How wide the box is, for values of a known length (rem). */
function widthOf(f: FormField): string | undefined {
  if (f.type === "amount") return "9.375rem";
  if (f.type === "datetime") return "11.875rem";
  if (f.name.endsWith("_months")) return "5rem";
  if (f.name === "estimate_no") return "11.25rem";
  return f.maxLength === null ? "7.5rem" : undefined;
}

/** The same value as one line of the whole form: name, box, source. */
export function DraftRow({ f, labels }: { f: FormField; labels: FieldLabels }) {
  const { id, amount, area, input } = useField(f);
  const style = { maxWidth: widthOf(f) };
  return (
    <div id={`field-${f.name}`} className="dr-row">
      <label htmlFor={id} className="dr-rowName">
        {f.label}
      </label>
      <span className="dr-value">
        <input type="hidden" name={`was:${f.name}`} value={f.value} />
        {f.meeting ? (
          <Meeting id={id} name={`f:${f.name}`} value={f.value} maxLength={f.maxLength ?? 150} invalid={!!f.error} labels={labels.meeting} />
        ) : f.options ? (
          <Choice f={f} area={area} labels={labels} />
        ) : f.value.includes("\n") ? (
          <textarea {...area} rows={3} className="pk-input" />
        ) : (
          <input {...input} style={style} className={cn("pk-input", f.type === "amount" && "font-mono")} />
        )}
        {f.type === "amount" && isAmount(amount) && <b>{formatINR(Number(amount))}</b>}
        {source(f, labels, true)}
      </span>
      <span id={`${id}-note`} className="pk-hint flex flex-col gap-1 empty:hidden">
        <Hint f={f} labels={labels} short />
      </span>
    </div>
  );
}
