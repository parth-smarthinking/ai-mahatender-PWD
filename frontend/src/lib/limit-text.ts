import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

import type { Criterion } from "./evaluation-api";
import { fill, formatDay, formatINR, formatLakh } from "./format";

/** The limit of one requirement for this tender in a few words: "≥ ₹ 13,50,000 (30%)". */
export function limitText(criterion: Criterion, l: Dictionary["checklist"]["limits"], locale: Locale): string {
  const limits: Record<string, unknown> = { ...criterion.params, ...criterion.thresholds };
  const number = (name: string) => (limits[name] === null || limits[name] === undefined || limits[name] === "" ? null : Number(limits[name]));
  const text = (name: string) => (typeof limits[name] === "string" && limits[name] ? String(limits[name]) : null);
  const rupees = (amount: number) => formatINR(amount).replace("₹", "₹ ");
  const lakh = (amount: number) => formatLakh(amount, locale).replace("₹", "");
  const parts: (string | null)[] = [];

  const wanted = text("required_class");
  if (wanted) parts.push(fill(l.class, { value: wanted }));
  const turnover = number("min_average_turnover_inr") ?? Object.entries(limits).find(([name, value]) => /^min_.*turnover_inr$/.test(name) && value !== null)?.[1];
  if (turnover !== undefined && turnover !== null) {
    const percent = number("percent_of_estimated_cost");
    parts.push(fill(percent ? l.turnoverPercent : l.turnover, { amount: rupees(Number(turnover)), n: percent ?? 0 }));
  }
  const works = [
    [l.one, number("one_work_min_inr")],
    [l.two, number("two_works_each_min_inr")],
    [l.three, number("three_works_each_min_inr")],
  ] as const;
  for (const [words, amount] of works) if (amount) parts.push(fill(words, { amount: lakh(amount) }));
  if (number("M")) parts.push(fill(l.mn, { m: number("M") ?? "–", n: number("N_years") ?? number("N") ?? "–" }));
  if (number("required_amount")) parts.push(rupees(number("required_amount") ?? 0));
  const since = text("completed_on_or_after");
  if (since) parts.push(fill(l.since, { date: formatDay(since) }));
  const valid = text("valid_on_or_after");
  if (valid) parts.push(fill(l.validOn, { date: formatDay(valid) }));
  return parts.filter(Boolean).join(" · ") || (criterion.check ? l.none : "–");
}
