import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/*
  Shared parts of the design's register pages (portal, tenders, bidders, users); their look is
  in app/paper.css under rg-. The soft cards of the other pages are in paper.tsx.
*/

export type TagColour = "grey" | "teal" | "amber" | "green" | "red" | "ink";
const colours: Record<TagColour, string> = {
  grey: "rg-grey",
  teal: "rg-teal",
  amber: "rg-amber",
  green: "rg-green",
  red: "rg-red",
  ink: "rg-ink",
};

/** A status word in a square tag. */
export function Tag({ colour, className, children }: { colour: TagColour; className?: string; children: ReactNode }) {
  return <span className={cn("rg-tag", colours[colour], className)}>{children}</span>;
}

/** A status word in a round tag, as in the list of bidders. */
export function RoundTag({ colour, className, children }: { colour: TagColour; className?: string; children: ReactNode }) {
  return <span className={cn("rg-pill", colours[colour], className)}>{children}</span>;
}

export interface Crumb {
  label: string;
  href?: string; // none: the page itself
}

/** "(←) Home › Technical Evaluation". Without `back` there is no round arrow before it. */
export function Crumbs({ items, back, label }: { items: Crumb[]; back?: { href: string; label: string }; label: string }) {
  return (
    <nav aria-label={label} className="rg-crumbs print:hidden">
      {back && (
        <Link href={back.href} aria-label={back.label} title={back.label} className="rg-back">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M19 12H5M11 18l-6-6 6-6" />
          </svg>
        </Link>
      )}
      <span className="flex min-w-0 flex-wrap gap-x-1.5">
        {items.map((item, i) => (
          <span key={i} className="flex gap-x-1.5">
            {i > 0 && <span aria-hidden>›</span>}
            {item.href ? (
              <Link href={item.href}>{item.label}</Link>
            ) : (
              <span aria-current="page">{item.label}</span>
            )}
          </span>
        ))}
      </span>
    </nav>
  );
}

/** The page's name with a line about it, and its buttons at the end. A thin rule closes it. */
export function RegisterTitle({ title, text, actions }: { title: ReactNode; text?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="rg-title">
      <div className="min-w-0 flex-1 basis-[18.75rem]">
        <h1>{title}</h1>
        {text && <p>{text}</p>}
      </div>
      {actions}
    </div>
  );
}

/** A section with a tinted head. */
export function RegisterSection({
  id,
  title,
  end,
  className,
  children,
}: {
  id: string;
  title: ReactNode;
  end?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className={cn("rg-section", className)}>
      <div className="rg-head">
        <h2 id={id}>{title}</h2>
        {end}
      </div>
      {children}
    </section>
  );
}

/** The first letters of a firm, for its small square: "Shree Electricals Pvt. Ltd." -> "SE". */
export function initialsOf(name: string): string {
  const words = name.replace(/^(m\/s\.?|messrs\.?)\s+/i, "").split(/\s+/).filter((w) => /^[\p{L}\d]/u.test(w));
  return words.slice(0, 2).map((w) => w[0].toUpperCase()).join("");
}
