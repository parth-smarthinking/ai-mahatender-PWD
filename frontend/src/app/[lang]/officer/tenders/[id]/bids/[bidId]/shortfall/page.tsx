import { notFound } from "next/navigation";

import { RefreshWhile } from "@/components/bid/refresh-while";
import { Crumbs } from "@/components/register";
import { ShortfallForm, type AskRow } from "@/components/shortfall/shortfall-form";
import { ShortfallSent } from "@/components/shortfall/shortfall-sent";
import en from "@/i18n/dictionaries/en.json";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { checkTitle } from "@/lib/check-title";
import { getBidEvaluation } from "@/lib/evaluation-api";
import { fill } from "@/lib/format";
import { getLetterText, getShortfall, getShortfallItems } from "@/lib/shortfall-api";
import { getTenderById, listDocuments } from "@/lib/tenders-api";

import "@/components/bid/bid.css";

type Props = PageProps<"/[lang]/officer/tenders/[id]/bids/[bidId]/shortfall">;

const CAN_RAISE = ["submitted", "under_evaluation", "clarification_requested"];

export async function generateMetadata({ params }: Props) {
  const [{ id, bidId }, dict] = await Promise.all([params, getDictionary()]);
  return { title: fill(dict.bidPage.shortfall.title, { firm: (await getBidEvaluation(id, bidId))?.company ?? "" }) };
}

/** Documents that are missing or unclear, asked for by email or by a letter; then what came back. */
export default async function ShortfallPage({ params }: Props) {
  const { id, bidId } = await params;
  const [dict, locale, user, tender, bid] = await Promise.all([
    getDictionary(), getLocale(), getCurrentUser(), getTenderById(id), getBidEvaluation(id, bidId),
  ]);
  if (!tender || !bid) notFound();
  const shortfall = await getShortfall(id, bidId);
  const t = dict.bidPage.shortfall;
  const s = dict.shortfall;
  const base = `/${locale}/officer/tenders/${id}`;
  const results = `${base}/bids/${bidId}`;
  const fields = { locale, tender_id: id, bid_id: bidId };
  const isOfficer = user?.role === "admin" || user?.role === "tender_officer";
  const canEdit = isOfficer && bid.bid_status !== "withdrawn" && !["cancelled", "awarded"].includes(tender.status);
  const canRaise = canEdit && bid.results.length > 0 && CAN_RAISE.includes(bid.bid_status);

  // The letter keeps the English names; the officer reads them in their own language
  const resultOf = (criterionId: string | null) => bid.results.find((r) => r.criterion_id === criterionId);
  const titleOf = (criterionId: string | null, name: string) => {
    const result = resultOf(criterionId);
    return result ? checkTitle(result, dict.flow.checkNames, locale) : name;
  };
  const fromOf = (criterionId: string | null) => {
    const result = resultOf(criterionId);
    return result ? fill(t.fromResult, { code: result.code }) : "";
  };

  async function toAsk(): Promise<AskRow[]> {
    const [items, documents] = await Promise.all([getShortfallItems(id, bidId), listDocuments(id, bidId)]);
    const locked = documents.filter((d) => d.quality.problem === "password_protected");
    const type = (names: Record<string, string>, d: (typeof locked)[number]) => (d.doc_type && names[d.doc_type]) || d.original_filename;
    return [
      ...items.map((i) => ({
        id: i.criterion_id,
        criterion_id: i.criterion_id,
        name: i.name,
        title: titleOf(i.criterion_id, i.name),
        reason: i.reason,
        from: [fromOf(i.criterion_id), i.status === "Not verified" ? s.notVerified : s.notMet].filter(Boolean).join(" · "),
        ticked: i.ticked,
      })),
      ...locked.map((d) => ({
        id: d.id,
        criterion_id: null,
        name: type(en.docTypes, d),
        title: type(dict.docTypes, d),
        reason: en.bidPage.shortfall.unlocked,
        from: t.locked,
        ticked: false,
      })),
    ];
  }

  return (
    <div className="bd bd-ask-page">
      <Crumbs
        label={dict.bidPage.header.where}
        back={{ href: results, label: dict.common.back }}
        items={[{ label: tender.reference, href: base }, { label: bid.company, href: results }, { label: s.panelTitle }]}
      />
      <div className="bd-pageTitle">
        <h1>{fill(t.title, { firm: bid.company })}</h1>
        <p>{t.intro}</p>
      </div>
      {!shortfall && !canRaise && isOfficer && <p role="status" className="bd-warn">{t.notNow}</p>}
      <RefreshWhile running={shortfall?.email_status === "queued"} everyMs={4000} />
      {shortfall ? (
        <ShortfallSent key={`${shortfall.email_status} ${shortfall.resolved_at}`} fields={fields} shortfall={shortfall} canEdit={canEdit}
          titles={shortfall.missing.map((m) => titleOf(m.criterion_id, m.name))} from={shortfall.missing.map((m) => fromOf(m.criterion_id))}
          letter={await getLetterText(id, bidId)} texts={t} words={s} upload={dict.upload}
          remove={{ label: dict.flow.deleteFile, confirm: dict.flow.deleteConfirm }} errors={dict.actionErrors} />
      ) : (
        <ShortfallForm fields={fields} rows={await toAsk()} canEdit={canRaise} texts={t} words={s} errors={dict.actionErrors} />
      )}
    </div>
  );
}
