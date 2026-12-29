import type { ReactNode } from "react";

import type { Dictionary } from "@/i18n/dictionaries";
import type { Draft, RequirementRow } from "@/lib/drafts-api";
import { formatPaise, itemsTotal } from "@/lib/draft-items";
import { fill } from "@/lib/format";

import { ClauseGroups } from "./clause-groups";
import type { SubWorkItems } from "./items-by-subwork";
import { moneyRows } from "./money-rows";
import { moneyText, wordsOf, type SetupNames } from "./setup-names";
import { WorkChips } from "./work-chips";

/* What the review of a draft with a setup shows besides the plain values. */

function Line({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="dr-row">
      <dt className="dr-rowName">{name}</dt>
      <dd className="dr-value flex-wrap">{children}</dd>
    </div>
  );
}

export function SetupReview({ names, d }: { names: SetupNames; d: Dictionary["drafts"] }) {
  return (
    <section aria-labelledby="review-setup">
      <h3 id="review-setup" className="dr-group">{d.setup.title}</h3>
      <dl>
        <Line name={d.setup.division}><b className="font-semibold">{names.division}</b></Line>
        <Line name={d.setup.office}><b className="font-semibold">{names.office}</b></Line>
        <Line name={d.setup.works}><WorkChips works={names.works} /></Line>
      </dl>
    </section>
  );
}

/** Each sub-work with its number of items and subtotal, then the grand total: the backend's figures where it gives them. */
export function SubWorksReview({ draft, works, d }: { draft: Draft; works: SubWorkItems[]; d: Dictionary["drafts"] }) {
  const lines = works.map((w) => {
    const official = draft.sub_works?.find((s) => s.work_type === w.key);
    const amount = Number(official?.subtotal);
    return {
      title: official?.title ?? w.title,
      count: official?.items_count ?? w.rows.length,
      subtotal: official?.subtotal != null && Number.isFinite(amount) ? amount : itemsTotal(w.rows).total,
    };
  });
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-2 text-[0.8125rem]">
      {lines.map((l, i) => (
        <p key={i} className="flex flex-wrap justify-between gap-x-3">
          <span>
            <b>{fill(d.subWorks.heading, { n: i + 1, work: l.title })}</b> · {fill(d.steps.itemsCount, { n: l.count })}
          </span>
          <span className="font-mono">{formatPaise(l.subtotal)}</span>
        </p>
      ))}
      <p className="flex flex-wrap justify-between gap-x-3 border-t border-[#e4e2dd] pt-2 font-bold">
        {d.subWorks.grandTotal} <span className="font-mono">{formatPaise(lines.reduce((sum, l) => sum + Math.round(l.subtotal * 100), 0) / 100)}</span>
      </p>
    </div>
  );
}

export function MoneyReview({ draft, d }: { draft: Draft; d: Dictionary["drafts"] }) {
  return (
    <dl>
      {moneyRows(draft, d.money.names, true).map((r) => (
        <Line key={r.name} name={r.label}>
          <b className="font-semibold">{moneyText(r.name, r.value) || d.steps.empty}</b>
          {r.overridden && <span className="pk-chip pk-amber">{d.money.changed}</span>}
          {r.error && <span className="pk-hint dr-hintBad basis-full">{r.error}</span>}
          {r.warnings.map((w) => (
            <span key={w} className="pk-hint dr-hintWarn basis-full">{w}</span>
          ))}
        </Line>
      ))}
    </dl>
  );
}

/** The documents and criteria that will be asked. */
export function RequirementsReview({ rows, dict }: { rows: RequirementRow[]; dict: Dictionary }) {
  const docTypes: Record<string, string> = dict.docTypes;
  const paramNames: Record<string, string> = dict.paramNames;
  const asked = rows.filter((r) => r.included !== false);
  if (asked.length === 0) return <span className="font-semibold">{dict.drafts.steps.empty}</span>;
  return (
    <ol className="flex min-w-0 flex-1 list-decimal flex-col gap-2 pl-5 text-[0.8125rem]">
      {asked.map((r) => (
        <li key={r.code} className="break-words">
          <b className="font-semibold">{r.title}</b>
          {r.custom && <span className="pk-chip pk-gold ml-2">{dict.drafts.requirements.byYou}</span>}
          <span className="block text-[0.75rem] text-muted-foreground">
            {[
              ...r.documents.map((x) => docTypes[x] ?? (/^[a-z\d_]+$/.test(x) ? wordsOf(x) : x)),
              ...Object.entries(r.params).map(([k, v]) => (r.custom && k === "note" ? String(v) : `${paramNames[k] ?? wordsOf(k)}: ${k === "percent_of" ? (paramNames[v] ?? v) : v}`)),
            ].join(" · ")}
          </span>
        </li>
      ))}
    </ol>
  );
}

export function ClausesReview({ draft, names, d }: { draft: Draft; names: SetupNames; d: Dictionary["drafts"] }) {
  const clauses = draft.clauses_preview ?? [];
  return (
    <section aria-labelledby="review-clauses">
      <h3 id="review-clauses" className="dr-group">
        {d.clauses.printed} ({clauses.length})
      </h3>
      <p className="pk-hint mb-3">{clauses.length ? d.clauses.printedHint : d.clauses.none}</p>
      <ClauseGroups clauses={clauses} works={Object.fromEntries(names.works.map((w) => [w.key, w.title]))} sections={d.clauses.sections} allWorks={d.clauses.allWorks} />
    </section>
  );
}
