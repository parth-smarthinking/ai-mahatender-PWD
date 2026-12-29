import Link from "next/link";

import { ChosenTemplate } from "@/components/drafts/chosen-template";
import { draftName, shortTitle, textOf, when } from "@/components/drafts/draft-meta";
import { DraftIcon } from "@/components/drafts/icons";
import { SetupForm } from "@/components/drafts/setup-form";
import { setupNames } from "@/components/drafts/setup-names";
import { StatusChip } from "@/components/drafts/status-chip";
import { TemplatePicker } from "@/components/drafts/template-picker";
import { WorkChips } from "@/components/drafts/work-chips";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getDraftAi, getSetupOptions, listDrafts, listDraftTemplates, type SetupOptions } from "@/lib/drafts-api";

import "@/components/drafts/drafts.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).drafts.title };
}

/**
 * "Create tender with AI" (feature D): set the tender up (division, office, kinds of work) and
 * fill its form in steps; and the earlier drafts of this department. While the backend has no
 * setups, a tender starts from a division's template instead.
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
      {mayCreate ? <Start office={user?.office?.en ?? ""} admin={user?.role === "admin"} upload={upload} /> : <p className="pk-note pk-note-info">{d.officersOnly}</p>}
    </div>
  );
}

async function Start({ office, admin, upload }: { office: string; admin: boolean; upload: string }) {
  const [dict, locale, templates, drafts, setups, aiOn] = await Promise.all([
    getDictionary(),
    getLocale(),
    listDraftTemplates(),
    listDrafts(),
    getSetupOptions(),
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
  // A division without a setup yet is in the same list, and starts its older form
  const older: SetupOptions[] = choices
    .filter((t) => !setups?.some((o) => t.key.startsWith(`${o.division}_b1_`)))
    .map((t) => ({ division: t.key, title: t.title, yours: t.yours, formats: [], offices: [], work_types: [], template_key: t.key }));
  const divisions = [...(setups ?? []), ...older].sort((a, b) => a.title.localeCompare(b.title));
  const own = divisions.filter((o) => o.yours);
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
              <p className="dr-lead">{setups ? d.setup.startHint : d.startHint}</p>
            </div>
          </div>
          {setups ? (
            <SetupForm
              locale={locale}
              options={admin || own.length === 0 ? divisions : own}
              admin={admin}
              aiOn={aiOn === true}
              uploadHref={upload}
              labels={{
                ...d.setup,
                reading: d.reading,
                upload: d.uploadInstead,
                noOffice: d.noOffice,
                describe: { ...d.describe, title: d.setup.describe, textLabel: d.textLabel, reading: d.reading, aiOff: d.aiOff, mic: d.mic },
              }}
              errors={dict.actionErrors}
            />
          ) : (
            <TemplatePicker locale={locale} templates={choices} labels={d.picker} noOffice={d.noOffice} errors={dict.actionErrors} />
          )}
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
              const setup = draft.setup && setupNames(draft.setup, setups);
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
                      <span className="text-[0.75rem] text-muted-foreground">{setup ? setup.office : shortTitle(names[draft.template_key] ?? draft.template_title)}</span>
                      {setup && (
                        <span className="flex flex-wrap gap-1.5">
                          <WorkChips works={setup.works} />
                        </span>
                      )}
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
        </div>
      </div>
    </ChosenTemplate>
  );
}
