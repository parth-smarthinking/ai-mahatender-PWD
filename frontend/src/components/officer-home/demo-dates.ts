import type { ImportantDate } from "@/lib/dashboard-api";

/*
  DEMO ONLY: made-up dates, to see the moving strip on the officer's home page. They are not in
  the database, and only that strip shows them.
  To remove them: delete this file, and in app/[lang]/officer/page.tsx its import and
  `withDemoDates(...)` around the dates of <DatesStrip>.
*/
const DEMO: [days: number, kind: ImportantDate["kind"], time: string | null, about: string][] = [
  [1, "prebid", null, "Street lighting at Pune bypass"],
  [2, "bid_end", null, "Solar panels for Nashik rest house"],
  [4, "technical_opening", "11:00", ""],
  [6, "shortfall_reply", null, "Demo Electricals"],
  [9, "price_opening", "15:30", ""],
  [12, "bid_end", null, "Lift repair at Nagpur court building"],
  [15, "opening", "12:00", ""],
  [19, "prebid", null, "Fire alarm system for Thane hospital"],
];

export function withDemoDates(dates: ImportantDate[], now: Date): ImportantDate[] {
  const demo = DEMO.map(([days, kind, time, about], i): ImportantDate => {
    // Counted from today, so that they never run out. en-CA writes YYYY-MM-DD.
    const on = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(now.getTime() + days * 86_400_000));
    return {
      kind, on, at: time && `${on}T${time}:00+05:30`, days_left: days, is_new: i === 0,
      tender_id: "", reference_no: `DEMO-0${i + 1}`, title: about, bid_id: null, company: about,
    };
  });
  return [...dates, ...demo].sort((a, b) => a.days_left - b.days_left);
}
