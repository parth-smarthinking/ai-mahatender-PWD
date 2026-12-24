import { cn } from "@/lib/utils";

export interface StackLine {
  label: string;
  value: string;
}

/**
 * The three documents of a tender (BOQ, notice, DTP) as sheets of paper on a desk, in 3D.
 * As the officer completes the steps the sheets slide together into one neat stack and the
 * values they typed appear on the top sheet, as if typed onto it; when the documents are made
 * they get a GENERATED stamp, and after approval the vermilion seal.
 *
 * Pure CSS 3D (perspective + transforms), no WebGL library: nothing to download, it renders on
 * the server with the page and never blocks the form. A three.js scene could do soft shadows
 * and lighting, but would add ~150 kB of script for a picture; this is a few <div>s.
 * The motion is short (250 ms) and globals.css turns it off for prefers-reduced-motion.
 * For screen readers it is one image with a sentence (`summary`); the sheets are hidden.
 */
export function DocumentStack({
  docs,
  progress,
  lines,
  state,
  stamp,
  summary,
  size = "md",
}: {
  docs: [string, string, string]; // bottom to top: BOQ, notice, DTP
  progress: number; // 0..1, steps done
  lines: StackLine[]; // values shown typed on the top sheet
  state: "editing" | "generated" | "approved";
  stamp: string; // the word on the stamp
  summary: string;
  size?: "md" | "sm";
}) {
  const p = Math.max(0, Math.min(1, progress));
  const spread = 1 - p; // fanned out at the start, a neat stack at the end
  // Sheet width. Tilted and fanned out, the sheets cover about 2.15 x w across and lean to
  // the right, so w is chosen to keep them inside the box (360 / 280 px wide) and the
  // stack is nudged left by 0.12 x w to sit centred. Nothing spills onto the form beside it.
  const w = size === "sm" ? 126 : 166;
  const h = Math.round(w * 1.414); // A4
  const seal = Math.round(w * 0.42);

  return (
    <div role="img" aria-label={summary} className={cn("relative mx-auto w-full select-none", size === "sm" ? "h-[240px] max-w-[280px]" : "h-[320px] max-w-[360px]")}>
      <div aria-hidden className="absolute inset-0 [perspective:1300px]">
        <div
          className="absolute top-1/2 left-1/2 [transform-style:preserve-3d]"
          style={{ width: w, height: h, marginLeft: -w / 2 - Math.round(w * 0.12), marginTop: -h / 2, transform: "rotateX(44deg) rotateZ(-28deg)" }}
        >
          {/* the shadow of the stack on the desk */}
          <div
            className="absolute inset-0 rounded-[2px] bg-primary/25 blur-xl transition-transform duration-250 ease-out"
            style={{ transform: `translate3d(10px, 14px, 0) scale(${1 + spread * 0.35})` }}
          />
          {docs.map((name, i) => {
            const top = i === 2;
            const x = spread * (i - 1) * 0.3 * w;
            const y = spread * (1 - i) * 0.1 * h;
            const z = i * 7 + spread * i * 10;
            return (
              <div
                key={name}
                className={cn(
                  "absolute inset-0 overflow-hidden rounded-[2px] border border-rule bg-card transition-transform duration-250 ease-out",
                  "shadow-[0_1px_0_oklch(0.3_0.05_258/10%),0_8px_14px_-10px_oklch(0.25_0.05_258/45%)]",
                )}
                style={{ transform: `translate3d(${x}px, ${y}px, ${z}px)` }}
              >
                <div className="flex items-center justify-between border-b border-rule px-2.5 py-1.5">
                  <span className="truncate font-mono text-[8.5px] font-semibold tracking-[0.12em] text-primary uppercase">{name}</span>
                  <span className="size-1.5 shrink-0 bg-brand-accent" />
                </div>
                {top ? (
                  <div className="space-y-1.5 px-2.5 pt-2">
                    {lines.map((l, k) => (
                      <div key={l.label} className="animate-[ink-in_220ms_ease-out_both]" style={{ animationDelay: `${80 + k * 60}ms` }}>
                        <p className="truncate font-mono text-[6.5px] tracking-wider text-muted-foreground uppercase">{l.label}</p>
                        <p className="truncate font-mono text-[9.5px] leading-tight font-semibold text-foreground">{l.value}</p>
                      </div>
                    ))}
                    <div className="ruled mt-2 h-24 opacity-80" />
                  </div>
                ) : (
                  <div className="ruled mx-2.5 mt-3 h-[70%] opacity-70" />
                )}
              </div>
            );
          })}

          {/* the stamp: DRAFT while editing, GENERATED once made, the vermilion seal when approved */}
          <div
            className="absolute right-3 bottom-5 transition-transform duration-250 ease-out"
            style={{ transform: `translate3d(${spread * 0.3 * w}px, ${-spread * 0.1 * h}px, ${14 + spread * 20 + 2}px) rotate(-16deg)` }}
          >
            <div
              className={cn(
                "grid animate-[stamp_260ms_cubic-bezier(.2,.9,.3,1.3)_both] place-items-center rounded-full border-[3px] border-double text-center",
                state === "approved" && "border-brand-accent text-brand-accent",
                state === "generated" && "border-info text-info",
                state === "editing" && "border-muted-foreground/60 text-muted-foreground/80",
              )}
              style={{ width: seal, height: seal }}
            >
              <span className="px-1 font-mono text-[8px] leading-tight font-semibold tracking-[0.12em] uppercase">{stamp}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
