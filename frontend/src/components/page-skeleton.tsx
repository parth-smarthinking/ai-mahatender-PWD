import { getDictionary } from "@/i18n/dictionaries";

import { Emblem } from "./portal/emblem";

/**
 * While a page fetches its data: the department's emblem and "Loading…".
 * Shown by the loading.tsx files and the shell's Suspense.
 */
export function PageLoaderView({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="grid min-h-[60svh] place-items-center">
      <div className="flex flex-col items-center gap-3">
        <Emblem alt="" className="size-14 animate-pulse" />
        <span className="text-[0.8125rem] font-semibold text-muted-foreground">{label}</span>
      </div>
    </div>
  );
}

/** Default export of the loading.tsx files (kept under its old name). */
export async function PageSkeleton() {
  const dict = await getDictionary();
  return <PageLoaderView label={dict.status.loading} />;
}
