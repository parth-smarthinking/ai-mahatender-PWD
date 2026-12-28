import Link from "next/link";

import { RecentActivity } from "@/components/officer-home/activity";
import { AllDates, DatesStrip } from "@/components/officer-home/dates";
import { daysSince, Decisions } from "@/components/officer-home/decisions";
import { withDemoDates } from "@/components/officer-home/demo-dates";
import { Pipeline } from "@/components/officer-home/pipeline";
import { UnderEvaluation } from "@/components/officer-home/under-evaluation";
import { IconTile, LineIcon, Panel } from "@/components/paper";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getActivity, getAttention, getDates, getPipeline, getSummary, getUnderEvaluation, type Summary } from "@/lib/dashboard-api";
import { fill, formatLongDay } from "@/lib/format";

import "@/components/officer-home/officer-home.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).nav.home };
}

/** Everything here is live: six small requests to the backend, whatever the number of tenders. */
export default async function OfficerHome() {
  const [dict, locale, user, summary, attention, dates, stages, tenders, activity] = await Promise.all([
    getDictionary(),
    getLocale(),
    getCurrentUser(),
    getSummary(),
    getAttention(),
    getDates(),
    getPipeline(),
    getUnderEvaluation(),
    getActivity(),
  ]);
  const o = dict.officer;
  const now = new Date();
  const base = `/${locale}/officer`;
  const mayAdd = user?.role !== "evaluator"; // evaluators are read-only

  const stats = [
    { label: o.stats.activeTenders, value: summary.active_tenders, colour: "#1f3a5f" },
    { label: o.stats.bidsReceived, value: summary.bids.total, colour: "#4a4844" },
    { label: o.stats.needAttention, value: summary.attention, colour: "#9a1f18" },
    { label: o.stats.qualified, value: summary.bids.qualified, colour: "#155c33" },
  ];

  return (
    <div className="flex flex-col gap-5">
      <section className="oh-welcome">
        <div>
          <span className="pk-eyebrow">
            <LineIcon name="building" className="size-3.5 shrink-0" />
            {user?.office?.[locale] ?? dict.desk.allOffices} · {formatLongDay(now.toISOString(), locale)}
          </span>
          <h1>{fill(o.greeting, { name: user?.fullName ?? "" })}</h1>
          <p>{waiting(summary, now.getTime(), o.waiting)}</p>
        </div>
        <dl className="oh-stats">
          {stats.map(({ label, value, colour }) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd style={{ color: colour }}>{value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <DatesStrip dates={withDemoDates(dates, now)} dict={dict} locale={locale} />
      <Pipeline stages={stages} dict={dict} locale={locale} />

      <div className="oh-columns">
        <div>
          <Decisions items={attention} now={now.getTime()} dict={dict} locale={locale} />
          <UnderEvaluation tenders={tenders} now={now.getTime()} dict={dict} locale={locale} />
        </div>
        <div>
          <Panel id="quick-actions" title={o.quick.title}>
            <div className="oh-quick">
              <Link href={`${base}/drafts`}>
                <IconTile icon="spark" colour="teal" />
                {dict.nav.drafts}
              </Link>
              {mayAdd && (
                <Link href={`${base}/tenders/upload`}>
                  <IconTile icon="upload" colour="navy" />
                  {o.quick.upload}
                </Link>
              )}
              <Link href={`${base}/evaluations`}>
                <IconTile icon="rupee" colour="gold" />
                {dict.nav.evaluations}
              </Link>
              <Link href={`${base}/reports`}>
                <IconTile icon="checklist" colour="green" />
                {dict.nav.reports}
              </Link>
            </div>
          </Panel>
          <RecentActivity items={activity} now={now.getTime()} dict={dict} />
        </div>
      </div>

      <AllDates dates={dates} dict={dict} />
    </div>
  );
}

/** "4 items wait for your decision today. The oldest has waited 2 days." */
function waiting(summary: Summary, now: number, text: Record<"none" | "one" | "many" | "oldestOne" | "oldest", string>): string {
  const n = summary.attention;
  if (n === 0) return text.none;
  const items = n === 1 ? text.one : fill(text.many, { n });
  const days = summary.attention_since ? daysSince(summary.attention_since, now) : 0;
  if (days < 1) return items;
  return `${items} ${days === 1 ? text.oldestOne : fill(text.oldest, { n: days })}`;
}
