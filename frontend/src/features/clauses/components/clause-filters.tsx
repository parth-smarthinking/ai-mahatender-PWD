"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTransition } from "react";

interface Choice {
  value: string;
  label: string;
}

/** Which clauses to list. The choices are in the address, so a list can be bookmarked. */
export function ClauseFilters({
  values,
  divisions,
  formats,
  sections,
  works,
  labels,
}: {
  values: { division: string; format: string; section: string; work: string; off: boolean };
  divisions: Choice[];
  formats: Choice[];
  sections: Choice[];
  works: Choice[];
  labels: { division: string; format: string; section: string; work: string; all: string; showOff: string };
}) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [pending, start] = useTransition();

  function set(name: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    next.delete("clause"); // the open clause may not be in the new list
    next.delete("tab");
    const clears = name === "division" ? ["format", "section", "work_type"] : name === "format" ? ["section"] : [];
    for (const key of clears) next.delete(key);
    start(() => router.push(`${pathname}?${next}`, { scroll: false }));
  }
  const select = (name: string, label: string, value: string, choices: Choice[], all?: string) => (
    <label className="pk-label">
      {label}
      <select suppressHydrationWarning value={value} onChange={(e) => set(name, e.target.value)} className="pk-input">
        {all && <option value="">{all}</option>}
        {choices.map((c) => (
          <option key={c.value} value={c.value}>{c.label}</option>
        ))}
      </select>
    </label>
  );

  return (
    <div className="pk-card cl-filters" aria-busy={pending}>
      {select("division", labels.division, values.division, divisions)}
      {select("format", labels.format, values.format, formats)}
      {select("section", labels.section, values.section, sections, labels.all)}
      {select("work_type", labels.work, values.work, works, labels.all)}
      <label className="flex h-10 items-center gap-2 self-end text-[0.8125rem] font-semibold">
        <input suppressHydrationWarning type="checkbox" checked={values.off} onChange={(e) => set("off", e.target.checked ? "1" : "")} className="size-[1.125rem] accent-primary" />
        {labels.showOff}
      </label>
    </div>
  );
}
