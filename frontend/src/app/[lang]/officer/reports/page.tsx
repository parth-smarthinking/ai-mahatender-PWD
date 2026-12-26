import Link from "next/link";
import type { ReactNode } from "react";

import { IdTag } from "@/components/page-header";
import { Icon, type IconName } from "@/features/pricing/components/icon";
import { ComparativeDialog } from "@/features/pricing/components/price-dialogs";
import { StageChip } from "@/features/pricing/components/price-header";
import { exactINR, versus } from "@/features/pricing/format";
import { ReportButton } from "@/features/reports/components/generate-report-dialog";
import { PriceSpread } from "@/features/reports/components/price-spread";
import { YearSelect } from "@/features/reports/components/year-select";
import { getReportFigures, type ReportFigures, type ReportTender } from "@/features/reports/server/queries";
import type { Locale } from "@/i18n/config";
import { getDictionary, getLocale, type Dictionary } from "@/i18n/dictionaries";
import { getCurrentUser, type SessionUser } from "@/lib/auth";
import { fill, formatLakh } from "@/lib/format";

import "@/features/pricing/components/pricing.css";
import "@/features/reports/components/reports.css";

export async function generateMetadata() {
  return { title: (await getDictionary()).reports.title };
}

const OUTCOMES = [
  { key: "qualified", colour: "#1e7b45" },
  { key: "clarification", colour: "#c98a12" },
  { key: "disqualified", colour: "#b3261e" },
  { key: "pending", colour: "#bdbab3" },
] as const;

/** The division's figures for a financial year, and the papers to sign for each tender. */
export default async function ReportsPage({ searchParams }: PageProps<"/[lang]/officer/reports">) {
  const [dict, locale, user, query] = await Promise.all([getDictionary(), getLocale(), getCurrentUser(), searchParams]);
  const asked = Number(query.year); // anything odd is ignored: the present year
  const f = await getReportFigures(Number.isInteger(asked) && asked >= 2000 && asked <= 2100 ? asked : null);
  const r = dict.reports;
  const years = [...new Set([...f.years, f.year])].sort((a, b) => b - a);
  const yearText = (year: number) => fill(r.year, { years: `${year}-${String((year + 1) % 100).padStart(2, "0")}` });

  return (
    <div className="rp-page">
      <div className="pk-title">
        <div className="min-w-0 flex-[1_1_28.75rem]">
          <span className="pk-eyebrow">
            <Icon name="clipboard" size={0.875} /> {r.eyebrow}
          </span>
          <h1 className="mt-2">{r.title}</h1>
          <p>{r.subtitle}</p>
        </div>
        <YearSelect value={f.year} years={years.map((year) => ({ year, text: yearText(year) }))} label={r.yearLabel} />
      </div>

      <Figures figures={f} locale={locale} dict={dict} />

      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Outcomes items={f.items} total={f.with_results} dict={dict} />
        <Reasons reasons={f.reasons} dict={dict} />
      </div>

      <PriceSpread
        rows={f.items.filter((t) => t.stage !== "technical").map((t) => ({
          reference: t.reference_no,
          low: t.low_percent === null ? null : Number(t.low_percent),
          bidders: t.prices.filter((p) => p.percent !== null).map((p) => ({
            company: p.company,
            label: p.label,
            first: /^L1\b/.test(p.label),
            low: p.unusually_low,
            percent: Number(p.percent),
            amount: exactINR(p.total),
            versus: versus(p.percent, dict),
          })),
        }))}
        labels={{ ...r.prices, empty: r.empty.prices, tender: dict.register.columns.id, bidder: dict.priceEval.panel.bidder, quoted: dict.results.row.quoted, vsEstimate: dict.results.row.vsEstimate }}
      />

      <section aria-labelledby="papers" className="flex flex-col gap-3">
        <div>
          <h2 id="papers" className="text-[1.25rem] font-extrabold">{r.docs.title}</h2>
          <p className="mt-1 text-[0.84375rem] text-muted-foreground">{r.docs.hint}</p>
        </div>
        {f.items.length === 0 ? (
          <p className="text-[0.8125rem] text-muted-foreground">{r.empty.outcomes}</p>
        ) : (
          <div className="grid gap-3.5 md:grid-cols-2 xl:grid-cols-3">
            {f.items.map((tender) => (
              <Papers key={tender.id} tender={tender} base={`/${locale}/officer`} user={user} dict={dict} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function Figures({ figures: f, locale, dict }: { figures: ReportFigures; locale: Locale; dict: Dictionary }) {
  const { kpi } = dict.reports;
  const below = Number(f.below_estimate);
  const figures: { label: string; value: string; text: string; icon: IconName; colours: string }[] = [
    { label: kpi.tenders, value: String(f.with_results), text: fill(f.year === f.years[0] ? kpi.tendersOf : kpi.tendersOfPast, { n: f.tenders }), icon: "papers", colours: "from-[#4a6a96] to-[#1f3a5f]" },
    { label: kpi.bidders, value: String(f.bidders_checked), text: fill(kpi.documents, { n: f.documents_read }), icon: "bidders", colours: "from-[#5e6b7e] to-[#2e3746]" },
    {
      label: kpi.qualified,
      value: f.bidders_checked ? `${Math.round((f.qualified / f.bidders_checked) * 100)}%` : "–",
      text: fill(kpi.qualifiedOf, { q: f.qualified, n: f.bidders_checked }),
      icon: "shield",
      colours: "from-[#3a8a82] to-[#1f4f4b]",
    },
    {
      label: kpi.savings,
      value: f.below_estimate === null ? "–" : `${below < 0 ? "−" : ""}${formatLakh(Math.abs(below), locale)}`,
      text: f.below_estimate === null ? kpi.noPrices : fill(kpi.l1, { pct: versus(f.percent, dict) }),
      icon: "rupee",
      colours: "from-[#c9a04f] to-[#8c6a1f]",
    },
  ];
  return (
    <dl className="grid grid-cols-1 gap-3.5 min-[26rem]:grid-cols-2 xl:grid-cols-4">
      {figures.map((figure) => (
        <div key={figure.label} className={`rp-figure bg-linear-150 ${figure.colours}`}>
          <dt>
            <span><Icon name={figure.icon} /></span>
            {figure.label}
          </dt>
          <dd>
            <b>{figure.value}</b>
            <small>{figure.text}</small>
          </dd>
        </div>
      ))}
    </dl>
  );
}

function Chart({ id, title, hint, children }: { id: string; title: string; hint: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="pk-card rp-chart">
      <div>
        <h2 id={id}>{title}</h2>
        <p>{hint}</p>
      </div>
      {children}
    </section>
  );
}

/** A bar for each tender: how many bidders have which result. */
function Outcomes({ items, total, dict }: { items: ReportTender[]; total: number; dict: Dictionary }) {
  const r = dict.reports;
  const words = dict.results.outcome;
  return (
    <Chart id="outcomes" title={r.outcomes.title} hint={r.outcomes.hint}>
      {items.length === 0 ? (
        <span className="text-[0.8125rem] text-muted-foreground">{r.empty.outcomes}</span>
      ) : (
        <>
          <div className="flex flex-col gap-3">
            {items.map((t) => {
              const parts = OUTCOMES.filter(({ key }) => t.bids[key] > 0);
              return (
                <div key={t.id} className="rp-outcome">
                  <span className="truncate font-mono" title={t.reference_no}>{t.reference_no}</span>
                  <div className="rp-bar" role="img" aria-label={parts.map(({ key }) => `${words[key]}: ${t.bids[key]}`).join(", ")}>
                    {parts.map(({ key, colour }) => (
                      <span key={key} title={`${words[key]}: ${t.bids[key]}`} style={{ width: `${(t.bids[key] / t.bids.total) * 100}%`, background: colour }} />
                    ))}
                  </div>
                  <b className="text-right">{t.bids.total}</b>
                </div>
              );
            })}
          </div>
          <div className="rp-legend">
            {OUTCOMES.map(({ key, colour }) => (
              <span key={key}>
                <i style={{ background: colour }} />
                {words[key]}
              </span>
            ))}
          </div>
          {total > items.length && <span className="text-[0.75rem] text-muted-foreground">{fill(r.outcomes.cut, { n: items.length, total })}</span>}
        </>
      )}
    </Chart>
  );
}

/** The requirements that most bidders miss. */
function Reasons({ reasons, dict }: { reasons: ReportFigures["reasons"]; dict: Dictionary }) {
  const r = dict.reports;
  return (
    <Chart id="reasons" title={r.rejections.title} hint={r.rejections.hint}>
      {reasons.length === 0 ? (
        <span className="text-[0.8125rem] text-muted-foreground">{r.empty.reasons}</span>
      ) : (
        <div className="flex flex-col gap-3">
          {reasons.map((reason) => (
            <div key={reason.title} className="rp-reason">
              <span>{reason.title}</span>
              <span aria-hidden>
                <span style={{ width: `${(reason.bidders / reasons[0].bidders) * 100}%` }} />
              </span>
              <span className="text-right text-muted-foreground">
                {reason.bidders === 1 ? dict.results.bidder : fill(dict.results.bidders, { n: reason.bidders })}
              </span>
            </div>
          ))}
        </div>
      )}
    </Chart>
  );
}

/** One tender: its two papers to sign once prices are opened, before that the way to its page. */
function Papers({ tender: t, base, user, dict }: { tender: ReportTender; base: string; user: SessionUser | null; dict: Dictionary }) {
  const r = dict.reports;
  const a = dict.priceEval.actions;
  const canMake = user?.role === "admin" || user?.role === "tender_officer";
  const office = user?.office?.en ?? "";
  const button = "pk-btn2 h-10";
  return (
    <div className="pk-card rp-report">
      <div className="flex flex-wrap items-center gap-2">
        <IdTag>{t.reference_no}</IdTag>
        <StageChip stage={t.stage} dict={dict} />
      </div>
      <b className="text-[0.90625rem] leading-[1.4]">{t.title}</b>
      {canMake && t.stage !== "technical" ? (
        <ReportButton tenderId={t.id} draft={!t.final} preparedBy={user.fullName} office={office} labels={dict.evalReport} className={button}>
          <Icon name="clipboard" size={0.9375} /> {r.technical.title}
        </ReportButton>
      ) : (
        <Link href={`${base}/tenders/${t.id}`} className={button}>
          <Icon name="paper" size={0.9375} /> {r.docs.openTender}
        </Link>
      )}
      {t.prices.length === 0 ? (
        <span className="text-[0.78125rem] leading-[1.5] text-muted-foreground">{r.docs.notRanked}</span>
      ) : (
        canMake && (
          <ComparativeDialog tenderId={t.id} office={office} labels={a} trigger={{ text: r.comparative.title, icon: "rank", size: 0.9375, className: button }}
            fileLine={fill(a.fileLine, { file: `Comparative-Statement-${t.reference_no.replaceAll("/", "-")}.xlsx`, items: t.boq_items, bidders: t.prices.length })} />
        )
      )}
      <Link href={`${base}/evaluations/${t.id}`} className="inline-flex items-center gap-1 text-[0.8125rem] font-semibold text-primary underline hover:text-accent-foreground">
        {r.docs.results} <Icon name="go" size={0.875} />
      </Link>
    </div>
  );
}
