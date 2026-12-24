import { AlertTriangle, Info, Trophy } from "lucide-react";
import { redirect } from "next/navigation";

import { IdTag, PageHeader } from "@/components/page-header";
import { Pill, StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { ABNORMALLY_LOW_PCT, getTenderDetail } from "@/lib/data";
import { fill, formatINR, pctVsEstimate } from "@/lib/format";
import { cn } from "@/lib/utils";

export async function generateMetadata() {
  return { title: (await getDictionary()).price.title };
}

export default async function PricePage({ params }: PageProps<"/[lang]/officer/tenders/[id]/price">) {
  const { id } = await params;
  const [dict, locale, detail] = await Promise.all([getDictionary(), getLocale(), getTenderDetail(id)]);
  if (!detail) redirect(`/${locale}/officer/evaluations/${id}`); // a real tender: the live price page
  const { tender, boq } = detail;
  const p = dict.price;

  // Only technically qualified bids are opened; clarification-pending ones shown as a preview.
  const bids = detail.bids
    .filter((b) => b.status !== "disqualified")
    .sort((a, b) => a.quotedTotal - b.quotedTotal);
  const pending = bids.filter((b) => b.status === "clarification");
  const max = Math.max(tender.estimatedCost, ...bids.map((b) => b.quotedTotal));
  // Ranks (L1, L2, ...) count ONLY technically qualified bids. A bid pending
  // clarification gets no rank until the officer accepts its clarification.
  const rank = new Map(bids.filter((b) => b.status === "qualified").map((b, i) => [b.code, i + 1]));

  const vs = (n: number) => {
    const pct = pctVsEstimate(n, tender.estimatedCost);
    return pct < 0 ? fill(dict.common.below, { pct: Math.abs(pct) }) : fill(dict.common.above, { pct });
  };

  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/tenders/${id}`, label: detail.tender.id }}
        eyebrow={<IdTag>{detail.tender.id}</IdTag>}
        title={`${p.title}: ${tender.nameOfWork}`}
        description={p.subtitle}
      />

      {pending.map((b) => (
        <p key={b.code} className="mb-6 flex items-start gap-3 rounded-2xl bg-info-soft p-5 text-[15px] text-info">
          <Info className="mt-0.5 size-5 shrink-0" aria-hidden />
          {fill(p.pendingNote, { name: b.bidder })}
        </p>
      ))}

      <Card className="mb-6">
        <CardHeader>
          <CardTitle>{p.ranking}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          {/* Bars: each quote against the estimate */}
          <div className="space-y-4">
            <Bar label={p.estimateBar} value={formatINR(tender.estimatedCost)} width={(tender.estimatedCost / max) * 100} tone="bg-muted-foreground/40" />
            {bids.map((b) => {
              const below = -pctVsEstimate(b.quotedTotal, tender.estimatedCost);
              const low = below > ABNORMALLY_LOW_PCT;
              const r = rank.get(b.code);
              return (
                <div key={b.code} className="space-y-2">
                  <Bar
                    label={
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs text-muted-foreground">{r ? `L${r}` : "—"}</span>
                        {b.bidder}
                        {r === 1 && <Pill tone="success" Icon={Trophy} label={p.l1} />}
                        {b.status === "clarification" && <StatusBadge status="clarification" label={p.pending} />}
                      </span>
                    }
                    value={`${formatINR(b.quotedTotal)} · ${vs(b.quotedTotal)}`}
                    width={(b.quotedTotal / max) * 100}
                    tone={low ? "bg-warning" : r === 1 ? "bg-success" : "bg-primary"}
                  />
                  {low && (
                    <p className="flex items-start gap-2 text-sm text-warning">
                      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                      {fill(p.lowFlag, { pct: Math.round(below) })}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{p.itemwise}</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 pr-3 font-medium">#</th>
                <th className="py-2 pr-3 font-medium">{dict.common.item}</th>
                <th className="py-2 pr-3 text-right font-medium">{dict.common.quantity}</th>
                <th className="py-2 pr-3 text-right font-medium">{dict.common.estimatedRate}</th>
                {bids.map((b) => (
                  <th key={b.code} className="py-2 pr-3 text-right font-medium">
                    {b.bidder.split(" ").slice(0, 2).join(" ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {boq.map((item, idx) => (
                <tr key={item.no} className="border-b last:border-0">
                  <td className="py-2.5 pr-3 text-muted-foreground">{item.no}</td>
                  <td className="py-2.5 pr-3">
                    {item.description} <span className="text-muted-foreground">({item.unit})</span>
                  </td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{item.quantity}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{formatINR(item.estimatedRate)}</td>
                  {bids.map((b) => {
                    const pct = pctVsEstimate(b.quotedRates[idx], item.estimatedRate);
                    return (
                      <td key={b.code} className="py-2.5 pr-3 text-right tabular-nums">
                        {formatINR(b.quotedRates[idx])}
                        <span className={cn("block text-xs", pct < -ABNORMALLY_LOW_PCT ? "text-warning" : "text-muted-foreground")}>
                          {pct > 0 ? "+" : ""}
                          {pct}%
                        </span>
                      </td>
                    );
                  })}
                </tr>
              ))}
              <tr className="bg-muted/50 font-semibold">
                <td />
                <td className="py-3 pr-3">{dict.common.total}</td>
                <td />
                <td className="py-3 pr-3 text-right tabular-nums">{formatINR(tender.estimatedCost)}</td>
                {bids.map((b) => (
                  <td key={b.code} className="py-3 pr-3 text-right tabular-nums">
                    {formatINR(b.quotedTotal)}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </CardContent>
      </Card>
    </>
  );
}

function Bar({ label, value, width, tone }: { label: React.ReactNode; value: string; width: number; tone: string }) {
  return (
    <div>
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[15px]">
        <span className="font-medium">{label}</span>
        <span className="text-sm text-muted-foreground tabular-nums">{value}</span>
      </div>
      <div className="h-3 overflow-hidden rounded-full bg-muted">
        <div className={cn("h-full rounded-full", tone)} style={{ width: `${width}%` }} />
      </div>
    </div>
  );
}
