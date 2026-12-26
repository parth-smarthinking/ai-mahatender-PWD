import { notFound } from "next/navigation";

import { HowItWorks } from "@/features/pricing/components/how-it-works";
import { ItemTable } from "@/features/pricing/components/item-table";
import { NotRanked } from "@/features/pricing/components/not-ranked";
import { ComparativeDialog, ReopenDialog } from "@/features/pricing/components/price-dialogs";
import { PriceHeader, StageChip, Steps, tenderLine } from "@/features/pricing/components/price-header";
import { PricePanel } from "@/features/pricing/components/price-panel";
import { Comparison, RankingList, Tiles } from "@/features/pricing/components/ranking";
import { exactINR } from "@/features/pricing/format";
import { itemRows, itemTotals } from "@/features/pricing/items";
import { getPriceState } from "@/features/pricing/server/queries";
import { getPricedTender, stageOf } from "@/features/pricing/server/tender";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { fill } from "@/lib/format";

import "@/features/pricing/components/pricing.css";

type Props = PageProps<"/[lang]/officer/evaluations/[ref]">;

export async function generateMetadata({ params }: Props) {
  const [data, dict] = await Promise.all([getPricedTender((await params).ref), getDictionary()]);
  return { title: [data?.tender.reference, dict.results.title].filter(Boolean).join(" · ") };
}

/** One tender's prices: the priced BOQs to upload until the bids are ranked, and then the
 *  ranking, the bidders beside each other, and every item's rates. */
export default async function PriceTenderPage({ params }: Props) {
  const { ref } = await params;
  const data = await getPricedTender(ref);
  if (!data) notFound(); // deleted, of another office, or never existed
  const [dict, locale, user, price] = await Promise.all([getDictionary(), getLocale(), getCurrentUser(), getPriceState(ref)]);
  const { tender, bids } = data;
  const { ranking } = price;
  const r = dict.results;
  const p = dict.priceEval;
  const list = `/${locale}/officer/evaluations`;
  const base = `${list}/${tender.id}`;
  const canEdit = user?.role === "admin" || user?.role === "tender_officer";
  const ranked = new Set(ranking?.order.map((row) => row.bid_id));
  const others = bids.filter((bid) => (ranking ? !ranked.has(bid.id) : bid.outcome !== "qualified"));
  const items = price.items.filter((item) => item.qty !== null).length;

  const header = (actions?: React.ReactNode) => (
    <PriceHeader back={{ href: list, label: r.title }} reference={tender.reference} title={tender.title} text={tenderLine(tender, bids.length, dict)}
      chips={<StageChip stage={stageOf(tender, price)} dict={dict} icon />} actions={actions} />
  );

  if (!ranking) {
    const blocker = price.rank_blocker_kind ? p.blocker[price.rank_blocker_kind] : null;
    const now = price.can_rank ? "rank" : price.rank_blocker_kind === "boq_missing" ? "upload" : "technical";
    return (
      <div className="pr-page">
        {header()}
        <Steps now={now} dict={dict} />
        <div className="flex flex-col gap-[1.125rem]">
          <div>
            <h2 className="text-[1.25rem] font-extrabold">{r.ranking}</h2>
            <p className="mt-1 text-[0.84375rem] text-muted-foreground">{r.sealedHint}</p>
          </div>
          <PricePanel
            tenderId={tender.id}
            rows={price.bidders.map((b) => ({
              bidId: b.bid_id,
              company: b.company,
              bidRef: b.official_bid_id,
              total: b.total && exactINR(b.total),
              file: b.file,
            }))}
            items={items ? fill(p.panel.items, { n: items }) : null}
            nobody={now === "technical" && price.rank_blocker_kind !== "none_qualified" ? r.sealed : r.noneQualified}
            blocker={blocker}
            canRank={price.can_rank}
            canEdit={canEdit}
            labels={p.panel}
          />
          <HowItWorks dict={dict} />
          <NotRanked bids={others} base={base} dict={dict} />
        </div>
      </div>
    );
  }

  const ids = ranking.order.map((row) => row.bid_id);
  const rows = itemRows(price, ids);
  const file = `Comparative-Statement-${tender.reference.replaceAll("/", "-")}.xlsx`;
  return (
    <div className="pr-page">
      {header(
        canEdit && (
          <>
            <ReopenDialog tenderId={tender.id} labels={p.actions} />
            <ComparativeDialog tenderId={tender.id} office={user?.office?.en ?? ""} blocked={ranking.stale ? p.stale : null}
              fileLine={fill(p.actions.fileLine, { file, items, bidders: ids.length })} labels={p.actions} />
          </>
        ),
      )}
      <Steps now={ranking.stale ? "rank" : price.comparative_at ? "decision" : "statement"} dict={dict} />
      <Tiles order={ranking.order} others={others} estimate={tender.estimatedCost} dict={dict} />
      <div className="flex flex-col gap-[1.375rem]">
        <RankingList ranking={ranking} estimate={tender.estimatedCost} base={base} dict={dict} />
        <Comparison order={ranking.order} bids={bids} base={base} dict={dict} />
        <ItemTable
          rows={rows}
          bidders={ranking.order.map((row) => row.company)}
          totals={itemTotals(price, ids)}
          counts={{ few: fill(r.items.shown, { n: 5, total: rows.length }), all: fill(r.items.shown, { n: rows.length, total: rows.length }) }}
          labels={r.items}
        />
        <NotRanked bids={others} base={base} dict={dict} />
      </div>
    </div>
  );
}
