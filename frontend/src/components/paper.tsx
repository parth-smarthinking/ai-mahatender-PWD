import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/*
  Shared parts of the design "Paper & Ink"; their look is in app/paper.css.
*/

// The design's own line drawings, for the small tiles in headings and actions
const drawings = {
  building: "M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18zM6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2M10 6h4M10 10h4M10 14h4M10 18h4",
  calendar: "M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM16 2v4M8 2v4M3 10h18",
  papers: "M16 2H8a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V6zM4 7v13a2 2 0 0 0 2 2h10M10 9h6M10 13h6",
  warning: "M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0zM12 9v4M12 17h.01",
  spark: "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 3v4M17 5h4",
  upload: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12",
  tick: "M20 6 9 17l-5-5",
  rupee: "M6 3h12M6 8h12M6 13l8.5 8M6 13h3a5 5 0 0 0 0-10",
  checklist: "M9 2h6a1 1 0 0 1 1 1v2a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1zM16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2M9 14l2 2 4-4",
} satisfies Record<string, string>;

export type Drawing = keyof typeof drawings;

export function LineIcon({ name, className }: { name: Drawing; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={drawings[name]} />
    </svg>
  );
}

const tiles = {
  teal: "pk-icon-teal",
  navy: "pk-icon-navy",
  gold: "pk-icon-gold",
  violet: "pk-icon-violet",
  green: "pk-icon-green",
  amber: "pk-icon-amber",
};

export function IconTile({ icon, colour }: { icon: Drawing; colour: keyof typeof tiles }) {
  return (
    <span className={cn("pk-icon", tiles[colour])}>
      <LineIcon name={icon} />
    </span>
  );
}

export type ChipColour = "teal" | "navy" | "amber" | "red";
export const chipColour: Record<ChipColour, string> = { teal: "pk-teal", navy: "pk-navy", amber: "pk-amber", red: "pk-red" };

/** A short word in a tinted pill. The word carries the meaning, the colour only helps. */
export function Chip({ colour, className, children }: { colour: ChipColour; className?: string; children: ReactNode }) {
  return <span className={cn("pk-chip", chipColour[colour], className)}>{children}</span>;
}

/** A card with a heading row: an optional icon tile, the title, and something at its end. */
export function Panel({
  id,
  title,
  icon,
  end,
  className,
  children,
}: {
  id: string;
  title: string;
  icon?: ReactNode;
  end?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={cn("pk-card", className)}>
      <div className="pk-head">
        {icon}
        <h2 id={`${id}-title`}>{title}</h2>
        {end}
      </div>
      {children}
    </section>
  );
}

/** A translated sentence with a part of it in bold: rich("Ranked for {tender}", { tender: <b>…</b> }). */
export function rich(template: string, values: Record<string, ReactNode>): ReactNode[] {
  return template.split(/(\{\w+\})/).map((part, i) => {
    const key = /^\{(\w+)\}$/.exec(part)?.[1];
    return <span key={i}>{key ? values[key] : part}</span>;
  });
}
