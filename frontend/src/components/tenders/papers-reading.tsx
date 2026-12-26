import { ActionButton } from "@/components/action-button";
import { AutoRefresh } from "@/components/auto-refresh";
import { RegisterSection } from "@/components/register";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import { readRequirements } from "@/lib/evaluation-actions";
import type { RequirementPlace, RequirementSuggestion, TenderReading } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { pageLink } from "@/lib/page-link";

import { SuggestionPicker, type PickRow } from "./suggestion-picker";

/** What the AI found in the tender's papers, in numbers; what contradicts itself; and "read again". */
export function PapersReading({ reading, fields, canEdit, dict, locale }: { reading: TenderReading | null; fields: Record<string, string>; canEdit: boolean; dict: Dictionary; locale: Locale }) {
  const r = dict.reading;
  if (!reading) {
    return (
      <RegisterSection id="papers-reading" title={r.title}>
        <p className="px-4 py-3.5 text-[0.8125rem]">{r.unavailable}</p>
      </RegisterSection>
    );
  }
  const done = reading.status === "succeeded";
  const failed = !done && !reading.running && reading.job_id !== null;
  const pages = reading.documents.reduce((sum, doc) => sum + doc.pages, 0);
  const counts = [
    { label: r.added, value: reading.suggestions.filter((s) => s.added).length },
    { label: r.aside, value: reading.set_aside.length + reading.not_required.length },
    { label: r.conflicts, value: reading.conflicts.length, bad: true },
    { label: r.unread, value: reading.unread.length, bad: true },
  ];
  return (
    <RegisterSection id="papers-reading" title={r.title}>
      <div className="flex flex-col gap-2.5 px-4 py-3.5 text-[0.8125rem]">
        <AutoRefresh active={reading.running} label={fill(r.running, { n: reading.progress })} maxMinutes={20} />
        {failed && (
          <p role="alert" className="rg-box rg-red">
            {r.failed}
          </p>
        )}
        {done && <p>{fill(r.read, { n: pages, files: reading.documents.map((doc) => doc.filename).join(", ") })}</p>}
        {!done && !reading.running && !failed && <p>{!reading.has_files ? r.noFiles : reading.ai_on ? r.notYet : r.off}</p>}
        {done && !reading.current && <p className="rg-box rg-amber">{r.changed}</p>}
        {done && (
          <dl className="grid grid-cols-[1fr_auto] gap-y-1.5">
            {counts.map(({ label, value, bad }) => (
              <div key={label} className="contents">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className={bad && value > 0 ? "font-bold text-danger" : "font-bold"}>{value}</dd>
              </div>
            ))}
          </dl>
        )}
        {reading.conflicts.map((text, i) => (
          <p key={i} className="rg-box border-[#edb4b0] bg-[#fbe9e8] p-2.5 text-[0.75rem] text-[#7a1a14]">
            <b>{r.conflict}</b> {text}
          </p>
        ))}
        {reading.unread.length > 0 && <p className="text-[0.75rem] text-muted-foreground">{fill(dict.requirements.unread, { list: reading.unread.join(", ") })}</p>}
        {reading.set_aside.length + reading.not_required.length > 0 && (
          <details className="text-[0.75rem]">
            <summary className="cursor-pointer font-semibold">{r.aside}</summary>
            <ul className="mt-1.5 flex flex-col gap-1.5">
              {[...reading.set_aside.map((s) => ({ ...s, words: s.title })), ...reading.not_required.map((s) => ({ ...s, words: `“${s.quote}”` }))].map((s, i) => (
                <li key={i}>
                  {s.words}{" "}
                  <a className="rg-link" target="_blank" rel="noopener" href={pageLink(locale, fields.tender_id, s, [s.quote])}>
                    {fill(dict.decision.page, { n: s.page })}
                  </a>
                </li>
              ))}
            </ul>
          </details>
        )}
        {canEdit && reading.ai_on && reading.has_files && !reading.running && (
          <ActionButton action={readRequirements} fields={fields} label={reading.job_id ? r.again : r.start} confirm={dict.requirements.readConfirm}
            errors={dict.actionErrors} look="rg-btn2 h-9 w-full" />
        )}
      </div>
    </RegisterSection>
  );
}

/** The suggestions the system did not put on the checklist by itself. Nothing if there are none. */
export function OpenSuggestions({ reading, fields, canEdit, dict, locale }: { reading: TenderReading; fields: Record<string, string>; canEdit: boolean; dict: Dictionary; locale: Locale }) {
  const r = dict.requirements;
  const open = reading.suggestions.filter((s) => !s.added);
  if (reading.status !== "succeeded" || !reading.job_id || open.length === 0) return null;
  const docLabel = (t: string) => (t in dict.docTypes ? dict.docTypes[t as keyof typeof dict.docTypes] : t);
  const place = (p: RequirementPlace) => ({
    href: pageLink(locale, fields.tender_id, p, [p.quote]),
    label: `${p.filename} · ${fill(dict.decision.page, { n: p.page })}`,
  });
  const row = (s: RequirementSuggestion): PickRow => ({
    key: s.key,
    title: s.title,
    values: Object.entries(s.params).map(
      ([name, value]) => `${dict.paramNames[name as keyof typeof dict.paramNames] ?? name}: ${value === "yes" ? r.yes : value === "no" ? r.no : value}`,
    ),
    how:
      s.kind !== "other" ? r.byRule
      : s.document_type ? fill(r.byDocument, { document: docLabel(s.document_type) })
      : s.conditional ? r.byYouSome
      : r.byYou,
    quote: s.quote,
    quoteChecked: s.quote_checked,
    unclear: s.unclear,
    ticked: !reading.ticked && s.listed && s.quote_checked && !s.unclear,
    places: [s, ...s.also].map(place),
  });
  return (
    <RegisterSection id="open-suggestions" title={dict.reading.openTitle}>
      <SuggestionPicker
        key={`${reading.job_id} ${reading.ticked}`}
        fields={fields}
        jobId={reading.job_id}
        rows={open.filter((s) => s.listed).map(row)}
        general={open.filter((s) => !s.listed).map(row)}
        canEdit={canEdit && reading.current}
        labels={r}
        errors={dict.actionErrors}
      />
    </RegisterSection>
  );
}
