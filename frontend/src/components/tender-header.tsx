import Link from "next/link";

import { Crumbs } from "@/components/register";
import { StateTag } from "@/components/tenders/state-tag";
import { RegionPicker } from "@/components/region-picker";
import { ReportButton } from "@/features/reports/components/generate-report-dialog";
import type { Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getTenderOverview } from "@/lib/dashboard-api";
import { fill, formatDay, formatINR } from "@/lib/format";
import type { TenderView } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

export type TenderTab = "overview" | "criteria" | "evaluation" | "bidders" | "documents";

/** "₹45,00,000" -> "₹ 45,00,000", as in the drawing. */
const rupees = (amount: number) => formatINR(amount).replace("₹", "₹ ");

/**
 * The top of every page of a tender, over the whole width: where we are, what the tender is, its
 * main facts, the two reports, and its sections. Each section is a page of its own.
 */
export async function TenderHeader({ tender, locale, active }: { tender: TenderView; locale: Locale; active: TenderTab }) {
  const [dict, user, overview] = await Promise.all([getDictionary(), getCurrentUser(), getTenderOverview(tender.id)]);
  const h = dict.tenderHead;
  const base = `/${locale}/officer`;
  const here = `${base}/tenders/${tender.id}`;
  const canEdit = user?.role === "admin" || user?.role === "tender_officer";
  const end = overview.bid_submission_end;
  const origin = tender.draft ? fill(tender.draft.approved ? h.madeWith : h.madeWithPreview, { n: tender.draft.version ?? 1 }) : h.uploaded;

  const facts = [
    { label: h.cost, value: rupees(tender.estimatedCost) },
    { label: h.emd, value: tender.emd !== null ? rupees(tender.emd) : h.notSet },
    {
      label: end && Date.parse(end) <= new Date().getTime() ? h.ended : h.ends,
      value: end && tender.bidEndInput ? `${formatDay(end)}, ${tender.bidEndInput.slice(11)}` : h.notSet,
    },
    { label: h.completion, value: tender.completionMonths ? fill(h.months, { n: tender.completionMonths }) : h.notSet },
  ];
  const tabs: { id: TenderTab; href: string; label: string }[] = [
    { id: "overview", href: here, label: h.tabs.overview },
    { id: "criteria", href: `${here}/criteria`, label: h.tabs.criteria },
    { id: "evaluation", href: `${here}/evaluation`, label: h.tabs.evaluation },
    { id: "bidders", href: `${here}?view=bidders`, label: fill(h.tabs.bidders, { n: overview.bids.total }) },
    { id: "documents", href: `${here}?view=documents`, label: h.tabs.documents },
  ];

  return (
    <header className="rg-wide flex flex-col gap-3 border-b bg-card px-4 pt-4 sm:px-6 lg:px-7">
      <Crumbs
        label={dict.crumbs.label}
        items={[{ label: dict.crumbs.home, href: base }, { label: dict.tenders.title, href: `${base}/tenders` }, { label: tender.reference }]}
      />
      <div className="flex flex-wrap items-start gap-4">
        <div className="flex min-w-0 flex-1 basis-80 flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="rounded-[3px] border border-[#c9c6bf] bg-[#f0efeb] px-2 py-0.5 font-mono text-[0.8125rem] font-medium [overflow-wrap:anywhere]">{tender.reference}</span>
            <StateTag state={overview.state} dict={dict} className="px-2 py-[0.1875rem] text-[0.75rem]" />
            <span className="text-[0.75rem] text-muted-foreground">
              {tender.draft ? <Link href={`${base}/drafts/${tender.draft.id}`}>{origin}</Link> : origin}
            </span>
          </div>
          <h1 className="text-[1.75rem] font-bold max-sm:text-[1.375rem]">{tender.title}</h1>
          <dl className="flex flex-wrap self-start rounded-[0.25rem] border border-[#e4e2dd] text-[0.75rem] text-muted-foreground">
            {facts.map(({ label, value }) => (
              <div key={label} className="flex gap-1 border-r border-[#e4e2dd] px-3 py-1.5">
                <dt>{label}</dt>
                <dd className="font-bold text-foreground">{value}</dd>
              </div>
            ))}
            <div className="flex gap-1 px-3 py-1.5">
              <dt>{h.region}</dt>
              <dd className="font-bold text-foreground">
                <RegionPicker tenderId={tender.id} region={tender.region} canEdit={canEdit} locale={locale}
                  labels={{ region: dict.tenders.region, notSet: h.notSet, failed: dict.tenders.regionFailed, names: dict.regions }} />
              </dd>
            </div>
          </dl>
        </div>
        <div className="flex gap-2">
          {/* The officer makes the report here; without a bidder, or for an evaluator, there is only the overview */}
          {canEdit && user && overview.bids.total > 0 ? (
            <ReportButton
              tenderId={tender.id}
              preparedBy={user.fullName}
              draft={overview.state !== "evaluated"}
              office={user.office?.[locale]}
              labels={dict.evalReport}
              className="rg-btn2 bg-transparent"
            >
              {h.report}
            </ReportButton>
          ) : (
            <Link href={`${base}/reports`} className="rg-btn2 bg-transparent">
              {h.report}
            </Link>
          )}
        </div>
      </div>
      <nav aria-label={h.sections} className="flex gap-0.5 overflow-x-auto">
        {tabs.map(({ id, href, label }) => (
          <Link
            key={id}
            href={href}
            aria-current={active === id ? "page" : undefined}
            className={cn(
              "border-b-[3px] px-4 py-2.5 text-[0.8125rem] whitespace-nowrap",
              active === id ? "border-foreground font-bold" : "border-transparent font-medium text-[#4a4844] hover:text-foreground",
            )}
          >
            {label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
