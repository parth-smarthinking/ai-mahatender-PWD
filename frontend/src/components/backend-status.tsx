import { getBackendHealth } from "@/lib/api";
import { cn } from "@/lib/utils";

/**
 * Small "System online/offline" indicator from the backend's /health/ready.
 * It is an async server component: wrap it in <Suspense> so the rest of the page
 * shows immediately and this streams in when the check finishes.
 */
export async function BackendStatus({ online, offline }: { online: string; offline: string }) {
  const health = await getBackendHealth();
  const up = health === "online";
  return (
    <span className="inline-flex items-center gap-2 text-sm text-muted-foreground">
      <span className={cn("size-2 shrink-0 rounded-full", up ? "bg-success" : "bg-danger")} aria-hidden />
      <span className="group-data-[collapsed=true]/sb:sr-only">{up ? online : offline}</span>
    </span>
  );
}

export function BackendStatusFallback({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-muted-foreground">
      <span className="size-2 shrink-0 animate-pulse rounded-full bg-muted-foreground/50" aria-hidden />
      <span className="group-data-[collapsed=true]/sb:sr-only">{label}</span>
    </span>
  );
}
