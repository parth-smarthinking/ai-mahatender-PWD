"use client"; // Error pages must be Client Components

import Link from "next/link";
import { useEffect } from "react";

import { useErrorText } from "@/components/error-text";

/** Shown in place of an officer page that failed, e.g. when the backend can't be reached. */
export default function OfficerError({ error, retry }: { error: unknown; retry: () => void }) {
  const labels = useErrorText();
  useEffect(() => {
    console.error(error);
  }, [error]);
  if (!labels) return null;
  return (
    <section role="alert" className="rg-section max-w-[60rem]">
      <div className="rg-head">
        <h1 className="rg-h2">{labels.title}</h1>
      </div>
      <div className="flex flex-col items-start gap-3.5 p-4">
        <p className="text-[0.8125rem] leading-[1.6] text-[#3a3935]">{labels.hint}</p>
        <div className="flex flex-wrap gap-2.5">
          <button type="button" onClick={() => retry()} className="rg-btn">
            {labels.retry}
          </button>
          <Link href={labels.homeHref} className="rg-btn2">
            {labels.home}
          </Link>
        </div>
      </div>
    </section>
  );
}
