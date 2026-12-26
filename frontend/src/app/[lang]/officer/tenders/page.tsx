import Form from "next/form";
import Link from "next/link";

import { Crumbs, RegisterTitle } from "@/components/register";
import { CreatedFilter } from "@/components/tenders/created-filter";
import { StateTag } from "@/components/tenders/state-tag";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { getRegister } from "@/lib/dashboard-api";
import { fill, formatAmount, formatDay } from "@/lib/format";
import { REGIONS } from "@/lib/regions";
import { indiaDate } from "@/lib/tenders-api";

const PER_PAGE = 10;
const STATES = ["draft", "published", "under_evaluation", "evaluated"] as const;
const DAY = /^\d{4}-\d{2}-\d{2}$/;

export async function generateMetadata() {
  return { title: (await getDictionary()).tenders.title };
}

/** The days a choice under "Created" stands for, in India. */
function period(created: string, from: string, to: string): { created_from?: string; created_to?: string } {
  const today = indiaDate(new Date().toISOString());
  if (created === "30d") return { created_from: indiaDate(new Date(Date.now() - 30 * 86_400_000).toISOString()) };
  if (created === "fy") {
    const [year, month] = today.split("-").map(Number);
    return { created_from: `${month >= 4 ? year : year - 1}-04-01` };
  }
  if (created === "custom") return { created_from: DAY.test(from) ? from : undefined, created_to: DAY.test(to) ? to : undefined };
  return {};
}

/** The tender register: every tender of the office, filtered, sorted and cut into pages by the backend. */
export default async function TendersPage({ searchParams }: PageProps<"/[lang]/officer/tenders">) {
  const [dict, locale, user, query] = await Promise.all([getDictionary(), getLocale(), getCurrentUser(), searchParams]);
  const r = dict.register;
  const base = `/${locale}/officer`;
  const one = (name: string) => (typeof query[name] === "string" ? query[name].trim() : "");
  const filters = { q: one("q"), status: one("status"), source: one("source"), region: one("region"), created: one("created"), from: one("from"), to: one("to") };
  const page = Math.max(1, Number.parseInt(one("page"), 10) || 1);
  const { items, total } = await getRegister(
    {
      search: filters.q,
      state: STATES.find((s) => s === filters.status),
      source: ["generated", "uploaded"].find((s) => s === filters.source),
      region: REGIONS.find((name) => name === filters.region),
      ...period(filters.created, filters.from, filters.to),
    },
    PER_PAGE,
    (page - 1) * PER_PAGE,
  );
  const pages = Math.max(1, Math.ceil(total / PER_PAGE));
  const first = (page - 1) * PER_PAGE + 1;
  const filtering = Object.values(filters).some(Boolean);
  const canAdd = user?.role === "admin" || user?.role === "tender_officer";
  const toPage = (n: number) => {
    const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
    if (n > 1) params.set("page", String(n));
    return `${base}/tenders${params.size ? `?${params}` : ""}`;
  };
  // The first and last page, and those beside this one
  const numbers = Array.from({ length: pages }, (_, i) => i + 1).filter((n) => n === 1 || n === pages || Math.abs(n - page) <= 1);

  return (
    <div className="flex flex-col gap-4">
      <Crumbs label={dict.crumbs.label} back={{ href: base, label: dict.crumbs.back }} items={[{ label: dict.crumbs.home, href: base }, { label: dict.tenders.title }]} />
      <RegisterTitle
        title={dict.tenders.title}
        text={user?.office ? fill(r.text, { office: user.office[locale] }) : r.textAll}
        actions={
          canAdd && (
            <>
              <Link href={`${base}/tenders/upload`} className="rg-btn2 bg-transparent">
                {dict.tenders.uploadTender}
              </Link>
              <Link href={`${base}/drafts`} className="rg-btn">
                {dict.nav.drafts}
              </Link>
            </>
          )
        }
      />

      <Form action={`${base}/tenders`} role="search" key={toPage(1)} className="flex flex-wrap items-end gap-3 rounded-[0.375rem] border bg-card px-4 py-3.5">
        <label className="rg-field flex-[2_1_16.25rem]">
          {r.search}
          <input suppressHydrationWarning name="q" defaultValue={filters.q} maxLength={200} placeholder={r.searchHint} className="rg-input h-[2.375rem]" />
        </label>
        <label className="rg-field min-w-auto flex-[1_1_9.375rem]">
          {r.status}
          <select suppressHydrationWarning name="status" defaultValue={filters.status} className="rg-input bg-card px-2">
            <option value="">{r.all}</option>
            {STATES.map((state) => (
              <option key={state} value={state}>
                {r.states[state]}
              </option>
            ))}
          </select>
        </label>
        <label className="rg-field min-w-auto flex-[1_1_9.375rem]">
          {r.source}
          <select suppressHydrationWarning name="source" defaultValue={filters.source} className="rg-input bg-card px-2">
            <option value="">{r.all}</option>
            <option value="generated">{r.made}</option>
            <option value="uploaded">{r.uploaded}</option>
          </select>
        </label>
        <label className="rg-field min-w-auto flex-[1_1_9.375rem]">
          {r.region}
          <select suppressHydrationWarning name="region" defaultValue={filters.region} className="rg-input bg-card px-2">
            <option value="">{r.all}</option>
            {REGIONS.map((region) => (
              <option key={region} value={region}>
                {dict.regions[region]}
              </option>
            ))}
          </select>
        </label>
        <CreatedFilter value={filters.created} from={filters.from} to={filters.to} labels={r} />
        <button suppressHydrationWarning type="submit" className="rg-btn h-9">
          {r.apply}
        </button>
        <Link href={`${base}/tenders`} className="rg-link inline-flex h-9 items-center px-2.5 text-[0.8125rem] font-semibold">
          {r.clear}
        </Link>
      </Form>

      <section className="rg-section">
        <div className="flex flex-wrap justify-between gap-x-4 border-b px-3.5 py-2.5 text-[0.75rem] text-muted-foreground">
          <span>{items.length ? fill(r.showing, { from: first, to: first + items.length - 1, total }) : r.showingNone}</span>
          <span>{r.sorted}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="rg-table min-w-[62.5rem]">
            <thead>
              <tr>
                <th scope="col" className="w-[5%]">{r.columns.no}</th>
                <th scope="col" className="w-[14%]">{r.columns.id}</th>
                <th scope="col" className="w-[31%]">{r.columns.work}</th>
                <th scope="col" className="w-[10%]">{r.columns.source}</th>
                <th scope="col" className="w-[12%]">{r.columns.cost}</th>
                <th scope="col" className="w-[12%]">{r.columns.end}</th>
                <th scope="col" className="w-[6%]">{r.columns.bids}</th>
                <th scope="col" className="w-[10%]">{r.columns.status}</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 && (
                <tr>
                  <td colSpan={8}>{filtering ? r.noMatch : r.empty}</td>
                </tr>
              )}
              {items.map((tender, i) => (
                <tr key={tender.id}>
                  <td>{first + i}</td>
                  <td className="font-mono [overflow-wrap:anywhere]">
                    <Link href={`${base}/tenders/${tender.id}`} className="rg-link">
                      {tender.reference_no}
                    </Link>
                  </td>
                  <td>
                    <Link href={`${base}/tenders/${tender.id}`} className="line-clamp-2 font-semibold underline">
                      {tender.title}
                    </Link>
                  </td>
                  <td>{tender.source === "generated" ? r.made : r.uploaded}</td>
                  <td className="font-mono">{formatAmount(Number(tender.estimated_cost))}</td>
                  <td className={tender.bid_submission_end ? undefined : "text-muted-foreground"}>
                    {tender.bid_submission_end ? formatDay(tender.bid_submission_end) : r.notSet}
                  </td>
                  <td>{tender.bids.total || "—"}</td>
                  <td>
                    <StateTag state={tender.state} dict={dict} short />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <nav aria-label={r.pages} className="flex justify-end gap-1.5 border-t px-3.5 py-2.5">
          {page > 1 ? (
            <Link href={toPage(page - 1)} className="rg-btn2 h-8 px-2.5 text-[0.75rem]">‹ {r.previous}</Link>
          ) : (
            <span className="rg-btn2 h-8 px-2.5 text-[0.75rem] opacity-60">‹ {r.previous}</span>
          )}
          {numbers.map((n, i) => (
            <span key={n} className="flex items-center gap-1.5">
              {i > 0 && numbers[i - 1] < n - 1 && <span aria-hidden>…</span>}
              <Link href={toPage(n)} aria-current={n === page ? "page" : undefined}
                className={n === page ? "rg-btn h-8 min-w-8 border-0 px-2 text-[0.75rem] font-bold" : "rg-btn2 h-8 min-w-8 px-2 text-[0.75rem]"}>
                {n}
              </Link>
            </span>
          ))}
          {page < pages ? (
            <Link href={toPage(page + 1)} className="rg-btn2 h-8 px-2.5 text-[0.75rem]">{r.next} ›</Link>
          ) : (
            <span className="rg-btn2 h-8 px-2.5 text-[0.75rem] opacity-60">{r.next} ›</span>
          )}
        </nav>
      </section>
      <p className="text-[0.75rem] text-muted-foreground">{r.uploadNote}</p>
    </div>
  );
}
