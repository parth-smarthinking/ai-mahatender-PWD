import type { Locale } from "@/i18n/config";
import { formatDate, formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";

/*
  Shows the backend's numbers (criterion limits, or the details a rule used) as a readable
  list instead of JSON: "6727250.00" becomes ₹67,27,250 and "2026-12-15" becomes 15 Dec 2026.

  The backend sends money as decimal TEXT (exact paisa, no float rounding). We can't tell
  money from other numbers by the value alone (2.5 is the multiplier M, "2023-24" a year),
  so the key decides: these names are always rupee amounts.
*/
const MONEY_KEYS = new Set([
  "A",
  "B",
  "average",
  "bid_capacity",
  "required_min",
  "value",
  "one_work",
  "two_works_each",
  "three_works_each",
]);
const isMoneyKey = (key: string) => MONEY_KEYS.has(key) || key.endsWith("_inr");
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

const humanize = (key: string) => key.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

function scalar(key: string, value: unknown, locale: Locale, money: boolean): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "✓" : "✗";
  const text = String(value);
  if ((money || isMoneyKey(key)) && /^-?\d+(\.\d+)?$/.test(text)) return formatINR(Number(text));
  if (ISO_DATE.test(text)) return formatDate(text, locale);
  return text;
}

function Value({
  name,
  value,
  locale,
  names,
  money,
}: {
  name: string;
  value: unknown;
  locale: Locale;
  names: Record<string, string>;
  money: boolean;
}) {
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-muted-foreground">—</span>;
    return (
      <ul className="space-y-1.5">
        {value.map((item, i) =>
          item && typeof item === "object" ? (
            <li key={i} className="rounded-lg bg-muted/60 px-3 py-2">
              <ValueList values={item as Record<string, unknown>} locale={locale} names={names} compact />
            </li>
          ) : (
            <li key={i} className="flex gap-2">
              <span aria-hidden>•</span>
              {scalar(name, item, locale, money)}
            </li>
          ),
        )}
      </ul>
    );
  }
  if (value && typeof value === "object") {
    // Turnover by year {"2023-24": "8000000"}: the inner keys are years, the values money
    return (
      <ValueList
        values={value as Record<string, unknown>}
        locale={locale}
        names={names}
        compact
        money={money || name === "turnover" || name === "thresholds"}
      />
    );
  }
  // C4 "route": "one_work" -> "One work"
  if (name === "route" && typeof value === "string") return <>{names[value] ?? humanize(value)}</>;
  return <>{scalar(name, value, locale, money)}</>;
}

export function ValueList({
  values,
  locale,
  names,
  compact = false,
  money = false,
  className,
}: {
  values: Record<string, unknown>;
  locale: Locale;
  names: Record<string, string>; // translated labels for known keys
  compact?: boolean;
  money?: boolean; // every value below is a rupee amount
  className?: string;
}) {
  const entries = Object.entries(values);
  if (entries.length === 0) return null;
  return (
    <dl className={cn(compact ? "space-y-1 text-sm" : "grid gap-x-6 gap-y-3 sm:grid-cols-2", className)}>
      {entries.map(([key, value]) => {
        const nested = typeof value === "object" && value !== null && !(Array.isArray(value) && value.length === 0);
        return (
          <div
            key={key}
            className={cn(compact ? "flex flex-wrap gap-x-2" : "min-w-0", !compact && nested && "sm:col-span-2")}
          >
            <dt className={cn("text-muted-foreground", compact ? "text-sm after:content-[':']" : "text-sm")}>
              {names[key] ?? humanize(key)}
            </dt>
            <dd className={cn("break-words", compact ? "text-sm font-medium" : "mt-0.5 text-[15px] font-semibold")}>
              <Value name={key} value={value} locale={locale} names={names} money={money} />
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
