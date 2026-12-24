"use client";

import { CircleAlert, CircleCheck, CircleX, Copy, ScanText } from "lucide-react";
import { useMemo, useState } from "react";

import type { ClauseVerdict } from "@/dummy-data/nit";
import type { WorkType } from "@/dummy-data/types";
import type { Locale } from "@/i18n/config";
import { fill, formatINR } from "@/lib/format";

import { Pill, type Tone } from "./status-badge";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";

interface Clause {
  id: string;
  text: string;
  verdict: ClauseVerdict;
  explanation: string;
}

const verdictStyle: Record<ClauseVerdict, [Tone, typeof CircleCheck]> = {
  ok: ["success", CircleCheck],
  review: ["warning", CircleAlert],
  restrictive: ["danger", CircleX],
};

/**
 * NIT drafting assistant. Every amount is CALCULATED from the estimated cost using
 * the default rules, so the officer never has to work out 40% of ₹1.34 crore by hand.
 */
export function NitAssistant({
  locale,
  defaults,
  workTypes,
  clauses,
  labels,
}: {
  locale: Locale;
  defaults: {
    emdPercent: number;
    turnoverPercent: number;
    oneWorkPercent: number;
    twoWorksPercent: number;
    threeWorksPercent: number;
    lookbackYears: number;
  };
  workTypes: { value: WorkType; label: string }[];
  clauses: Clause[];
  labels: Record<string, string | Record<string, string>> & {
    details: string;
    nameOfWork: string;
    nameOfWorkPlaceholder: string;
    estimatedCost: string;
    completionMonths: string;
    draft: string;
    copyDraft: string;
    eligibility: string;
    c1: string;
    c2: string;
    c3: string;
    c4: string;
    c5: string;
    c6: string;
    amounts: string;
    emdLine: string;
    clauseCheck: string;
    clauseHint: string;
    clausePlaceholder: string;
    check: string;
    verdict: Record<ClauseVerdict, string>;
    unknownClause: string;
    untitled: string;
    estimatedCostLabel: string;
    completion: string;
    months: string;
    workType: string;
    copied: string;
  };
}) {
  const [name, setName] = useState("");
  const [workType, setWorkType] = useState<WorkType>("building_electrification");
  const [cost, setCost] = useState(5000000);
  const [months, setMonths] = useState(6);
  const [copied, setCopied] = useState(false);
  const [clauseText, setClauseText] = useState("");
  const [clauseResult, setClauseResult] = useState<{ verdict: ClauseVerdict | null; explanation: string } | null>(null);

  const rs = (n: number) => formatINR(n);
  const pct = (p: number) => (cost * p) / 100;
  const typeLabel = workTypes.find((w) => w.value === workType)!.label;
  const emd = Math.ceil(pct(defaults.emdPercent) / 100) * 100;

  const criteria = useMemo(
    () => [
      labels.c1,
      labels.c2,
      fill(labels.c3, { pct: defaults.turnoverPercent, amount: rs(pct(defaults.turnoverPercent)) }),
      fill(labels.c4, {
        type: typeLabel,
        years: defaults.lookbackYears,
        one: rs(pct(defaults.oneWorkPercent)),
        two: rs(pct(defaults.twoWorksPercent)),
        three: rs(pct(defaults.threeWorksPercent)),
      }),
      fill(labels.c5, { amount: rs(cost) }),
      labels.c6,
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [cost, typeLabel, locale],
  );

  const draftText = [
    `${name || labels.untitled}`,
    `${labels.workType}: ${typeLabel}`,
    `${labels.estimatedCostLabel}: ${rs(cost)}`,
    `${fill(labels.emdLine, { pct: defaults.emdPercent })}: ${rs(emd)}`,
    `${labels.completion}: ${fill(labels.months, { n: months })}`,
    "",
    `${labels.eligibility}:`,
    ...criteria.map((c, i) => `C${i + 1}. ${c}`),
  ].join("\n");

  // Sample "AI" check: known example clauses, then two simple rules.
  // The backend (step 13) will compare clauses with government orders using AI.
  function checkClause(text: string) {
    const t = text.trim();
    if (!t) return;
    const known = clauses.find((c) => c.text === t);
    if (known) return setClauseResult({ verdict: known.verdict, explanation: known.explanation });
    const lower = t.toLowerCase();
    if (/\b(only|solely|exclusively)\b/.test(lower) && /(make|brand|division|district)/.test(lower)) {
      const k = clauses.find((c) => c.id === "K3")!;
      return setClauseResult({ verdict: "restrictive", explanation: k.explanation });
    }
    const pctMatch = lower.match(/(\d{2,3})\s*%/);
    if (lower.includes("turnover") && pctMatch && Number(pctMatch[1]) > 100) {
      const k = clauses.find((c) => c.id === "K4")!;
      return setClauseResult({ verdict: "review", explanation: k.explanation });
    }
    setClauseResult({ verdict: null, explanation: labels.unknownClause });
  }

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      {/* Inputs */}
      <Card className="h-fit lg:col-span-2">
        <CardHeader>
          <CardTitle>{labels.details}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-5">
          <Field label={labels.nameOfWork}>
            <Textarea
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={labels.nameOfWorkPlaceholder}
              className="min-h-20 text-[15px]"
            />
          </Field>
          <Field label={labels.workType}>
            <div className="grid grid-cols-2 gap-2">
              {workTypes.map((w) => (
                <button suppressHydrationWarning
                  key={w.value}
                  type="button"
                  onClick={() => setWorkType(w.value)}
                  aria-pressed={workType === w.value}
                  className={`rounded-lg border px-3 py-2.5 text-left text-sm font-medium transition-colors ${
                    workType === w.value ? "border-primary bg-secondary text-primary" : "bg-card hover:bg-muted"
                  }`}
                >
                  {w.label}
                </button>
              ))}
            </div>
          </Field>
          <Field label={labels.estimatedCost}>
            <Input
              type="number"
              min={0}
              step={100000}
              value={cost}
              onChange={(e) => setCost(Math.max(0, Number(e.target.value) || 0))}
              className="h-11 text-base"
            />
            <p className="mt-1.5 text-sm text-muted-foreground">{rs(cost)}</p>
          </Field>
          <Field label={labels.completionMonths}>
            <Input
              type="number"
              min={1}
              max={36}
              value={months}
              onChange={(e) => setMonths(Math.max(1, Number(e.target.value) || 1))}
              className="h-11 text-base"
            />
          </Field>
        </CardContent>
      </Card>

      {/* Live draft */}
      <div className="space-y-6 lg:col-span-3">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-3">
            <CardTitle className="flex items-center gap-2">
              <ScanText className="size-5 text-brand-accent" aria-hidden />
              {labels.draft}
            </CardTitle>
            <Button
              variant="outline"
              onClick={async () => {
                await navigator.clipboard.writeText(draftText);
                setCopied(true);
                setTimeout(() => setCopied(false), 2000);
              }}
            >
              <Copy className="size-4" aria-hidden />
              {copied ? labels.copied : labels.copyDraft}
            </Button>
          </CardHeader>
          <CardContent className="space-y-5">
            <p className="text-lg leading-snug font-semibold">{name || <span className="text-muted-foreground">{labels.untitled}</span>}</p>
            <div>
              <h3 className="mb-2 text-sm font-semibold tracking-wide text-muted-foreground uppercase">{labels.amounts}</h3>
              <dl className="grid grid-cols-3 gap-3 rounded-xl bg-muted/60 p-4">
                <Amount label={labels.estimatedCostLabel} value={rs(cost)} />
                <Amount label={fill(labels.emdLine, { pct: defaults.emdPercent })} value={rs(emd)} />
                <Amount label={labels.completion} value={fill(labels.months, { n: months })} />
              </dl>
            </div>
            <div>
              <h3 className="mb-2 text-sm font-semibold tracking-wide text-muted-foreground uppercase">{labels.eligibility}</h3>
              <ol className="space-y-2.5">
                {criteria.map((c, i) => (
                  <li key={i} className="flex gap-3 text-[15px]">
                    <span className="font-mono text-sm font-semibold text-muted-foreground">C{i + 1}</span>
                    <span>{c}</span>
                  </li>
                ))}
              </ol>
            </div>
          </CardContent>
        </Card>

        {/* Clause checker */}
        <Card>
          <CardHeader>
            <CardTitle>{labels.clauseCheck}</CardTitle>
            <p className="text-[15px] text-muted-foreground">{labels.clauseHint}</p>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {clauses.map((c) => (
                <button suppressHydrationWarning
                  key={c.id}
                  type="button"
                  onClick={() => {
                    setClauseText(c.text);
                    checkClause(c.text);
                  }}
                  className="max-w-full truncate rounded-full border bg-card px-3 py-1.5 text-left text-sm hover:bg-muted"
                  title={c.text}
                >
                  {c.text.slice(0, 48)}…
                </button>
              ))}
            </div>
            <Textarea
              value={clauseText}
              onChange={(e) => {
                setClauseText(e.target.value);
                setClauseResult(null);
              }}
              placeholder={labels.clausePlaceholder}
              className="min-h-24 text-[15px]"
            />
            <Button onClick={() => checkClause(clauseText)} disabled={!clauseText.trim()}>
              {labels.check}
            </Button>
            {clauseResult && (
              <div className="space-y-2 rounded-xl border p-4">
                {clauseResult.verdict && (
                  <Pill
                    tone={verdictStyle[clauseResult.verdict][0]}
                    Icon={verdictStyle[clauseResult.verdict][1]}
                    label={labels.verdict[clauseResult.verdict]}
                  />
                )}
                <p className="text-[15px]">{clauseResult.explanation}</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-2">
      <span className="text-sm font-medium">{label}</span>
      {children}
    </label>
  );
}

function Amount({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-[15px] font-semibold">{value}</dd>
    </div>
  );
}
