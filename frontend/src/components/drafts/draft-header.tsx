import Link from "next/link";
import type { ReactNode } from "react";

import { IdTag } from "@/components/page-header";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import type { Draft } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

import { draftName, textOf } from "./draft-meta";
import { DraftIcon, type DraftIconName } from "./icons";
import { StatusChip } from "./status-chip";

type Tab = "form" | "draft" | "history";
const tabs: { id: Tab; path: string; icon: DraftIconName }[] = [
  { id: "form", path: "/form", icon: "steps" },
  { id: "draft", path: "", icon: "editPaper" },
  { id: "history", path: "/history", icon: "history" },
];

/** The head of one draft's three pages: the way back, its notice and state, its name, the tabs. */
export function DraftHeader({ draft, active, note, d, locale }: { draft: Draft; active: Tab; note?: ReactNode; d: Dictionary["drafts"]; locale: Locale }) {
  const list = `/${locale}/officer/drafts`;
  const notice = textOf(draft, "notice_no");
  const names: Record<string, string> = d.templateNames;
  return (
    <div className="pk-title">
      <div className="dr-head">
        <div className="flex flex-wrap items-center gap-3">
          <Link href={list} aria-label={d.title} title={d.title} className="pk-back">
            <DraftIcon name="arrowLeft" />
          </Link>
          <span className="pk-line" aria-hidden />
          {notice && <IdTag>{fill(d.noticeNo, { n: notice })}</IdTag>}
          <StatusChip status={draft.status} labels={d.status} />
          {note && <span className="text-[0.75rem] text-[#8a877f]">{note}</span>}
        </div>
        <h1 className="mt-3 break-words">{draftName(draft, d.untitled)}</h1>
        <p>{names[draft.template_key] ?? draft.template_title}</p>
      </div>
      <nav aria-label={d.tabs.label} className="pk-tabs">
        {tabs.map(({ id, path, icon }) => (
          <Link key={id} href={`${list}/${draft.id}${path}`} aria-current={active === id ? "page" : undefined}>
            <DraftIcon name={icon} /> {d.tabs[id]}
          </Link>
        ))}
      </nav>
    </div>
  );
}
