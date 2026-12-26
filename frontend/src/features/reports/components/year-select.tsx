"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";

import { Icon } from "@/features/pricing/components/icon";

/** The financial year of the page: the drawn button, with the browser's own list over it. */
export function YearSelect({ value, years, label }: { value: number; years: { year: number; text: string }[]; label: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, start] = useTransition();
  return (
    <span className="pk-btn2 relative h-[2.625rem] focus-within:outline-2 focus-within:outline-offset-2" aria-busy={pending}>
      <Icon name="calendar" /> {years.find((y) => y.year === value)?.text}
      <select suppressHydrationWarning aria-label={label} value={value} onChange={(e) => start(() => router.push(`${pathname}?year=${e.target.value}`))}
        className="absolute inset-0 size-full cursor-pointer opacity-0">
        {years.map((y) => (
          <option key={y.year} value={y.year}>
            {y.text}
          </option>
        ))}
      </select>
    </span>
  );
}
