import { notFound } from "next/navigation";

import { draftName, draftTone, textOf } from "@/components/drafts/draft-meta";
import { DraftTabs } from "@/components/drafts/draft-tabs";
import { IdTag, PageHeader } from "@/components/page-header";
import { Pill } from "@/components/status-badge";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getDraft, getDraftHistory, listDraftTemplates, type HistoryEntry, type TemplateField } from "@/lib/drafts-api";
import { fill, formatDateTime, formatINR } from "@/lib/format";
import { asItems, itemsTotal } from "@/lib/draft-items";
import { isUuid } from "@/lib/tenders-api";
import type { Locale } from "@/i18n/config";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.history.title };
}

type Labels = Awaited<ReturnType<typeof getDictionary>>["drafts"];
const asRecord = (v: unknown) => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {});
const shown = (v: unknown, empty: string) => (v === null || v === undefined || v === "" ? empty : String(v));

/** A field's value as the form shows it: amounts as ₹ (Indian grouping), dates in India time. */
function display(field: TemplateField | undefined, v: unknown, empty: string, locale: Locale, itemsCount: string): string {
  // The Schedule B table: "3 items · ₹13,96,044" rather than the raw list
  if (Array.isArray(v)) return v.length ? `${fill(itemsCount, { n: v.length })} · ${formatINR(itemsTotal(asItems(v)).rounded)}` : empty;
  const text = shown(v, empty);
  if (field?.type === "amount" && /^\d+$/.test(text)) return formatINR(Number(text));
  if (field?.type === "datetime" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(text)) return formatDateTime(text, locale);
  return text;
}

/** What happened, in a few readable lines (the backend's before/after, not raw JSON). */
function Details({
  entry,
  fields,
  locale,
  d,
}: {
  entry: HistoryEntry;
  fields: TemplateField[];
  locale: Locale;
  d: Labels;
}) {
  const field = (name: string) => fields.find((f) => f.name === name);
  const labelOf = (name: string) => field(name)?.label ?? name;
  const value = (name: string, v: unknown) => display(field(name), v, d.history.empty_value, locale, d.history.itemsCount);
  const h = d.history;
  const before = asRecord(entry.before);
  const after = asRecord(entry.after);
  const rows: [string, string][] = [];

  switch (entry.action) {
    case "tender_draft.ai_read": {
      for (const [f, v] of Object.entries(asRecord(after.filled))) rows.push([`${h.filled}: ${labelOf(f)}`, value(f, v)]);
      for (const u of (after.unclear as { field: string; reason?: string }[] | undefined) ?? [])
        rows.push([`${h.unclear}: ${labelOf(u.field)}`, u.reason ?? ""]);
      for (const c of (after.conflicts as { field: string; text_says?: string }[] | undefined) ?? [])
        rows.push([`${h.conflicts}: ${labelOf(c.field)}`, value(c.field, c.text_says)]);
      if (after.model) rows.push(["", fill(h.model, { model: String(after.model) })]);
      break;
    }
    case "tender_draft.fields_changed":
      for (const f of Object.keys({ ...before, ...after }))
        rows.push([labelOf(f), `${value(f, before[f])} → ${value(f, after[f])}`]);
      break;
    case "tender_draft.generated":
      rows.push([fill(h.versionN, { n: String(after.version) }), after.checks_ok ? h.checksOk : h.checksFailed]);
      break;
    case "tender_draft.approved":
      rows.push(["", fill(h.versionN, { n: String(after.version) })]);
      break;
    case "tender_draft.downloaded":
      rows.push([d.doc[after.document as keyof typeof d.doc] ?? String(after.document), fill(h.versionN, { n: String(after.version) })]);
      break;
    case "tender_draft.created":
      for (const [f, v] of Object.entries(asRecord(after.defaults))) rows.push([labelOf(f), value(f, asRecord(v).value)]);
      break;
  }
  if (rows.length === 0) return null;
  return (
    <dl className="mt-2 space-y-1 text-sm">
      {rows.map(([k, v], i) => (
        <div key={i} className="flex flex-wrap gap-x-2">
          {k && <dt className="text-muted-foreground after:content-[':']">{k}</dt>}
          <dd className="font-medium break-words">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Every change to the draft, newest first: who, when, what (the backend's audit log). */
export default async function DraftHistoryPage({ params }: PageProps<"/[lang]/officer/drafts/[id]/history">) {
  const { id } = await params;
  if (!isUuid(id)) notFound();
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const d = dict.drafts;
  const [draft, templates] = await Promise.all([getDraft(id), listDraftTemplates()]);
  if (!draft) notFound();
  const history = await getDraftHistory(id);
  const fields = templates.find((t) => t.key === draft.template_key)?.fields ?? [];
  const base = `/${locale}/officer/drafts/${id}`;

  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/drafts`, label: d.title }}
        eyebrow={
          <>
            {textOf(draft, "notice_no") && <IdTag>{fill(d.noticeNo, { n: textOf(draft, "notice_no") })}</IdTag>}
            <Pill tone={draftTone[draft.status]} label={d.status[draft.status]} />
          </>
        }
        title={draftName(draft, d.untitled)}
        description={draft.template_title}
        actions={<DraftTabs base={base} active="history" labels={d.tabs} />}
      />

      <p className="mb-5 text-[15px] text-muted-foreground">{d.history.hint}</p>
      {history.length === 0 ? (
        <p className="rounded-2xl border border-dashed p-8 text-center text-muted-foreground">{d.history.empty}</p>
      ) : (
        <ol className="max-w-3xl space-y-0 border-l-2 border-border pl-6">
          {[...history].reverse().map((entry, i) => (
            <li key={i} className="relative pb-6">
              <span className="absolute top-1.5 -left-[31px] size-3 rounded-full border-2 border-card bg-primary" aria-hidden />
              <p className="font-semibold">{d.history.actions[entry.action as keyof typeof d.history.actions] ?? entry.action}</p>
              <p className="text-sm text-muted-foreground">
                {formatDateTime(entry.at, locale)} · {fill(d.history.by, { who: entry.by })}
              </p>
              <Details entry={entry} fields={fields} locale={locale} d={d} />
            </li>
          ))}
        </ol>
      )}
    </>
  );
}
