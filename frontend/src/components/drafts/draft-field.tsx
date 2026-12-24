"use client";

import { AlertTriangle, Calculator } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { ItemColumn, ItemRow } from "@/lib/draft-items";
import type { FieldSource, FieldType } from "@/lib/drafts-api";
import { fill, formatINR } from "@/lib/format";

import { ItemsTable, type ItemsLabels } from "./items-table";
import { SourceBadge } from "./source-badge";

export interface FormField {
  name: string;
  label: string;
  type: FieldType;
  required: boolean;
  example: string | null;
  help: string | null;
  maxLength: number | null;
  value: string; // "" for the items table, whose rows are in `rows`
  rows?: ItemRow[];
  columns?: ItemColumn[];
  suggestion?: string; // a value the officer can take with one click (the Schedule B total for the cost)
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
  source: Record<FieldSource, string>;
  sourceHint: Record<FieldSource, string>;
  items: ItemsLabels;
  useTotal: string; // "Use the Schedule B total: {amount}"
}

/**
 * One value of the template's form, used by the full form and by the form in steps.
 * The input sends "f:<name>" and the value as loaded in "was:<name>", so the action sends
 * only what changed. The input type follows the field type: date and time picker, rupees
 * (shown as ₹18,45,000 while typing), a text area for long text, else one line, and the
 * Schedule B table for an "items" field.
 */
export function DraftField({ f, labels }: { f: FormField; labels: FieldLabels }) {
  const [amount, setAmount] = useState(f.value);
  const amountBox = useRef<HTMLInputElement>(null);
  if (f.type === "items") {
    return (
      <ItemsTable
        name={f.name}
        label={f.label}
        help={f.help}
        initial={f.rows ?? []}
        columns={f.columns ?? []}
        error={f.error}
        labels={labels.items}
      />
    );
  }
  const id = `f-${f.name}`;
  const describedBy = `${id}-note`;
  const common = {
    id,
    name: `f:${f.name}`,
    defaultValue: f.value,
    "aria-invalid": f.error ? true : undefined,
    "aria-describedby": describedBy,
  };

  return (
    <div id={`field-${f.name}`} className="scroll-mt-24 space-y-1.5">
      <input type="hidden" name={`was:${f.name}`} value={f.value} />
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={id} className="text-[15px] font-medium">
          {f.label}
          {!f.required && <span className="ml-1.5 text-sm font-normal text-muted-foreground">({labels.optional})</span>}
        </label>
        {f.source && f.value && (
          <SourceBadge source={f.source} label={labels.source[f.source]} hint={fill(labels.sourceHint[f.source], { quote: f.quote ?? "" })} />
        )}
      </div>

      {f.type === "datetime" ? (
        <Input type="datetime-local" {...common} className="h-11 w-full max-w-xs text-[15px] md:text-[15px]" />
      ) : f.type === "amount" ? (
        <div className="flex flex-wrap items-center gap-3">
          <Input
            inputMode="numeric"
            autoComplete="off"
            {...common}
            ref={amountBox}
            className="h-11 w-full max-w-xs text-[15px] md:text-[15px]"
            onChange={(e) => setAmount(e.target.value)}
          />
          {/^\d+$/.test(amount.trim()) && <span className="text-[15px] font-semibold tabular-nums">{formatINR(Number(amount))}</span>}
          {f.suggestion && amount.trim() !== f.suggestion && (
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                if (amountBox.current) amountBox.current.value = f.suggestion!;
                setAmount(f.suggestion!);
              }}
            >
              <Calculator className="size-4" aria-hidden />
              {fill(labels.useTotal, { amount: formatINR(Number(f.suggestion)) })}
            </Button>
          )}
        </div>
      ) : (f.maxLength ?? 0) > 120 ? (
        <Textarea {...common} maxLength={f.maxLength ?? undefined} rows={3} className="text-[15px] md:text-[15px]" />
      ) : (
        <Input {...common} maxLength={f.maxLength ?? undefined} className="h-11 text-[15px] md:text-[15px]" />
      )}

      <div id={describedBy} className="space-y-1 text-sm">
        {f.error && (
          <p className="flex items-start gap-1.5 font-medium text-danger">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {f.error}
          </p>
        )}
        {f.warnings.map((w) => (
          <p key={w} className="flex items-start gap-1.5 text-warning">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {w}
          </p>
        ))}
        {f.source === "ai" && f.quote && (
          <p className="text-muted-foreground">
            <span className="italic">“{f.quote}”</span>
            {f.confidence != null && <span> · {fill(labels.sure, { pct: Math.round(f.confidence * 100) })}</span>}
          </p>
        )}
        {(f.help || f.example || f.type !== "text") && (
          <p className="text-muted-foreground">
            {[
              f.type === "amount" && labels.amountHint,
              f.type === "datetime" && labels.dateHint,
              f.example && fill(labels.example, { example: f.example }),
              f.help,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        )}
      </div>
    </div>
  );
}
