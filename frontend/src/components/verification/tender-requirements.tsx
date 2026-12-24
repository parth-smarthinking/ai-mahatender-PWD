import { AlertTriangle, Sparkles, SquareCheckBig } from "lucide-react";

import { ActionButton } from "@/components/action-button";
import { AutoRefresh } from "@/components/auto-refresh";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { RequirementPicker, type PickRow } from "@/components/verification/requirement-picker";
import { getDictionary } from "@/i18n/dictionaries";
import { readRequirements } from "@/lib/evaluation-actions";
import { getRequirements, type RequirementPlace, type RequirementSuggestion } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { pageLink } from "@/lib/page-link";

/**
 * The AI reads the DTP, notice and corrigenda. The system ticks what is clear; the officer is
 * asked only about the rest.
 */
export async function TenderRequirements({
  locale,
  tenderId,
  canEdit,
}: {
  locale: string;
  tenderId: string;
  canEdit: boolean;
}) {
  const [dict, reading] = await Promise.all([getDictionary(), getRequirements(tenderId)]);
  if (!reading.has_files || (!reading.ai_on && !reading.job_id)) return null;
  const r = dict.requirements;
  const fields = { locale, tender_id: tenderId };
  const done = reading.status === "succeeded";
  const failed = !done && !reading.running && reading.job_id !== null;
  const open = reading.suggestions.filter((s) => !s.added);
  const added = reading.suggestions.filter((s) => s.added);
  const link = (p: { document_id: string; page: number }, words?: string) => pageLink(locale, tenderId, p, [words]);
  const docLabel = (t: string) => (t in dict.docTypes ? dict.docTypes[t as keyof typeof dict.docTypes] : t);
  const place = (p: RequirementPlace) => ({
    href: link(p, p.quote),
    label: `${p.filename} · ${fill(dict.decision.page, { n: p.page })}`,
  });

  function row(s: RequirementSuggestion): PickRow {
    return {
      key: s.key,
      title: s.title,
      values: Object.entries(s.params).map(([name, value]) =>
        `${dict.paramNames[name as keyof typeof dict.paramNames] ?? name}: ${value === "yes" ? r.yes : value === "no" ? r.no : value}`),
      how: s.kind !== "other" ? r.byRule
        : s.document_type ? fill(r.byDocument, { document: docLabel(s.document_type) })
        : s.conditional ? r.byYouSome : r.byYou,
      quote: s.quote,
      quoteChecked: s.quote_checked,
      unclear: s.unclear,
      ticked: !reading.ticked && s.listed && s.quote_checked && !s.unclear,
      places: [s, ...s.also].map(place),
    };
  }

  return (
    <Card className="border-info/30">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Sparkles className="size-5 text-info" aria-hidden />
          {r.title}
        </CardTitle>
        <CardDescription className="text-[15px]">{done ? (reading.ticked ? r.tickedHint : r.pickHint) : r.readHint}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <AutoRefresh active={reading.running} label={fill(r.reading, { n: reading.progress })} maxMinutes={20} />
        {failed && <p role="alert" className="rounded-xl bg-danger-soft p-3 text-sm text-danger">{r.failed}</p>}
        {done && !reading.current && (
          <p className="flex items-start gap-2 rounded-xl bg-warning-soft p-3 text-sm text-warning">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />{r.filesChanged}
          </p>
        )}
        {done && (
          <p className="text-sm text-muted-foreground">
            {reading.documents.map((d) => fill(r.readPages, { file: d.filename, n: d.pages })).join(" · ")}
          </p>
        )}
        {done && reading.boq.map((b) => (
          <p key={b.document_id} className="text-[15px]">
            {fill(r.boq, { file: b.filename, work: b.work })}
            {b.total !== null && <> · {fill(r.boqTotal, { total: b.total.toLocaleString("en-IN") })}</>}
          </p>
        ))}
        {reading.unread.length > 0 && (
          <p className="flex items-start gap-2 rounded-xl bg-warning-soft p-3 text-sm text-warning">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {fill(r.unread, { list: reading.unread.join(", ") })}
          </p>
        )}
        {reading.conflicts.length > 0 && (
          <div className="rounded-xl bg-warning-soft p-4 text-warning">
            <p className="flex items-center gap-2 font-medium"><AlertTriangle className="size-5" aria-hidden />{r.conflicts}</p>
            <ul className="mt-2 list-disc space-y-1 pl-9 text-[15px]">
              {reading.conflicts.map((text, i) => <li key={i}>{text}</li>)}
            </ul>
          </div>
        )}
        {reading.not_required.length > 0 && (
          <details>
            <summary className="cursor-pointer text-sm font-medium">{fill(r.notRequired, { n: reading.not_required.length })}</summary>
            <ul className="mt-2 space-y-1 text-sm">
              {reading.not_required.map((d, i) => (
                <li key={i}>
                  “{d.quote}”{" "}
                  <a className="text-primary underline" target="_blank" rel="noopener" href={link(d, d.quote)}>{place(d).label}</a>
                </li>
              ))}
            </ul>
          </details>
        )}
        {done && added.length > 0 && (
          <details className="rounded-xl bg-success-soft p-4">
            <summary className="cursor-pointer font-medium text-success">{fill(r.added, { n: added.length })}</summary>
            <ul className="mt-3 space-y-2 text-[15px]">
              {added.map((s) => (
                <li key={s.key} className="flex items-start gap-2">
                  <SquareCheckBig className="mt-0.5 size-5 shrink-0 text-success" aria-hidden />
                  <span>
                    {s.title}{" "}
                    <a className="text-primary underline" target="_blank" rel="noopener" href={link(s, s.quote)}>{fill(dict.decision.page, { n: s.page })}</a>
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
        {done && reading.suggestions.length === 0 && <p>{r.nothing}</p>}
        {done && open.length > 0 && reading.job_id && (
          <RequirementPicker
            key={`${reading.job_id} ${reading.ticked}`}
            fields={fields}
            jobId={reading.job_id}
            rows={open.filter((s) => s.listed).map(row)}
            general={open.filter((s) => !s.listed).map(row)}
            canEdit={canEdit && reading.current}
            labels={{ tickAll: r.tickAll, add: r.add, compare: r.compare, unclear: r.unclear, general: r.general }}
            errors={dict.actionErrors}
          />
        )}
        {reading.set_aside.length > 0 && (
          <details>
            <summary className="cursor-pointer text-sm font-medium">{fill(r.setAside, { n: reading.set_aside.length })}</summary>
            <ul className="mt-2 space-y-1 text-sm">
              {reading.set_aside.map((s, i) => (
                <li key={i}>
                  {s.title}{" "}
                  <a className="text-primary underline" target="_blank" rel="noopener" href={link(s)}>
                    {fill(dict.decision.page, { n: s.page })}
                  </a>{" "}
                  <span className="text-muted-foreground">{s.reason === "quote" ? r.asideQuote : s.reason === "later" ? r.asideLater : s.reason === "form" ? r.asideForm : r.asideCheck}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
        {canEdit && reading.ai_on && !reading.running && (
          <ActionButton
            action={readRequirements}
            fields={fields}
            label={reading.job_id ? r.readAgain : r.read}
            icon={<Sparkles className="size-5" aria-hidden />}
            variant={done ? "outline" : "default"}
            size={done ? "default" : "lg"}
            confirm={r.readConfirm}
            errors={dict.actionErrors}
          />
        )}
      </CardContent>
    </Card>
  );
}
