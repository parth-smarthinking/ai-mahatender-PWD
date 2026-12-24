import { notFound } from "next/navigation";
import type { ReactNode } from "react";

import { PageHeader } from "@/components/page-header";
import { PrintButton } from "@/components/print-button";
import { workTypeLabels } from "@/dummy-data";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getTenderDetail } from "@/lib/data";
import { fill, formatDate, formatINR, pctVsEstimate, tr } from "@/lib/format";

const TYPES = ["technical", "comparative"] as const;
type ReportType = (typeof TYPES)[number];

export async function generateMetadata({ params }: PageProps<"/[lang]/officer/reports/[id]/[type]">) {
  const { type } = await params;
  const dict = await getDictionary();
  return { title: TYPES.includes(type as ReportType) ? dict.reports[type as ReportType].title : dict.reports.title };
}

export default async function ReportPage({ params }: PageProps<"/[lang]/officer/reports/[id]/[type]">) {
  const { id, type } = await params;
  const [dict, locale, detail] = await Promise.all([getDictionary(), getLocale(), getTenderDetail(id)]);
  if (!detail || !TYPES.includes(type as ReportType)) notFound();
  const r = dict.reports;
  const { tender, criteria, bids } = detail;
  const reportTitle = r[type as ReportType].title;

  const vs = (n: number) => {
    const pct = pctVsEstimate(n, tender.estimatedCost);
    return pct < 0 ? fill(dict.common.below, { pct: Math.abs(pct) }) : fill(dict.common.above, { pct });
  };
  const qualified = bids.filter((b) => b.status === "qualified");
  const pending = bids.filter((b) => b.status === "clarification");
  const financial = bids.filter((b) => b.status !== "disqualified").sort((a, b) => a.quotedTotal - b.quotedTotal);
  // Ranks count only technically qualified bids (pending clarifications get none).
  const ranked = [...qualified].sort((a, b) => a.quotedTotal - b.quotedTotal);
  const rank = new Map(ranked.map((b, i) => [b.code, i + 1]));
  const l1 = ranked[0];

  return (
    <>
      <div className="print:hidden">
        <PageHeader
          back={{ href: `/${locale}/officer/reports`, label: r.title }}
          title={reportTitle}
          description={r.subtitle}
          actions={<PrintButton label={dict.common.print} />}
        />
      </div>

      {/* The report itself: an A4-like sheet that also prints cleanly */}
      <article className="mx-auto max-w-[820px] rounded-lg border bg-white p-8 text-[14px] leading-relaxed text-black shadow-sm sm:p-12 print:max-w-none print:border-0 print:p-0 print:shadow-none">
        <p className="mb-6 rounded border border-dashed border-orange-400 px-3 py-1.5 text-center text-xs font-semibold tracking-wide text-orange-700 uppercase">
          {r.draftWatermark}
        </p>
        <header className="mb-6 text-center">
          <p className="font-semibold">{tender.division}</p>
          <h1 className="mt-2 text-xl font-bold uppercase">{reportTitle}</h1>
        </header>

        <table className="mb-6 w-full border-collapse">
          <tbody>
            <InfoRow label={dict.nit.nameOfWork} value={tender.nameOfWork} />
            <InfoRow label={dict.common.tenderId} value={tender.id} />
            <InfoRow label={dict.common.workType} value={tr(workTypeLabels[tender.workType], locale)} />
            <InfoRow label={dict.common.estimatedCost} value={formatINR(tender.estimatedCost)} />
            <InfoRow label={dict.common.technicalOpening} value={formatDate(tender.technicalOpeningDate, locale)} />
            <InfoRow label={dict.common.bids} value={String(bids.length)} />
          </tbody>
        </table>

        {type === "technical" ? (
          <>
            <H2>{dict.tenderDetail.criteriaTitle}</H2>
            <Table head={["#", dict.common.criteria, ""]}>
              {criteria.map((c) => (
                <tr key={c.code}>
                  <Td>{c.code}</Td>
                  <Td>
                    <b>{tr(c.title, locale)}</b>
                  </Td>
                  <Td>{tr(c.requirement, locale)}</Td>
                </tr>
              ))}
            </Table>

            <H2>{dict.evaluation.result}</H2>
            <Table head={["#", dict.common.bidder, dict.common.status, r.reasons]}>
              {bids.map((b, i) => {
                const problems = b.results.filter((x) => x.status !== "met");
                return (
                  <tr key={b.code}>
                    <Td>{i + 1}</Td>
                    <Td>{b.bidder}</Td>
                    <Td>
                      <b>{dict.status[b.status]}</b>
                    </Td>
                    <Td>
                      {problems.length === 0
                        ? "—"
                        : problems.map((x) => (
                            <span key={x.code} className="block">
                              {x.code}: {tr(x.reason, locale)}
                            </span>
                          ))}
                    </Td>
                  </tr>
                );
              })}
            </Table>

            <H2>{r.recommendation}</H2>
            <p>{fill(r.techRecommendation, { qualified: qualified.length, pending: pending.length })}</p>
          </>
        ) : (
          <>
            <H2>{dict.price.ranking}</H2>
            <Table head={[dict.common.rank, dict.common.bidder, dict.common.quoted, dict.common.vsEstimate]}>
              {financial.map((b) => (
                <tr key={b.code}>
                  <Td>{rank.has(b.code) ? `L${rank.get(b.code)}` : "—"}</Td>
                  <Td>
                    {b.bidder}
                    {b.status === "clarification" && <span className="block text-xs">({dict.price.pending})</span>}
                  </Td>
                  <Td>{formatINR(b.quotedTotal)}</Td>
                  <Td>{vs(b.quotedTotal)}</Td>
                </tr>
              ))}
            </Table>
            {l1 && (
              <>
                <H2>{r.recommendation}</H2>
                <p>
                  {fill(r.compRecommendation, {
                    name: l1.bidder,
                    amount: formatINR(l1.quotedTotal),
                    pct: vs(l1.quotedTotal),
                  })}
                </p>
              </>
            )}
          </>
        )}

        {/* Signature block */}
        <section className="mt-14">
          <p className="mb-10 font-semibold">{r.committee}</p>
          <div className="grid grid-cols-3 gap-6 text-center">
            {[r.member, r.member, r.chairman].map((role, i) => (
              <div key={i}>
                <div className="mb-2 border-b border-black/60 pb-10" />
                {role}
              </div>
            ))}
          </div>
          <p className="mt-8">{r.date}: ____________</p>
        </section>
      </article>
    </>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <tr>
      <th className="w-1/3 border border-black/30 bg-black/[0.03] px-3 py-2 text-left align-top font-semibold">{label}</th>
      <td className="border border-black/30 px-3 py-2">{value}</td>
    </tr>
  );
}

function H2({ children }: { children: ReactNode }) {
  return <h2 className="mt-6 mb-2 text-base font-bold">{children}</h2>;
}

function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <table className="w-full border-collapse">
      <thead>
        <tr>
          {head.map((h, i) => (
            <th key={i} className="border border-black/30 bg-black/[0.05] px-3 py-2 text-left font-semibold">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  );
}

function Td({ children }: { children: ReactNode }) {
  return <td className="border border-black/30 px-3 py-2 align-top">{children}</td>;
}
