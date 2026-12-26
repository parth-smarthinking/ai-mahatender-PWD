"use client";

import { useState } from "react";

/** "Created": a fixed period, or the officer's own dates, which then have two fields. */
export function CreatedFilter({
  value,
  from,
  to,
  labels,
}: {
  value: string;
  from: string;
  to: string;
  labels: { created: string; allTime: string; last30: string; thisFy: string; custom: string; from: string; to: string };
}) {
  const [chosen, setChosen] = useState(value);
  return (
    <>
      <label className="rg-field min-w-auto flex-[1_1_9.375rem]">
        {labels.created}
        <select suppressHydrationWarning name="created" value={chosen} onChange={(e) => setChosen(e.target.value)} className="rg-input bg-card px-2">
          <option value="">{labels.allTime}</option>
          <option value="30d">{labels.last30}</option>
          <option value="fy">{labels.thisFy}</option>
          <option value="custom">{labels.custom}</option>
        </select>
      </label>
      {chosen === "custom" && (
        <>
          <label className="rg-field flex-[0_1_9rem]">
            {labels.from}
            <input suppressHydrationWarning type="date" name="from" defaultValue={from} className="rg-input h-[2.375rem]" />
          </label>
          <label className="rg-field flex-[0_1_9rem]">
            {labels.to}
            <input suppressHydrationWarning type="date" name="to" defaultValue={to} className="rg-input h-[2.375rem]" />
          </label>
        </>
      )}
    </>
  );
}
