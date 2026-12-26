"use client";

import { startTransition, useActionState } from "react";

import { setDocumentType, type ActionState } from "@/lib/evaluation-actions";
import { cn } from "@/lib/utils";

/** What kind of document a file is. Saved as soon as the officer picks one. */
export function DocTypeSelect({
  fields,
  value,
  options,
  labels,
  errors,
  className,
}: {
  fields: Record<string, string>;
  value: string | null;
  options: { value: string; label: string }[];
  labels: { docType: string; choose: string };
  errors: Record<NonNullable<ActionState["error"]>, string>;
  className?: string; // another look than on the upload step
}) {
  const [state, action, pending] = useActionState(setDocumentType, {});

  function pick(docType: string) {
    const form = new FormData();
    for (const [name, v] of Object.entries(fields)) form.set(name, v);
    form.set("doc_type", docType);
    startTransition(() => action(form));
  }

  return (
    <div>
      <select suppressHydrationWarning
        aria-label={labels.docType}
        value={value ?? ""}
        disabled={pending}
        onChange={(e) => pick(e.target.value)}
        className={className ?? cn("h-10 w-full rounded-md border bg-card px-2 text-sm", !value && "border-2 border-warning")}
      >
        {!value && <option value="">{labels.choose}</option>}
        {value && !options.some((o) => o.value === value) && <option value={value}>{value}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      {state.error && (
        <p role="alert" className="mt-1 text-sm text-danger">
          {errors[state.error]} {state.detail}
        </p>
      )}
    </div>
  );
}
