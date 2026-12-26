import { cn } from "@/lib/utils";

/* The line drawings of the design's bidder pages */
const drawings = {
  pencil: "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z",
  allPassed: "M18 6 7 17l-5-5M22 10l-7.5 7.5L13 16",
  fail: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0zM15 9l-6 6M9 9l6 6",
  review: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0zM12 8v4M12 16h.01",
  pass: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0zM16 9.5l-5 5-3-3",
  none: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0zM8 12h8",
  cross: "M18 6 6 18M6 6l12 12",
  tick: "M20 6 9 17l-5-5",
  talk: "M21 12a8 8 0 0 1-11.8 7L3 21l2-6.2A8 8 0 1 1 21 12z",
  dash: "M5 12h14",
  chevron: "m9 18 6-6-6-6",
  paper: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6",
} satisfies Record<string, string>;

export function BidIcon({
  name, size = 16, stroke = 2, label, className,
}: {
  name: keyof typeof drawings;
  size?: number; // in the design's pixels; it grows with the text size
  stroke?: number;
  label?: string; // what it says, if no word beside it does
  className?: string;
}) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round"
      role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}
      className={cn("shrink-0", className)} style={{ width: `${size / 16}rem`, height: `${size / 16}rem` }}>
      <path d={drawings[name]} />
    </svg>
  );
}
