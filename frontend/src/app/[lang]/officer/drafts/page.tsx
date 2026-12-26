import Link from "next/link";

import { ChosenTemplate } from "@/components/drafts/chosen-template";
import { DescribeWork } from "@/components/drafts/describe-work";
import { draftName, shortTitle, textOf, when } from "@/components/drafts/draft-meta";
import { DraftIcon } from "@/components/drafts/icons";
import { StatusChip } from "@/components/drafts/status-chip";
import { TemplatePicker } from "@/components/drafts/template-picker";
import { rich } from "@/components/paper";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getDraftAi, listDrafts, listDraftTemplates } from "@/lib/drafts-api";

import "@/components/drafts/drafts.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.title };
}

/**
 * "Create tender with AI" (feature D): pick the template and fill its form in steps, or describe
 * the work and let the AI fill it; and the earlier drafts of this department.
 */
export default async function DraftsPage() {
  const [dict, locale, user] = await Promise.all([getDictionary(), getLocale(), getCurrentUser()]);
  const d = dict.drafts;
  const mayCreate = user?.role !== "evaluator"; // the backend refuses the rest to an evaluator
  const upload = `/${locale}/officer/tenders/upload`;

  return (
    <div className="dr-page">
      <div className="pk-title">
        <div className="min-w-[min(100%,26.25rem)] flex-1">
          <span className="pk-eyebrow">
            <DraftIcon name="spark" size={0.875} /> {d.eyebrow}
          </span>
          <h1 className="mt-2">{d.title}</h1>
          <p>{d.subtitle}</p>
        </div>
        {mayCreate && (
          <Link href={upload} className="pk-btn2">
            <DraftIcon name="upload" /> {d.uploadInstead}
          </Link>
        )}
      </div>
      {mayCreate ? <Start office={user?.office?.en ?? ""} upload={upload} /> : <p className="pk-note pk-note-info">{d.officersOnly}</p>}
    </div>
  );
}

async function Start({ office, upload }: { office: string; upload: string }) {
  const [dict, locale, templates, drafts, aiOn] = await Promise.all([
    getDictionary(),
    getLocale(),
    listDraftTemplates(),
    listDrafts(),
    getDraftAi(),
  ]);
  const d = dict.drafts;
  const names: Record<string, string> = d.templateNames; // a template not named there keeps its own title
  const recent = [...drafts].sort((a, b) => b.updated_at.localeCompare(a.updated_at));

  const choices = templates
    .map((t) => ({
      key: t.key,
      title: names[t.key] ?? t.title,
      search: t.title,
      division: t.division,
      // "south_mumbai_b1_v1" is of the office "South Mumbai B-1 (Elec.) Division"
      yours: office.toLowerCase().includes(t.key.split("_b1_")[0].replaceAll("_", " ")),
      steps: t.steps.length,
      fields: t.fields.length,
    }))
    .sort((a, b) => a.search.localeCompare(b.search));
  const first = choices.find((t) => t.yours) ?? (choices.length === 1 ? choices[0] : undefined);

  return (
    <ChosenTemplate initial={first?.key ?? ""}>
      <div className="dr-start">
        <section aria-labelledby="start" className="pk-card">
          <div className="flex items-start gap-3.5 px-[1.375rem] pt-5 pb-1.5">
            <span className="pk-icon dr-iconBig pk-icon-teal">
              <DraftIcon name="newPaper" />
            </span>
            <div>
              <h2 id="start" className="dr-h2">{d.startTitle}</h2>
              <p className="dr-lead">{d.startHint}</p>
            </div>
          </div>
          <TemplatePicker locale={locale} templates={choices} labels={d.picker} noOffice={d.noOffice} errors={dict.actionErrors} />
        </section>

        <div className="flex flex-col gap-4">
          <div className="flex items-baseline gap-2.5">
            <h2 id="drafts-list" className="flex-1 text-[1.125rem] font-extrabold tracking-normal">{d.listTitle}</h2>
            <span className="font-mono text-[0.8125rem] font-bold text-info">{String(recent.length).padStart(2, "0")}</span>
          </div>
          <ul aria-labelledby="drafts-list" className="pk-card">
            {recent.length === 0 && <li className="px-[1.125rem] py-4 text-[0.8125rem] text-muted-foreground">{d.listEmpty}</li>}
            {recent.map((draft) => {
              const editing = draft.status === "editing";
              return (
                <li key={draft.id}>
                  {/* A draft still being filled opens in its steps, the others with their documents */}
                  <Link href={`/${locale}/officer/drafts/${draft.id}${editing ? "/form" : ""}`} className="dr-draft">
                    <span className="dr-notice">
                      <span>{d.noticeShort}</span>
                      <b>{textOf(draft, "notice_no") || "–"}</b>
                    </span>
                    <span className="pk-line h-11" aria-hidden />
                    <span className="flex min-w-0 flex-1 flex-col gap-1">
                      <b className="text-[0.875rem] leading-[1.35] break-words">{draftName(draft, d.untitled)}</b>
                      <span className="text-[0.75rem] text-muted-foreground">{shortTitle(names[draft.template_key] ?? draft.template_title)}</span>
                      <span className="mt-0.5 flex flex-wrap items-center gap-2">
                        <StatusChip status={draft.status} labels={d.status} />
                        <span className="text-[0.71875rem] text-[#8a877f]">{when(draft.updated_at)}</span>
                      </span>
                    </span>
                    <span className="text-[#8a877f]">
                      <DraftIcon name="chevron" size={1.125} />
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>

          <DescribeWork
            locale={locale}
            aiOn={aiOn}
            labels={{
              ...d.describe,
              textLabel: d.textLabel,
              read: d.readButton,
              reading: d.reading,
              aiOff: d.aiOff,
              noOffice: d.noOffice,
              pickFirst: d.picker.pickFirst,
              mic: d.mic,
            }}
            errors={dict.actionErrors}
          />

          <div className="pk-note pk-note-info">
            <DraftIcon name="info" />
            <span>
              {rich(d.oldSystem, {
                link: (
                  <Link href={upload} className="font-bold underline">
                    {d.oldSystemLink}
                  </Link>
                ),
              })}
            </span>
          </div>
        </div>
      </div>
    </ChosenTemplate>
  );
}
