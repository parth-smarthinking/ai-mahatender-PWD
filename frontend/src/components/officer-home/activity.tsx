import { Panel, rich } from "@/components/paper";
import type { Dictionary } from "@/i18n/dictionaries";
import type { ActivityItem } from "@/lib/dashboard-api";
import { fill, formatDay, formatTime } from "@/lib/format";

const VIOLET = "#5b4bc4"; // the AI
const GREEN = "#1e7b45"; // the officer settled something
const NAVY = "#36557f"; // prices, letters and reports
const GOLD = "#9a7425"; // drafting

const dots: Record<ActivityItem["kind"], string> = {
  ai_read: VIOLET,
  checklist_confirmed: GREEN,
  finalized: GREEN,
  shortfall_sent: NAVY,
  boq_uploaded: NAVY,
  ranked: NAVY,
  report_made: NAVY,
  tender_added: GOLD,
  draft_saved: GOLD,
  draft_approved: GOLD,
};

function ago(iso: string, now: number, a: Dictionary["officer"]["activity"]): string {
  const minutes = Math.max(0, Math.floor((now - Date.parse(iso)) / 60_000));
  if (minutes < 1) return a.justNow;
  if (minutes < 60) return minutes === 1 ? a.minute : fill(a.minutes, { n: minutes });
  const day = formatDay(iso);
  const hours = Math.floor(minutes / 60);
  if (day === formatDay(new Date(now).toISOString())) return hours === 1 ? a.hour : fill(a.hours, { n: hours });
  if (day === formatDay(new Date(now - 86_400_000).toISOString())) return fill(a.yesterday, { time: formatTime(iso) });
  return `${day}, ${formatTime(iso)}`;
}

function template(item: ActivityItem, a: Dictionary["officer"]["activity"]): string {
  if (item.kind === "ai_read") return item.number ? a.kinds.ai_read : a.kinds.ai_readNoCount;
  if (item.kind !== "finalized") return a.kinds[item.kind];
  if (item.status === "qualified") return a.kinds.finalized_qualified;
  return item.status === "disqualified" ? a.kinds.finalized_disqualified : a.kinds.finalized_other;
}

/** "You finalised Firm A as qualified", with the names in bold. */
export function sentence(item: ActivityItem, dict: Dictionary): React.ReactNode {
  const a = dict.officer.activity;
  return rich(template(item, a), {
    by: item.by_me ? a.you : (item.by ?? a.system),
    tender: <b>{item.reference_no}</b>,
    bidder: <b>{item.company}</b>,
    notice: item.notice_no ? fill(dict.officer.pipeline.notice, { n: item.notice_no }) : a.aDraft,
    n: item.number,
  });
}

export function RecentActivity({ items, now, dict }: { items: ActivityItem[]; now: number; dict: Dictionary }) {
  const a = dict.officer.activity;
  return (
    <Panel id="activity" title={a.title} className="pb-1.5">
      {items.length === 0 && <p className="oh-empty">{a.none}</p>}
      <ul>
        {items.map((item, i) => (
          <li key={i} className="oh-step">
            <i style={{ background: dots[item.kind] }} aria-hidden />
            <span className="min-w-0">
              {sentence(item, dict)}
              <small>{ago(item.at, now, a)}</small>
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
