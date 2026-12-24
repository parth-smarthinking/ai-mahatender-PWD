"use client"; // Error pages must be Client Components

import { House, RotateCw, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";

import { useErrorText } from "@/components/error-text";
import { Button } from "@/components/ui/button";

/** Shown in place of an officer page that failed, e.g. when the backend can't be reached. */
export default function OfficerError({ error, retry }: { error: unknown; retry: () => void }) {
  const labels = useErrorText();
  useEffect(() => {
    console.error(error);
  }, [error]);
  if (!labels) return null;
  return (
    <div role="alert" className="grid min-h-[60svh] place-items-center p-4 text-center">
      <div className="max-w-md space-y-4">
        <TriangleAlert className="mx-auto size-10 text-warning" aria-hidden />
        <h1 className="font-display text-2xl font-extrabold tracking-tight">{labels.title}</h1>
        <p className="text-[15px] text-muted-foreground">{labels.hint}</p>
        <div className="flex flex-wrap justify-center gap-3">
          <Button type="button" size="lg" onClick={() => retry()}>
            <RotateCw className="size-5" aria-hidden />
            {labels.retry}
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link href={labels.homeHref}>
              <House className="size-5" aria-hidden />
              {labels.home}
            </Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
