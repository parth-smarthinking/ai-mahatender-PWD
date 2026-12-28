import Link from "next/link";

import { Chip, chipColour, IconTile, LineIcon, Panel, type ChipColour } from "@/components/paper";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import type { ImportantDate } from "@/lib/dashboard-api";
import { fill, formatDay, formatShortDay, formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";

/** The nearer the day, the warmer the colour. The day itself always stands beside it. */
function colourOf(daysLeft: number): ChipColour {
  if (daysLeft <= 4) return "red";
  if (daysLeft <= 7) return "amber";
  return daysLeft <= 14 ? "navy" : "teal";
}

function eventOf(date: ImportantDate, dict: Dictionary): string {
  const kinds = dict.officer.dates.kinds;
  // A date without a time ("opening, 11:00" needs one) loses the comma too
  const time = date.at ? formatTime(date.at) : "";
  return fill(kinds[date.kind], { title: date.title, company: date.company ?? "", time }).replace(/,\s*$/, "");
}

const hrefOf = (date: ImportantDate, locale: Locale) =>
  date.tender_id ? `/${locale}/officer/tenders/${date.tender_id}${date.bid_id ? `/bids/${date.bid_id}` : ""}` : "#all-dates"; // no tender: a demo date

const MOVES_FROM = 5; // fewer dates fit on the strip, so it stands still
const SECONDS_EACH = 15;

/** The strip under the welcome. It moves only if there is more than fits, and stops under the mouse or the keyboard. */
export function DatesStrip({ dates, dict, locale }: { dates: ImportantDate[]; dict: Dictionary; locale: Locale }) {
  const d = dict.officer.dates;
  const moving = dates.length >= MOVES_FROM;
  const items = (copy: boolean) =>
    dates.map((date, i) => (
      <Link key={`${copy}-${i}`} href={hrefOf(date, locale)} className="oh-stripItem" {...(copy ? { "aria-hidden": true, tabIndex: -1 } : {})}>
        <span className={cn("oh-stripDay", chipColour[colourOf(date.days_left)])}>{formatShortDay(date.on, locale)}</span>
        <span className="oh-stripText">{eventOf(date, dict)}</span>
        <span className="font-mono text-[0.71875rem] font-medium text-muted-foreground">{date.reference_no}</span>
        {date.is_new && <span className="oh-new">{d.new}</span>}
      </Link>
    ));
  return (
    <section className="oh-strip" aria-label={d.title}>
      <div className="oh-stripName">
        <LineIcon name="calendar" className="size-4" />
        {d.title}
      </div>
      <div className="oh-stripView" data-moving={moving} style={{ "--oh-time": `${dates.length * SECONDS_EACH}s` } as React.CSSProperties}>
        <div className="oh-stripTrack">
          {dates.length === 0 && <span className="oh-stripItem border-r-0 text-muted-foreground">{d.none}</span>}
          {items(false)}
          {moving && items(true) /* the same again, so that the end runs into the beginning */}
        </div>
      </div>
      <div className="oh-stripEnd">
        <span className="oh-paused" aria-hidden>
          <i />
          {d.paused}
        </span>
        <a href="#all-dates" className="text-primary underline hover:text-accent-foreground">
          {d.viewAll}
        </a>
      </div>
    </section>
  );
}

export function AllDates({ dates, dict }: { dates: ImportantDate[]; dict: Dictionary }) {
  const d = dict.officer.dates;
  const left = (n: number) => (n === 0 ? d.today : n === 1 ? d.day : fill(d.days, { n }));
  return (
    <Panel id="all-dates" title={d.all} icon={<IconTile icon="calendar" colour="gold" />} end={<span className="pk-hint">{d.hint}</span>} className="scroll-mt-6">
      {dates.length === 0 ? (
        <p className="oh-empty">{d.none}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="pk-table">
            <thead>
              <tr>
                <th className="w-[10.5rem]">{d.date}</th>
                <th>{d.event}</th>
                <th className="w-[11.75rem]">{d.tenderId}</th>
                <th className="w-[9.875rem]">{d.daysLeft}</th>
              </tr>
            </thead>
            <tbody>
              {dates.map((date, i) => (
                <tr key={i}>
                  <td className="font-mono font-bold whitespace-nowrap">{formatDay(date.on)}</td>
                  <td>
                    <span className="line-clamp-2">{eventOf(date, dict)}</span>
                  </td>
                  <td className="font-mono">{date.reference_no}</td>
                  <td>
                    <Chip colour={colourOf(date.days_left)}>{left(date.days_left)}</Chip>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
