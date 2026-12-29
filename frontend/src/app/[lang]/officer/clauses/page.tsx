import Link from "next/link";

import { DraftIcon } from "@/components/drafts/icons";
import { wordsOf } from "@/components/drafts/setup-names";
import { ClauseEditor } from "@/features/clauses/components/clause-editor";
import { ClauseFilters } from "@/features/clauses/components/clause-filters";
import { ClauseHistory } from "@/features/clauses/components/clause-history";
import { ClauseList } from "@/features/clauses/components/clause-list";
import { ClausePreview } from "@/features/clauses/components/clause-preview";
import { getClauseHistory, getClauses } from "@/features/clauses/server/queries";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { requireUser } from "@/lib/auth";
import { getSetupOptions } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

import "@/components/drafts/drafts.css";
import "@/features/clauses/components/clauses.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.clauses.title };
}

/**
 * Administrators: the clauses the DTP is built from and the kinds of work each is for.
 * ?division= &format= &section= &work_type= &off=1 choose the list; ?clause=<id> opens one
 * (&tab=history its changes), ?clause=new an empty one.
 */
export default async function ClausesPage({ searchParams }: PageProps<"/[lang]/officer/clauses">) {
  const [dict, locale, query] = await Promise.all([getDictionary(), getLocale(), searchParams]);
  await requireUser(["admin"], locale); // officers who are not admins are sent home
  const c = dict.drafts.clauses;
  const text = (key: string) => (typeof query[key] === "string" ? query[key] : "");

  const options = await getSetupOptions();
  const division = options?.find((o) => o.division === text("division")) ?? options?.find((o) => o.yours) ?? options?.[0];
  const format = division?.formats.find((f) => f.key === text("format")) ?? division?.formats[0];
  const all = division && format && (await getClauses(division.division, format.key));

  const head = (
    <div className="pk-title">
      <div className="min-w-[min(100%,26.25rem)] flex-1">
        <h1>{c.title}</h1>
        <p>{c.subtitle}</p>
      </div>
    </div>
  );
  if (!all) {
    return (
      <div className="dr-page">
        {head}
        <p className="pk-note pk-note-info">
          <DraftIcon name="info" /> {c.notReady}
        </p>
      </div>
    );
  }

  const values = { division: division.division, format: format.key, section: text("section"), work: text("work_type"), off: text("off") === "1" };
  const works = Object.fromEntries(division.work_types.map((w) => [w.key, w.title]));
  const names: Record<string, string> = c.sections;
  // The sections of this format, in printing order, and any other a clause still stands in
  const sections = [...new Set([...format.sections, ...all.map((x) => x.section)])].map((key) => ({ key, title: names[key] ?? wordsOf(key) }));
  const list = all.filter((x) => (values.off || x.active) && (!values.section || x.section === values.section) && (!values.work || x.labels.includes(values.work)));

  const open = text("clause");
  const clause = all.find((x) => x.id === open);
  const history = clause && text("tab") === "history" ? await getClauseHistory(clause.id) : undefined;
  const href = (extra: Record<string, string>) => {
    const params = { division: values.division, format: values.format, section: values.section, work_type: values.work, off: values.off ? "1" : "", ...extra };
    return `/${locale}/officer/clauses?${new URLSearchParams(Object.entries(params).filter(([, v]) => v))}`;
  };

  return (
    <div className="dr-page">
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-0 flex-1">{head}</div>
        <Link href={href({ clause: "new" })} scroll={false} className="pk-btn">
          <DraftIcon name="newPaper" /> {c.add}
        </Link>
      </div>
      <ClauseFilters
        values={values}
        divisions={options!.map((o) => ({ value: o.division, label: o.title }))}
        formats={division.formats.map((f) => ({ value: f.key, label: f.title }))}
        sections={sections.map((s) => ({ value: s.key, label: s.title }))}
        works={division.work_types.map((w) => ({ value: w.key, label: w.title }))}
        labels={c.filters}
      />
      <div className="cl-columns" data-open={!!clause || open === "new"}>
        <div className="flex min-w-0 flex-col gap-4">
          <p role="status" className="text-[0.8125rem] text-muted-foreground">{fill(c.count, { n: list.length, total: all.length })}</p>
          <ClauseList
            clauses={list}
            open={clause?.id}
            href={(id) => href({ clause: id })}
            works={works}
            sections={names}
            labels={{ ...c.list, title: c.title, allWorks: c.allWorks }}
          />
          <ClausePreview
            key={`${values.division}-${values.format}`}
            locale={locale}
            division={values.division}
            format={values.format}
            works={division.work_types}
            sections={names}
            labels={{ ...c.preview, allWorks: c.allWorks }}
            errors={dict.actionErrors}
          />
        </div>
        {(clause || open === "new") && (
          <section aria-labelledby="clause" className="pk-card flex min-w-0 flex-col gap-4 p-[1.25rem]">
            <div className="flex items-start gap-3">
              <h2 id="clause" className="min-w-0 flex-1 text-[1.125rem] font-extrabold tracking-normal break-words">{clause ? clause.title : c.newClause}</h2>
              <Link href={href({})} scroll={false} className="pk-btn2 dr-low">{dict.common.close}</Link>
            </div>
            {clause && (
              <nav aria-label={clause.title} className="pk-tabs self-start">
                <Link href={href({ clause: clause.id })} scroll={false} aria-current={history ? undefined : "page"}>
                  <DraftIcon name="editPaper" /> {c.edit}
                </Link>
                <Link href={href({ clause: clause.id, tab: "history" })} scroll={false} aria-current={history ? "page" : undefined}>
                  <DraftIcon name="history" /> {c.history.title}
                </Link>
              </nav>
            )}
            {history ? (
              <ClauseHistory entries={history} works={works} labels={{ ...c.history, by: dict.drafts.history.by, system: dict.drafts.history.system }} />
            ) : (
              <>
                <p className="pk-note pk-note-warn">
                  <DraftIcon name="warning" /> {c.live}
                </p>
                <ClauseEditor
                  key={clause?.id ?? "new"}
                  locale={locale}
                  division={values.division}
                  format={values.format}
                  clause={clause}
                  works={division.work_types}
                  sections={sections}
                  labels={c.editor}
                  errors={dict.actionErrors}
                />
              </>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
