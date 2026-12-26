"use client";

import { useState, useTransition } from "react";

import { REGIONS, type Region } from "@/lib/regions";
import { setTenderRegion } from "@/lib/tender-actions";

/**
 * The tender's PWD region among its facts. It reads like the other facts; an officer who clicks
 * it gets the list of regions. The change is saved at once (and recorded in the audit log).
 */
export function RegionPicker({
  tenderId,
  region,
  canEdit,
  locale,
  labels,
}: {
  tenderId: string;
  region: Region | null;
  canEdit: boolean;
  locale: string;
  labels: { region: string; notSet: string; failed: string; names: Record<Region, string> };
}) {
  const [pending, startTransition] = useTransition();
  const [failed, setFailed] = useState(false);
  const name = region ? labels.names[region] : labels.notSet;
  if (!canEdit) return <>{name}</>;
  return (
    <label className="relative rounded-[3px] focus-within:ring-2 focus-within:ring-ring">
      <span aria-hidden className={pending ? "opacity-50" : "hover:underline"}>
        {name}
      </span>
      <select suppressHydrationWarning
        value={region ?? ""}
        disabled={pending}
        aria-label={labels.region}
        onChange={(e) => {
          const next = e.target.value;
          setFailed(false);
          startTransition(async () => setFailed(!(await setTenderRegion(tenderId, next, locale)).ok));
        }}
        className="absolute inset-0 w-full cursor-pointer opacity-0"
      >
        <option value="">{labels.notSet}</option>
        {REGIONS.map((r) => (
          <option key={r} value={r}>
            {labels.names[r]}
          </option>
        ))}
      </select>
      {failed && (
        <span role="alert" className="ml-1 text-danger">
          {labels.failed}
        </span>
      )}
    </label>
  );
}
