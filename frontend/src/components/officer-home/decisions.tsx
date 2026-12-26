import Link from "next/link";

import { IdTag } from "@/components/page-header";
import { Chip, IconTile, Panel, type ChipColour } from "@/components/paper";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import type { AttentionItem } from "@/lib/dashboard-api";
import { fill } from "@/lib/format";

const level = {
  high: { chip: "red", bar: "#b3261e" },
  review: { chip: "amber", bar: "#c98a12" },
  todo: { chip: "navy", bar: "#36557f" },
} satisfies Record<string, { chip: ChipColour; bar: string }>;

/** What a row says, how pressing it is, and where its button leads. */
function row(item: AttentionItem, dict: Dictionary, base: string) {
  const d = dict.officer.decisions;
  const bid = `${base}/tenders/${item.tender_id}/bids/${item.bid_id}`;
  const prices = `${base}/evaluations/${item.tender_id}`;
  const name = item.company;
  switch (item.kind) {
    case "decide": {
      const n = item.undecided ?? 0;
      return { level: "high", text: fill(n === 1 ? d.decideOne : d.decide, { name, n }), note: item.names.join(", "), action: d.openResults, href: `${bid}?step=results` } as const;
    }
    case "verify_again":
      return { level: "high", text: fill(d.verifyAgain, { name }), note: d.verifyAgainNote, action: d.openResults, href: `${bid}?step=results` } as const;
    case "low_price":
      return { level: "review", text: fill(d.lowPrice, { name, pct: Math.round(Number(item.percent_below)) }), note: d.lowPriceNote, action: d.reviewPrice, href: prices } as const;
    case "upload_boq": {
      const n = item.missing ?? 0;
      return { level: "todo", text: fill(n === 1 ? d.uploadBoqOne : d.uploadBoq, { n }), note: item.names.join(", "), action: d.uploadBoqAction, href: prices } as const;
    }
    case "letter_failed":
      return { level: "todo", text: fill(d.letterFailed, { name }), note: d.letterFailedNote, action: d.openLetter, href: bid } as const;
  }
}

/** Whole days since then. */
export function daysSince(iso: string, now: number): number {
  return Math.floor((now - Date.parse(iso)) / 86_400_000);
}

export function Decisions({ items, now, dict, locale }: { items: AttentionItem[]; now: number; dict: Dictionary; locale: Locale }) {
  const d = dict.officer.decisions;
  return (
    <Panel
      id="decisions"
      title={d.title}
      icon={<IconTile icon="warning" colour="amber" />}
      end={items.length > 0 && <Chip colour="red">{fill(d.count, { n: items.length })}</Chip>}
    >
      {items.length === 0 ? (
        <p className="oh-empty">{d.none}</p>
      ) : (
        <ul className="xl:max-h-[36rem] xl:overflow-y-auto">
          {items.map((item) => {
            const r = row(item, dict, `/${locale}/officer`);
            const days = item.since ? daysSince(item.since, now) : 0;
            const waiting = days > 0 ? (days === 1 ? d.sinceOne : fill(d.since, { n: days })) : "";
            return (
              <li key={`${item.kind}-${item.bid_id}`} className="oh-todo">
                <i style={{ background: level[r.level].bar }} aria-hidden />
                <div className="min-w-0">
                  <h3>{r.text}</h3>
                  <p className="oh-note">
                    <IdTag>{item.reference_no}</IdTag>
                    <span className="min-w-0">{[r.note, waiting].filter(Boolean).join(" · ")}</span>
                  </p>
                </div>
                <Chip colour={level[r.level].chip} className="justify-self-start">
                  {d[r.level]}
                </Chip>
                <Button asChild variant={r.level === "high" ? "default" : "outline"} className="h-9 px-3">
                  <Link href={r.href}>{r.action}</Link>
                </Button>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}
