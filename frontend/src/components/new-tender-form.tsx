"use client";

import { AlertCircle, FilePlus2, Loader2 } from "lucide-react";
import { useActionState, useState } from "react";

import type { Locale } from "@/i18n/config";
import { fill } from "@/lib/format";
import { REGIONS, type Region } from "@/lib/regions";
import { createTender, type CreateTenderState } from "@/lib/tender-actions";

import { Button } from "./ui/button";
import { Card, CardContent } from "./ui/card";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Textarea } from "./ui/textarea";

const rupees = (n: number) => `₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(n)}`;

export function NewTenderForm({
  locale,
  labels,
  regionNames,
}: {
  locale: Locale;
  regionNames: Record<Region, string>;
  labels: {
    reference: string;
    referenceHint: string;
    name: string;
    estimatedCost: string;
    emd: string;
    emdHint: string;
    completionMonths: string;
    bidEnd: string;
    region: string;
    regionNone: string;
    create: string;
    creating: string;
    errors: Record<NonNullable<CreateTenderState["error"]>, string>;
  };
}) {
  const [state, action, pending] = useActionState(createTender, {});
  const [cost, setCost] = useState("");
  const [emd, setEmd] = useState("");
  const [emdTouched, setEmdTouched] = useState(false);
  const suggestedEmd = cost ? Math.ceil((Number(cost) * 0.01) / 100) * 100 : 0;

  return (
    <Card className="max-w-3xl">
      <CardContent>
        <form action={action} className="space-y-5">
          <input type="hidden" name="locale" value={locale} />

          {state.error && (
            <p role="alert" className="flex items-start gap-2 rounded-xl bg-danger-soft p-3 text-[15px] text-danger">
              <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden />
              {labels.errors[state.error]}
            </p>
          )}

          <Field id="reference_no" label={labels.reference} hint={labels.referenceHint}>
            <Input
              id="reference_no"
              name="reference_no"
              required
              minLength={3}
              maxLength={100}
              defaultValue={state.values?.reference_no}
              className="h-11 font-mono"
            />
          </Field>
          <Field id="title" label={labels.name}>
            <Textarea
              id="title"
              name="title"
              required
              minLength={3}
              maxLength={500}
              defaultValue={state.values?.title}
              className="min-h-20 text-[15px]"
            />
          </Field>

          <div className="grid gap-5 sm:grid-cols-2">
            <Field id="estimated_cost" label={labels.estimatedCost} hint={cost ? rupees(Number(cost)) : undefined}>
              <Input
                id="estimated_cost"
                name="estimated_cost"
                type="number"
                min={1}
                step="0.01"
                required
                value={cost}
                onChange={(e) => {
                  setCost(e.target.value);
                  // Suggest 1% EMD until the officer types their own amount
                  if (!emdTouched) {
                    const v = Number(e.target.value);
                    setEmd(v > 0 ? String(Math.ceil((v * 0.01) / 100) * 100) : "");
                  }
                }}
                className="h-11"
              />
            </Field>
            <Field id="emd_amount" label={labels.emd} hint={suggestedEmd ? fill(labels.emdHint, { amount: rupees(suggestedEmd) }) : undefined}>
              <Input
                id="emd_amount"
                name="emd_amount"
                type="number"
                min={0}
                step="0.01"
                value={emd}
                onChange={(e) => {
                  setEmd(e.target.value);
                  setEmdTouched(true);
                }}
                className="h-11"
              />
            </Field>
            <Field id="completion_months" label={labels.completionMonths}>
              <Input
                id="completion_months"
                name="completion_months"
                type="number"
                min={1}
                max={120}
                defaultValue={state.values?.completion_months}
                className="h-11"
              />
            </Field>
            <Field id="bid_end" label={labels.bidEnd}>
              <Input id="bid_end" name="bid_end" type="date" defaultValue={state.values?.bid_end} className="h-11" />
            </Field>
            <Field id="region" label={labels.region}>
              <select suppressHydrationWarning id="region" name="region" defaultValue={state.values?.region ?? ""}
                className="h-11 w-full rounded-md border bg-card px-3 text-[15px] shadow-xs">
                <option value="">{labels.regionNone}</option>
                {REGIONS.map((r) => (
                  <option key={r} value={r}>{regionNames[r]}</option>
                ))}
              </select>
            </Field>
          </div>

          <Button type="submit" size="lg" disabled={pending}>
            {pending ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <FilePlus2 className="size-5" aria-hidden />}
            {pending ? labels.creating : labels.create}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id} className="text-[15px]">
        {label}
      </Label>
      {children}
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
    </div>
  );
}
