"use client";

import { ChevronDown, Loader2, MapPin } from "lucide-react";
import { useState, useTransition } from "react";

import { REGIONS, type Region } from "@/lib/regions";
import { setTenderRegion } from "@/lib/tender-actions";
import { cn } from "@/lib/utils";

/**
 * The tender's PWD region, shown beside its reference. An officer can change it right there;
 * the change is saved at once (and recorded in the audit log).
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
  const pill = cn(
    "inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-[13px] font-semibold",
    region ? "border-border bg-card text-foreground" : "border-dashed text-muted-foreground",
  );

  if (!canEdit) {
    return (
      <span className={pill}>
        <MapPin className="size-3.5" aria-hidden />
        {name}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-2">
      <label className={cn(pill, "relative cursor-pointer pr-6 hover:border-primary/50")}>
        {pending ? <Loader2 className="size-3.5 animate-spin" aria-hidden /> : <MapPin className="size-3.5" aria-hidden />}
        <span className="sr-only">{labels.region}</span>
        {name}
        <ChevronDown className="pointer-events-none absolute right-2 size-3.5" aria-hidden />
        <select suppressHydrationWarning
          value={region ?? ""}
          disabled={pending}
          onChange={(e) => {
            const next = e.target.value;
            setFailed(false);
            startTransition(async () => setFailed(!(await setTenderRegion(tenderId, next, locale)).ok));
          }}
          className="absolute inset-0 cursor-pointer opacity-0"
          aria-label={labels.region}
        >
          <option value="">{labels.notSet}</option>
          {REGIONS.map((r) => (
            <option key={r} value={r}>{labels.names[r]}</option>
          ))}
        </select>
      </label>
      {failed && <span role="alert" className="text-xs text-danger">{labels.failed}</span>}
    </span>
  );
}
