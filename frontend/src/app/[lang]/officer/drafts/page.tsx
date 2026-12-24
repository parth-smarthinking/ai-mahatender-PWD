import { ChevronRight, FilePlus2 } from "lucide-react";
import Link from "next/link";

import { draftName, draftTone, textOf } from "@/components/drafts/draft-meta";
import { TemplatePicker } from "@/components/drafts/template-picker";
import { PageHeader } from "@/components/page-header";
import { Pill } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { listDrafts, listDraftTemplates } from "@/lib/drafts-api";
import { formatDateTime } from "@/lib/format";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.title };
}

/**
 * "Create tender with AI" (feature D): pick the template and fill its form in steps, and the
 * earlier drafts of this department. A draft without documents yet opens in its steps.
 * (Starting from typed or spoken text is not shown here: components/drafts/start-draft-form.tsx
 * is kept for it, unused, and the backend's /transcribe and /read still work.)
 */
export default async function DraftsPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const d = dict.drafts;
  const names: Record<string, string> = d.templateNames; // a template not named there keeps its own title
  const [templates, drafts] = await Promise.all([listDraftTemplates(), listDrafts()]);
  const recent = [...drafts].sort((a, b) => b.updated_at.localeCompare(a.updated_at));

  return (
    <>
      <PageHeader title={d.title} description={d.subtitle} />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 font-display text-2xl font-extrabold tracking-tight">
              <FilePlus2 className="size-5 text-brand-accent" aria-hidden />
              {d.startTitle}
            </CardTitle>
            <p className="text-[15px] text-muted-foreground">{d.startHint}</p>
          </CardHeader>
          <CardContent>
            <TemplatePicker
              locale={locale}
              templates={templates.map((t) => ({
                key: t.key,
                title: names[t.key] ?? t.title,
                search: t.title, // the English name can be searched on the Marathi page too
                division: t.division,
                steps: t.steps.length,
                fields: t.fields.length,
              }))}
              labels={d.picker}
              errors={dict.actionErrors}
            />
          </CardContent>
        </Card>

        <section aria-labelledby="drafts-list" className="space-y-3">
          <h2 id="drafts-list" className="flex items-baseline justify-between gap-3">
            <span className="font-display text-2xl font-extrabold tracking-tight">{d.listTitle}</span>
            <span className="figures font-mono text-sm text-muted-foreground">{String(recent.length).padStart(2, "0")}</span>
          </h2>
          {recent.length === 0 ? (
            <p className="rounded-md border border-dashed p-8 text-center text-muted-foreground">{d.listEmpty}</p>
          ) : (
            /* A register: one ruled sheet, each row led by its notice number */
            <ul className="divide-y divide-rule overflow-hidden rounded-md border bg-card shadow-paper">
              {recent.map((draft) => {
                const notice = textOf(draft, "notice_no");
                return (
                  <li key={draft.id}>
                    <Link
                      href={`/${locale}/officer/drafts/${draft.id}${draft.versions.length === 0 ? "/form" : ""}`}
                      className="group flex items-start gap-4 px-4 py-4 transition-colors duration-150 hover:bg-muted/50"
                    >
                      <span className="w-14 shrink-0 text-right" aria-hidden={!notice}>
                        <span className="block text-[10px] tracking-[0.12em] text-muted-foreground uppercase font-bold">{d.noticeShort}</span>
                        <span className="figures block font-display text-[1.75rem] leading-none font-extrabold tracking-tight">{notice || "—"}</span>
                      </span>
                      <div className="min-w-0 flex-1 space-y-1.5 border-l border-rule pl-4">
                        <p className="line-clamp-2 leading-snug font-semibold group-hover:underline">{draftName(draft, d.untitled)}</p>
                        <p className="line-clamp-1 text-sm text-muted-foreground">{draft.template_title}</p>
                        <div className="flex flex-wrap items-center gap-2 pt-0.5">
                          <Pill tone={draftTone[draft.status]} label={d.status[draft.status]} />
                          <span className="figures text-[13px] text-muted-foreground">{formatDateTime(draft.updated_at, locale)}</span>
                        </div>
                      </div>
                      <ChevronRight className="mt-1 size-5 shrink-0 text-muted-foreground transition-transform duration-150 group-hover:translate-x-0.5" aria-hidden />
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
