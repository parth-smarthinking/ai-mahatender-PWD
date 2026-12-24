import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

/** Title block used at the top of every inner page: optional back button (an arrow; the page it goes to is its tooltip), title, one-line help, actions on the right. */
export function PageHeader({
  title,
  description,
  back,
  eyebrow,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  back?: { href: string; label: string };
  eyebrow?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-5 space-y-2">
      {/* back link and the status chips share one row, so the title sits close to the top */}
      {(back || eyebrow) && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          {back && (
            <Link
              href={back.href}
              aria-label={back.label}
              title={back.label}
              className="grid size-9 place-items-center rounded-full bg-card text-muted-foreground shadow-[0_2px_6px_-3px_rgb(15_23_42/25%)] ring-1 ring-border transition-colors hover:text-foreground hover:ring-foreground/25 focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none print:hidden"
            >
              <ArrowLeft className="size-[18px]" aria-hidden />
            </Link>
          )}
          {back && eyebrow && <span className="h-4 w-px bg-border print:hidden" aria-hidden />}
          {eyebrow}
        </div>
      )}
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
        <div className="min-w-0 space-y-1">
          <h1 className="font-display text-[1.6rem] leading-tight font-extrabold tracking-tight text-balance sm:text-[1.9rem]">{title}</h1>
          {description && <p className="max-w-3xl text-[15px] text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2 print:hidden">{actions}</div>}
      </div>
    </div>
  );
}

/** A reference number as a soft chip in figures-style mono: "PWDE-2026-001", "Notice 97". */
export function IdTag({ children }: { children: ReactNode }) {
  return (
    <span className="figures inline-block w-fit rounded-md border border-primary/15 bg-accent px-2 py-0.5 font-mono text-[12px] font-medium tracking-wide text-accent-foreground">
      {children}
    </span>
  );
}
