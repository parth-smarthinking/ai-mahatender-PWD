import { AlertTriangle, Bot, FileText, Image as ImageIcon, Quote } from "lucide-react";

import type { Locale } from "@/i18n/config";
import { fill, formatDate, formatINR } from "@/lib/format";
import type { ExtractedValue, Extraction } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

import { Pill } from "./status-badge";

export interface AiLabels {
  title: string;
  whyType: string;
  labelMismatch: string;
  issues: string;
  detail: string;
  value: string;
  evidence: string;
  pageN: string;
  notFound: string;
  needsReview: string;
  reviewHint: string;
  pagesRead: string;
  usage: string;
  sure: string;
  englishNote: string;
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Turn an AI value into what a person expects to read: ₹ amounts, dates, small tables. */
export function ValueView({
  name,
  value,
  locale,
  fieldNames,
  notFound,
}: {
  name: string;
  value: ExtractedValue;
  locale: Locale;
  fieldNames: Record<string, string>;
  notFound: string;
}) {
  const isMoney = (key: string) => key.endsWith("_inr") || name === "turnover_by_fy";
  const scalar = (key: string, v: string | number | null) => {
    if (v === null || v === "") return <span className="text-danger">{notFound}</span>;
    if (typeof v === "number") return isMoney(key) ? formatINR(v) : v.toLocaleString("en-IN");
    if (ISO_DATE.test(v)) return formatDate(v, locale);
    return v;
  };

  if (value === null || typeof value !== "object") return <>{scalar(name, value)}</>;

  // A list of rows, e.g. works in hand: [{name, balance_value_inr, completion_due}]
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-muted-foreground">—</span>;
    return (
      <ul className="space-y-2">
        {value.map((row, i) => (
          <li key={i} className="rounded-lg bg-muted/60 px-3 py-2">
            {Object.entries(row).map(([k, v]) => (
              <div key={k} className="flex flex-wrap gap-x-2">
                <span className="text-muted-foreground">{fieldNames[k] ?? k}:</span>
                <span>{scalar(k, v)}</span>
              </div>
            ))}
          </li>
        ))}
      </ul>
    );
  }

  // A map, e.g. turnover_by_fy: {"2023-24": 8000000, ...}
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5">
      {Object.entries(value).map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="tabular-nums">{scalar(name, v)}</dd>
        </div>
      ))}
    </dl>
  );
}

function ConfidenceBar({ value, label }: { value: number; label: string }) {
  const pct = Math.round(value * 100);
  return (
    <span className="inline-flex items-center gap-2" title={label}>
      <span className="h-1.5 w-14 overflow-hidden rounded-full bg-muted" aria-hidden>
        <span
          className={cn("block h-full", pct >= 80 ? "bg-success" : pct >= 60 ? "bg-warning" : "bg-danger")}
          style={{ width: `${pct}%` }}
        />
      </span>
      <span className="text-xs text-muted-foreground tabular-nums">{pct}%</span>
    </span>
  );
}

/**
 * Everything the AI read from one document (backend step 5): what type it is and why,
 * points to check, and each fact with the page and the exact words it came from.
 * Low-confidence facts are highlighted: an officer must check those against the file.
 */
export function AiExtraction({
  extraction,
  uploadedAs,
  locale,
  typeName,
  fieldNames,
  labels,
}: {
  extraction: Extraction;
  uploadedAs: string | null;
  locale: Locale;
  typeName: (t: string | null) => string;
  fieldNames: Record<string, string>;
  labels: AiLabels;
}) {
  const e = extraction;
  const low = new Set(e.low_confidence_fields);
  const mismatch = uploadedAs && uploadedAs !== e.classification.as;
  const textPages = e.pages.filter((p) => p.source === "text").length;
  const imagePages = e.pages.length - textPages;
  // Low-confidence facts first: they are what the officer has to look at
  const fields = Object.entries(e.fields).sort(([a], [b]) => Number(low.has(b)) - Number(low.has(a)));

  return (
    <div className="space-y-4 rounded-xl border border-primary/15 bg-secondary/30 p-4">
      <div className="space-y-1">
        <p className="flex items-center gap-2 text-sm font-semibold">
          <Bot className="size-4 text-primary" aria-hidden />
          {labels.title}
        </p>
        <p className="text-sm text-muted-foreground">
          <span className="font-medium text-foreground">{fill(labels.whyType, { type: typeName(e.classification.as) })}: </span>
          {e.classification.reason}
        </p>
        {mismatch && (
          <p className="text-sm text-warning">{fill(labels.labelMismatch, { label: typeName(uploadedAs) })}</p>
        )}
      </div>

      {e.issues.length > 0 && (
        <div className="rounded-lg bg-warning-soft p-3 text-sm text-warning">
          <p className="mb-1 flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="size-4" aria-hidden />
            {labels.issues}
          </p>
          <ul className="list-disc space-y-0.5 pl-5">
            {e.issues.map((issue, i) => (
              <li key={i}>{issue}</li>
            ))}
          </ul>
        </div>
      )}

      {/* One card per fact: readable at any width (a 4-column table hid the confidence). */}
      {fields.length > 0 && (
        <ul className="grid gap-2 lg:grid-cols-2">
          {fields.map(([name, f]) => {
            const review = low.has(name);
            return (
              <li
                key={name}
                className={cn("space-y-2 rounded-lg border bg-card p-3 text-sm", review && "border-warning/50 bg-warning-soft/50")}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex flex-wrap items-center gap-2 font-medium">
                    {fieldNames[name] ?? name}
                    {review && <Pill tone="warning" Icon={AlertTriangle} label={labels.needsReview} className="px-2 py-0.5 text-xs" />}
                  </span>
                  <ConfidenceBar value={f.confidence} label={fill(labels.sure, { pct: Math.round(f.confidence * 100) })} />
                </div>
                <div className="text-[15px] break-words">
                  <ValueView name={name} value={f.value} locale={locale} fieldNames={fieldNames} notFound={labels.notFound} />
                </div>
                {f.quote && (
                  <div>
                    <span className="mb-0.5 flex items-center gap-1 text-xs text-muted-foreground">
                      <Quote className="size-3" aria-hidden />
                      {labels.evidence}
                      {f.page ? ` · ${fill(labels.pageN, { n: f.page })}` : ""}
                    </span>
                    <span className="block rounded bg-muted px-2 py-1 font-mono text-xs leading-relaxed break-words">{f.quote}</span>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {low.size > 0 && <p className="text-xs text-muted-foreground">{labels.reviewHint}</p>}

      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1">
          {imagePages > 0 ? <ImageIcon className="size-3.5" aria-hidden /> : <FileText className="size-3.5" aria-hidden />}
          {fill(labels.pagesRead, { text: textPages, image: imagePages })}
        </span>
        <span>
          {fill(labels.usage, {
            model: [...new Set(e.ai.models)].join(", "),
            tokens: (e.ai.input_tokens + e.ai.output_tokens).toLocaleString("en-IN"),
          })}
        </span>
        {locale === "mr" && <span>{labels.englishNote}</span>}
      </p>
    </div>
  );
}
