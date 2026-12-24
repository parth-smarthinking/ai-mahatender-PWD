import { getDictionary } from "@/i18n/dictionaries";

import { ShieldMark } from "./shield-mark";

/**
 * A calm loader: the app's shield inside a turning maroon ring, with "Loading…" under it.
 * Shown while a page fetches its data (the loading.tsx files and the shell's Suspense).
 */
export function PageLoaderView({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="grid min-h-[60svh] place-items-center">
      <div className="flex flex-col items-center gap-4">
        <span className="relative grid size-[4.5rem] place-items-center">
          <span className="absolute inset-0 rounded-full border-[3px] border-primary/12" aria-hidden />
          <span
            className="absolute inset-0 animate-spin rounded-full border-[3px] border-transparent border-t-primary border-r-primary/40 [animation-duration:0.9s]"
            aria-hidden
          />
          <ShieldMark id="loader" className="h-9 w-8" />
        </span>
        <span className="text-sm font-semibold text-muted-foreground">{label}</span>
      </div>
    </div>
  );
}

/** Default export of the loading.tsx files (kept under its old name). */
export async function PageSkeleton() {
  const dict = await getDictionary();
  return <PageLoaderView label={dict.status.loading} />;
}
