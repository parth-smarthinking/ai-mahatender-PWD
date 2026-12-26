"use client";

import { useSyncExternalStore } from "react";

const KEY = "mt-text-scale";
const CHANGE_EVENT = "mt-text-scale-change";
const SCALES = [0.9, 1, 1.1, 1.2, 1.3];

function read(): number {
  try {
    const saved = Number(localStorage.getItem(KEY));
    return SCALES.includes(saved) ? saved : 1;
  } catch {
    return 1; // storage blocked: the normal size, not remembered
  }
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function apply(scale: number) {
  document.documentElement.style.setProperty("--text-scale", String(scale));
  try {
    localStorage.setItem(KEY, String(scale));
  } catch {}
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

/** Runs while the page is being read, so the chosen size is there before anything is drawn. */
export function TextSizeScript() {
  const script = `try{var s=Number(localStorage.getItem("${KEY}"));if(${JSON.stringify(SCALES)}.includes(s))document.documentElement.style.setProperty("--text-scale",s)}catch(e){}`;
  return (
    <script
      // In the browser React must not see a script to run: it has run already
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: script }}
    />
  );
}

/** A− and A+: every size in the app is in rem, so the whole page grows (see globals.css). */
export function TextSize({ labels }: { labels: { group: string; smaller: string; larger: string } }) {
  const scale = useSyncExternalStore(subscribe, read, () => 1);
  const place = SCALES.indexOf(scale);
  const button =
    "grid size-[1.625rem] place-items-center rounded-full border bg-transparent font-semibold text-sidebar-foreground transition-colors hover:border-primary hover:text-accent-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none disabled:pointer-events-none disabled:opacity-40";
  return (
    <span role="group" aria-label={labels.group} className="inline-flex gap-0.5 group-data-[collapsed=true]/sb:hidden">
      <button suppressHydrationWarning type="button" aria-label={labels.smaller} title={labels.smaller} disabled={place === 0}
        onClick={() => apply(SCALES[place - 1])} className={`${button} text-[0.625rem]`}>
        A−
      </button>
      <button suppressHydrationWarning type="button" aria-label={labels.larger} title={labels.larger} disabled={place === SCALES.length - 1}
        onClick={() => apply(SCALES[place + 1])} className={`${button} text-xs`}>
        A+
      </button>
    </span>
  );
}

/** "A− A A+" as plain letters, for the strip on the public pages. */
export function PlainTextSize({ labels }: { labels: { group: string; smaller: string; normal: string; larger: string } }) {
  const scale = useSyncExternalStore(subscribe, read, () => 1);
  const place = SCALES.indexOf(scale);
  const steps = [
    { sign: "A−", label: labels.smaller, to: SCALES[Math.max(0, place - 1)] },
    { sign: "A", label: labels.normal, to: 1 },
    { sign: "A+", label: labels.larger, to: SCALES[Math.min(SCALES.length - 1, place + 1)] },
  ];
  return (
    <span role="group" aria-label={labels.group} className="flex gap-[0.3em]">
      {steps.map(({ sign, label, to }) => (
        <button suppressHydrationWarning key={sign} type="button" aria-label={label} title={label} onClick={() => apply(to)} className="cursor-pointer hover:text-foreground">
          {sign}
        </button>
      ))}
    </span>
  );
}
