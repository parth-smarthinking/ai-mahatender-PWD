import type { ReactNode } from "react";

import { DraftHeader } from "@/components/drafts/draft-header";
import { shortTitle, when } from "@/components/drafts/draft-meta";
import { DraftIcon, type DraftIconName } from "@/components/drafts/icons";
import { loadDraft } from "@/components/drafts/load-draft";
import { wordsOf } from "@/components/drafts/setup-names";
import { getDictionary, getLocale, type Dictionary } from "@/i18n/dictionaries";
import { allItems, asItems, itemsTotal } from "@/lib/draft-items";
import { getDraftHistory, type HistoryEntry, type TemplateField } from "@/lib/drafts-api";
import { fill, formatINR } from "@/lib/format";

import "@/components/drafts/drafts.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.history.title };
}

/** Every change to the draft, newest first: who, when, what (the backend's audit log). */
export default async function DraftHistoryPage({ params }: PageProps<"/[lang]/officer/drafts/[id]/history">) {
  const [{ id }, dict, locale] = await Promise.all([params, getDictionary(), getLocale()]);
  const { draft, template } = await loadDraft(id, locale);
  const history = await getDraftHistory(id);
  const d = dict.drafts;
  const h = d.history;
  const names: Record<string, string> = d.templateNames;
  const actions: Record<string, string> = h.actions;
  const events = together([...history].reverse());

  const count = (action: string) => history.filter((e) => e.action === `tender_draft.${action}`);
  const totals = [
    { label: h.totals.versions, n: draft.versions.length, colours: "bg-[#e9f0ed] text-[#1f4f4b]" },
    { label: h.totals.changes, n: count("fields_changed").reduce((n, e) => n + changedIn(e).length, 0), colours: "bg-[#e8edf4] text-[#1f3a5f]" },
    { label: h.totals.ai, n: new Set(count("ai_read").flatMap((e) => Object.keys(record(e.after?.filled)))).size, colours: "bg-[#eeebfa] text-[#4a3ba8]" },
    { label: h.totals.downloads, n: count("downloaded").length, colours: "bg-[#f6efdd] text-[#7a5a16]" },
  ];

  return (
    <div className="dr-page">
      <DraftHeader draft={draft} active="history" d={d} locale={locale} />
      <div className="dr-history">
        <div className="flex max-w-[48.75rem] flex-col gap-3.5">
          <p className="text-[0.9375rem] text-muted-foreground">{h.hint}</p>
          {events.length === 0 && <p className="text-[0.8125rem] text-muted-foreground">{h.empty}</p>}
          <ol className="dr-timeline empty:hidden">
            {events.map((entries, i) => {
              const entry = entries[0];
              const [kind, icon] = looks[entry.action] ?? looks["tender_draft.created"];
              const rows = [...entries].reverse().flatMap((e) => details(e, template?.fields ?? [], names[draft.template_key] ?? draft.template_title, draft.tender?.reference_no, d));
              return (
                <li key={i} className="dr-event" data-kind={kind}>
                  <span className="dr-dot">
                    <DraftIcon name={icon} size={0.75} />
                  </span>
                  <div className="pk-card dr-eventCard">
                    <b>{actions[entry.action] ?? entry.action}</b>
                    <span>
                      {when(entry.at)} · {fill(h.by, { who: entry.by_name ?? entry.by ?? h.system })}
                    </span>
                    {rows.length > 0 && (
                      <dl>
                        {rows.map(([name, value], k) => [
                          <dt key={`${k}-name`}>{name}</dt>,
                          <dd key={`${k}-value`}>{value}</dd>,
                        ])}
                      </dl>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </div>

        <aside className="flex flex-col gap-3.5">
          <section aria-labelledby="so-far" className="pk-card flex flex-col gap-3 p-[1.125rem]">
            <h2 id="so-far" className="text-[0.875rem] font-bold tracking-normal">{h.soFar}</h2>
            <dl className="dr-totals">
              {totals.map((t) => (
                <div key={t.label} className={t.colours}>
                  <dt>{t.label}</dt>
                  <dd>{t.n}</dd>
                </div>
              ))}
            </dl>
          </section>
          <section aria-labelledby="legend" className="pk-card dr-legend">
            <h2 id="legend" className="text-[0.8125rem] font-bold tracking-normal text-foreground">{h.legend.title}</h2>
            <ul className="contents">
              {(["changed", "ai", "generated", "approved", "downloaded"] as const).map((kind) => (
                <li key={kind} data-kind={kind}>
                  <i aria-hidden />
                  {h.legend[kind]}
                </li>
              ))}
            </ul>
          </section>
          <div className="pk-note pk-note-mute">
            <DraftIcon name="lock" />
            <span>{h.locked}</span>
          </div>
        </aside>
      </div>
    </div>
  );
}

const looks: Record<string, [kind: string, icon: DraftIconName]> = {
  "tender_draft.created": ["created", "newPaper"],
  "tender_draft.ai_read": ["ai", "spark"],
  "tender_draft.fields_changed": ["changed", "pencil"],
  "tender_draft.setup_changed": ["changed", "pencil"],
  "tender_draft.upload_checked": ["created", "search"],
  "tender_draft.generated": ["generated", "makePaper"],
  "tender_draft.word_edited": ["changed", "pencil"],
  "tender_draft.pdf_made": ["generated", "makePaper"],
  "tender_draft.approved": ["approved", "shield"],
  "tender_draft.downloaded": ["downloaded", "download"],
};

const record = (v: unknown) => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

/** "dtp" -> "DTP", "dtp_docx" -> "DTP (Word)". */
function fileName(key: string, d: Dictionary["drafts"]): string {
  const [names, doc]: [Record<string, string>, string] = key.endsWith("_docx") ? [d.downloadWord, key.slice(0, -5)] : [d.doc, key];
  return names[doc] ?? key;
}

/** The fields that an entry changed. ("settled_conflicts" is a note of the backend, not a field.) */
const changedIn = (e: HistoryEntry) => Object.keys({ ...e.before, ...e.after }).filter((name) => name !== "settled_conflicts");

/** Files that one person downloaded in the same minute are one entry, with a line for each. */
function together(entries: HistoryEntry[]): HistoryEntry[][] {
  const out: HistoryEntry[][] = [];
  for (const e of entries) {
    const last = out.at(-1)?.[0];
    if (last && e.action === "tender_draft.downloaded" && last.action === e.action && last.by === e.by && when(last.at) === when(e.at)) out.at(-1)!.push(e);
    else out.push([e]);
  }
  return out;
}

/** A field's value as the form shows it: amounts as ₹ (Indian grouping), dates in India time. */
function shown(field: TemplateField | undefined, v: unknown, h: Dictionary["drafts"]["history"]): string {
  // A table: "3 items · ₹13,96,044", or "12 documents or criteria", rather than the raw list
  if (field?.type === "requirements" && Array.isArray(v)) return fill(h.requirementsCount, { n: v.length });
  if (v && typeof v === "object" && !Array.isArray(v)) return shown(field, allItems(v), h);
  if (Array.isArray(v)) return v.length ? `${fill(h.itemsCount, { n: v.length })} · ${formatINR(itemsTotal(asItems(v)).rounded)}` : h.empty_value;
  const text = v === null || v === undefined || v === "" ? h.empty_value : String(v);
  if (field?.type === "amount" && /^\d+$/.test(text)) return formatINR(Number(text));
  if (field?.type === "datetime" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(text)) return when(text);
  return text;
}

/** What happened, in a few readable lines (the backend's before and after, not raw JSON). */
function details(entry: HistoryEntry, fields: TemplateField[], template: string, tender: string | undefined, d: Dictionary["drafts"]): [ReactNode, ReactNode][] {
  const h = d.history;
  const field = (name: string) => fields.find((f) => f.name === name);
  const labelOf = (name: string) => field(name)?.label ?? name;
  const value = (name: string, v: unknown) => shown(field(name), v, h);
  const before = record(entry.before);
  const after = record(entry.after);
  const version = fill(h.versionN, { n: String(after.version) });

  switch (entry.action) {
    case "tender_draft.ai_read": {
      const names = (list: unknown) => ((list as { field: string }[] | undefined) ?? []).map((x) => labelOf(x.field)).join(", ");
      const rows: [string, ReactNode][] = [
        [h.filled, Object.keys(record(after.filled)).map(labelOf).join(", ")],
        [h.unclear, names(after.unclear)],
        [h.conflicts, names(after.conflicts)],
        [h.model, after.model ? <span key="model" className="font-mono font-medium">{String(after.model)}</span> : ""],
      ];
      return rows.filter(([, v]) => v !== "");
    }
    case "tender_draft.fields_changed":
      return changedIn(entry).sort((a, b) => fields.findIndex((f) => f.name === a) - fields.findIndex((f) => f.name === b)).map((name) => {
        const [old, now] = [before[name], after[name]];
        const list = [old, now].some((v) => v && typeof v === "object");
        return [
          labelOf(name),
          old === null || old === undefined ? (
            value(name, now)
          ) : (
            <span key={name}>
              {list ? value(name, old) : <s className="font-medium text-danger">{value(name, old)}</s>} → {value(name, now)}
            </span>
          ),
        ];
      });
    case "tender_draft.generated":
      return [[version, <span key="ok" className={after.checks_ok ? "text-[#1e7b45]" : "text-danger"}>{after.checks_ok ? h.checksOk : h.checksFailed}</span>]];
    case "tender_draft.word_edited":
      return [[fileName(String(after.document), d), version]];
    case "tender_draft.pdf_made": {
      const n = ((after.changes as unknown[] | undefined) ?? []).length;
      return [[version, n ? fill(d.word.changesTitle, { n }) : d.word.noChanges]];
    }
    case "tender_draft.approved":
      return [
        [h.version, String(after.version)],
        ...(tender ? [[h.tender, <span key="tender" className="font-mono">{tender}</span>] as [string, ReactNode]] : []),
      ];
    case "tender_draft.downloaded":
      return [[fileName(String(after.document), d), version]];
    case "tender_draft.upload_checked": {
      const failed = (after.failed as string[] | undefined) ?? [];
      const checks: Record<string, string> = d.checkNames;
      return [
        [fileName(String(after.document), d), version],
        ...(failed.length ? [[h.checksFailed, failed.map((c) => checks[c] ?? wordsOf(c)).join(", ")] as [string, ReactNode]] : []),
      ];
    }
    case "tender_draft.setup_changed":
      return [
        ...(before.office !== after.office ? [[d.setup.office, wordsOf(String(after.office))] as [string, ReactNode]] : []),
        [d.setup.works, ((after.work_types as string[] | undefined) ?? []).map(wordsOf).join(", ")],
      ];
    case "tender_draft.created":
      return [[d.template, shortTitle(template)], ...Object.entries(record(after.defaults)).map(([name, v]): [string, string] => [labelOf(name), value(name, record(v).value)])];
    default:
      return [];
  }
}
