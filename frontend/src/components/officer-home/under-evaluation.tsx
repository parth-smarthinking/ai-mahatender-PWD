import Link from "next/link";

import { IdTag } from "@/components/page-header";
import { IconTile, Panel } from "@/components/paper";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import type { TenderOverview } from "@/lib/dashboard-api";
import { fill, formatDay, formatLakh } from "@/lib/format";

const parts = [
  { key: "qualified", label: "qualified", count: "nQualified", colour: "#1e7b45" },
  { key: "to_check", label: "check", count: "nCheck", colour: "#c98a12" },
  { key: "not_met", label: "notMet", count: "nNotMet", colour: "#b3261e" },
  { key: "unchecked", label: "unchecked", count: "nUnchecked", colour: "#bdbab3" },
] as const;

/** What the answers say so far; the final result is the officer's. */
export function UnderEvaluation({ tenders, now, dict, locale }: { tenders: TenderOverview[]; now: number; dict: Dictionary; locale: Locale }) {
  const e = dict.officer.evaluation;
  const base = `/${locale}/officer/tenders`;
  return (
    <Panel
      id="under-evaluation"
      title={e.title}
      icon={<IconTile icon="spark" colour="violet" />}
      end={
        <Link href={base} className="text-[0.8125rem] font-semibold text-primary underline hover:text-accent-foreground">
          {e.all} <span aria-hidden>›</span>
        </Link>
      }
    >
      {tenders.length === 0 && <p className="oh-empty">{e.none}</p>}
      {tenders.map((t) => {
        const end = t.bid_submission_end;
        const facts = [
          formatLakh(Number(t.estimated_cost), locale),
          end && fill(Date.parse(end) <= now ? e.closed : e.closes, { date: formatDay(end) }),
        ];
        const shown = parts.filter(({ key }) => t.so_far[key] > 0);
        return (
          <Link key={t.id} href={`${base}/${t.id}`} className="oh-result">
            <div className="min-w-0">
              <IdTag>{t.reference_no}</IdTag>
              <div className="mt-1.5 line-clamp-2 text-sm font-bold">{t.title}</div>
              <div className="mt-0.5 text-xs text-muted-foreground">{facts.filter(Boolean).join(" · ")}</div>
            </div>
            <div>
              <div className="oh-bar" aria-hidden>
                {shown.map(({ key, colour }) => (
                  <span key={key} style={{ width: `${(t.so_far[key] / t.bids.total) * 100}%`, background: colour }} />
                ))}
              </div>
              <div className="mt-1.5 text-[0.71875rem] text-muted-foreground">
                {shown.map(({ key, count }) => fill(e[count], { n: t.so_far[key] })).join(" · ")}
              </div>
            </div>
            <b className="figures text-right text-lg">
              {t.bids.total} <span className="text-[0.6875rem] font-semibold text-muted-foreground">{t.bids.total === 1 ? e.bid : e.bids}</span>
            </b>
          </Link>
        );
      })}
      {tenders.length > 0 && (
        <div className="oh-key" aria-hidden>
          {parts.map(({ key, label, colour }) => (
            <span key={key}>
              <i style={{ background: colour }} />
              {e[label]}
            </span>
          ))}
        </div>
      )}
    </Panel>
  );
}
