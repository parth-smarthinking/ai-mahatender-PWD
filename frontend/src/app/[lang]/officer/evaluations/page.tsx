import Form from "next/form";
import Link from "next/link";

import { Crumbs, RegisterTitle, Tag, type TagColour } from "@/components/register";
import { CreatedFilter } from "@/components/tenders/created-filter";
import { Icon } from "@/features/pricing/components/icon";
import { getPriceTenders, type PriceStage, type PriceTender } from "@/features/pricing/server/queries";
import { getDictionary, getLocale, type Dictionary } from "@/i18n/dictionaries";
import { fill, formatAmount } from "@/lib/format";
import { REGIONS } from "@/lib/regions";
import { indiaDate } from "@/lib/tenders-api";

import "@/features/pricing/components/pricing.css";

const PER_PAGE = 10;
const STAGES = ["technical", "prices", "awarded"] as const satisfies readonly PriceStage[];
const colours: Record<PriceStage, TagColour | "navy"> = { technical: "amber", prices: "navy", awarded: "green" };
const DAY = /^\d{4}-\d{2}-\d{2}$/;

export async function generateMetadata() {
  return { title: (await getDictionary()).results.title };
}

/** The days a choice under "Date" stands for, in India. */
function period(created: string, from: string, to: string): { created_from?: string; created_to?: string } {
  if (created === "30d") return { created_from: indiaDate(new Date(Date.now() - 30 * 86_400_000).toISOString()) };
  if (created === "fy") {
    const [year, month] = indiaDate(new Date().toISOString()).split("-").map(Number);
    return { created_from: `${month >= 4 ? year : year - 1}-04-01` };
  }
  if (created === "custom") return { created_from: DAY.test(from) ? from : undefined, created_to: DAY.test(to) ? to : undefined };
  return {};
}

/** Price Evaluation: every tender whose bids are compared, how far it is, and L1 once it is ranked. */
export default async function PriceEvaluationPage({ searchParams }: PageProps<"/[lang]/officer/evaluations">) {
  const [dict, locale, query] = await Promise.all([getDictionary(), getLocale(), searchParams]);
  const r = dict.results;
  const reg = dict.register;
  const base = `/${locale}/officer`;
  const one = (name: string) => (typeof query[name] === "string" ? query[name].trim() : "");
  const filters = { q: one("q"), stage: one("stage"), region: one("region"), created: one("created"), from: one("from"), to: one("to") };
  const page = Math.max(1, Number.parseInt(one("page"), 10) || 1);
  const { items, total } = await getPriceTenders(
    {
      search: filters.q,
      stage: STAGES.find((s) => s === filters.stage),
      region: filters.region === "none" ? "none" : REGIONS.find((name) => name === filters.region),
      ...period(filters.created, filters.from, filters.to),
    },
    PER_PAGE,
    (page - 1) * PER_PAGE,
  );
  const pages = Math.max(1, Math.ceil(total / PER_PAGE));
  const first = (page - 1) * PER_PAGE + 1;
  const toPage = (n: number) => {
    const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
    if (n > 1) params.set("page", String(n));
    return `${base}/evaluations${params.size ? `?${params}` : ""}`;
  };
  // The first and last page, and those beside this one
  const numbers = Array.from({ length: pages }, (_, i) => i + 1).filter((n) => n === 1 || n === pages || Math.abs(n - page) <= 1);
  // Always the price page: while the technical result is open, it says what comes first
  const hrefOf = (t: PriceTender) => `${base}/evaluations/${t.id}`;

  return (
    <div className="flex flex-col gap-4">
      <Crumbs label={dict.crumbs.label} back={{ href: base, label: dict.crumbs.back }} items={[{ label: dict.crumbs.home, href: base }, { label: r.title }]} />
      <RegisterTitle title={r.title} text={r.subtitle} />

      <Form action={`${base}/evaluations`} role="search" key={toPage(1)} className="flex flex-wrap items-end gap-3 rounded-[0.375rem] border bg-card px-4 py-3.5">
        <label className="rg-field flex-[2_1_16.25rem]">
          {reg.search}
          <input suppressHydrationWarning name="q" defaultValue={filters.q} maxLength={200} placeholder={r.searchHint} className="rg-input h-[2.375rem] bg-card" />
        </label>
        <label className="rg-field flex-[1_1_9.375rem]">
          {r.stageLabel}
          <select suppressHydrationWarning name="stage" defaultValue={filters.stage} className="rg-input bg-card px-2">
            <option value="">{reg.all}</option>
            {STAGES.map((stage) => (
              <option key={stage} value={stage}>
                {r.stage[stage]}
              </option>
            ))}
          </select>
        </label>
        <label className="rg-field flex-[1_1_9.375rem]">
          {reg.region}
          <select suppressHydrationWarning name="region" defaultValue={filters.region} className="rg-input bg-card px-2">
            <option value="">{reg.all}</option>
            {REGIONS.map((region) => (
              <option key={region} value={region}>
                {dict.regions[region]}
              </option>
            ))}
            <option value="none">{dict.tenderFilters.notSet}</option>
          </select>
        </label>
        <CreatedFilter value={filters.created} from={filters.from} to={filters.to} labels={{ ...reg, created: r.date }} />
        <button suppressHydrationWarning type="submit" className="rg-btn h-9 border-0">
          {reg.apply}
        </button>
        <Link href={`${base}/evaluations`} className="rg-link inline-flex h-9 items-center px-2.5 text-[0.8125rem] font-semibold">
          {reg.clear}
        </Link>
      </Form>

      <section className="rg-section">
        <div className="flex flex-wrap justify-between gap-x-4 border-b px-3.5 py-2.5 text-[0.75rem] text-muted-foreground">
          <span>{items.length ? fill(reg.showing, { from: first, to: first + items.length - 1, total }) : reg.showingNone}</span>
          <span>{r.sorted}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="rg-table pr-striped min-w-[62.5rem]">
            <thead>
              <tr>
                <th scope="col" className="w-[4%]">{reg.columns.no}</th>
                <th scope="col" className="w-[13%]">{reg.columns.id}</th>
                <th scope="col" className="w-[25%]">{reg.columns.work}</th>
                <th scope="col" className="w-[11%]">{reg.columns.cost}</th>
                <th scope="col" className="w-[11%]">{r.qualified}</th>
                <th scope="col" className="w-[12%]">{r.stageLabel}</th>
                <th scope="col" className="w-[24%]">{r.lowest}</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 && (
                <tr>
                  <td colSpan={7}>{Object.values(filters).some(Boolean) ? r.noMatch : r.empty}</td>
                </tr>
              )}
              {items.map((t, i) => (
                <tr key={t.id}>
                  <td>{first + i}</td>
                  <td className="font-mono [overflow-wrap:anywhere]">
                    <Link href={hrefOf(t)} className="rg-link">
                      {t.reference_no}
                    </Link>
                  </td>
                  <td>
                    <Link href={hrefOf(t)} className="line-clamp-2 font-semibold underline">
                      {t.title}
                    </Link>
                  </td>
                  <td className="font-mono">{formatAmount(Number(t.estimated_cost))}</td>
                  <td>{fill(r.of, { n: t.qualified, total: t.bidders })}</td>
                  <td>
                    <Stage stage={t.stage} text={r.stage[t.stage]} />
                  </td>
                  <td>
                    <Lowest tender={t} dict={dict} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <nav aria-label={reg.pages} className="flex justify-end gap-1.5 border-t px-3.5 py-2.5">
          {page > 1 ? (
            <Link href={toPage(page - 1)} className="rg-btn2 h-8 px-2.5 text-[0.75rem]">‹ {reg.previous}</Link>
          ) : (
            <span className="rg-btn2 h-8 px-2.5 text-[0.75rem] opacity-60">‹ {reg.previous}</span>
          )}
          {numbers.map((n, i) => (
            <span key={n} className="flex items-center gap-1.5">
              {i > 0 && numbers[i - 1] < n - 1 && <span aria-hidden>…</span>}
              <Link href={toPage(n)} aria-current={n === page ? "page" : undefined}
                className={n === page ? "rg-btn h-8 min-w-8 border-0 px-2.5 text-[0.75rem] font-bold" : "rg-btn2 h-8 min-w-8 px-2.5 text-[0.75rem]"}>
                {n}
              </Link>
            </span>
          ))}
          {page < pages ? (
            <Link href={toPage(page + 1)} className="rg-btn2 h-8 px-2.5 text-[0.75rem]">{reg.next} ›</Link>
          ) : (
            <span className="rg-btn2 h-8 px-2.5 text-[0.75rem] opacity-60">{reg.next} ›</span>
          )}
        </nav>
      </section>
      <p className="text-[0.75rem] text-muted-foreground">{r.footnote}</p>
    </div>
  );
}

function Stage({ stage, text }: { stage: PriceStage; text: string }) {
  const colour = colours[stage];
  return colour === "navy" ? <span className="rg-tag pr-navy">{text}</span> : <Tag colour={colour}>{text}</Tag>;
}

/** L1 with its price; before that, what is still missing. */
function Lowest({ tender: t, dict }: { tender: PriceTender; dict: Dictionary }) {
  const r = dict.results;
  const l1 = t.lowest[0];
  if (!l1) {
    if (t.undecided > 0 || t.bidders === 0) {
      return (
        <span className="inline-flex items-center gap-[0.3125rem] text-muted-foreground">
          <Icon name="lock" size={0.8125} /> {r.sealed}
        </span>
      );
    }
    return <span className="text-muted-foreground">{t.qualified === 0 ? r.noneQualified : fill(r.boqsMissing, { n: t.boqs, total: t.qualified })}</span>;
  }
  const percent = Number(l1.percent ?? 0);
  const words = percent <= 0 ? dict.common.below : dict.common.above;
  return (
    <>
      {t.lowest.map((firm) => firm.company).join(", ")} · <span className="font-mono">{formatAmount(Number(l1.total))}</span>{" "}
      <span className={l1.unusually_low || t.stale ? "text-[0.75rem] text-warning" : "text-[0.75rem] text-muted-foreground"}>
        ({t.stale ? r.rankAgain : fill(words, { pct: Math.abs(percent).toFixed(1) })})
      </span>
    </>
  );
}
