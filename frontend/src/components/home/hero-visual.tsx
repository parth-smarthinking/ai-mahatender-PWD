import { Check, FileSearch, PenLine } from "lucide-react";

import type { Dictionary } from "@/i18n/dictionaries";
import { cn } from "@/lib/utils";

import { s } from "./styles";
import { ShieldMark } from "../shield-mark";

type Visual = Dictionary["home"]["visual"];

/**
 * The welcome page picture: three tender sheets (notice, BOQ, DTP) lifted apart in an
 * isometric stack, the top one being scanned, with its checks ticked and one row flagged
 * for clarification. Around it: a gold seal, a security shield, the "source page" and
 * "officer sign-off" chips, and rupee data nodes joined by thin lines. Sample values only.
 * Pure CSS/SVG, no images; all motion stops for people who ask for reduced motion.
 */
export function HeroVisual({ t }: { t: Visual }) {
  return (
    <figure className={s.stageWrap} aria-label={t.label}>
      <div className={s.stage} aria-hidden>
        <div className={s.floor} />

        {/* lines between the rupee nodes, behind everything else */}
        <svg className={s.links} viewBox="0 0 560 560">
          <path d="M319 489 C 360 500, 410 470, 449 439" />
          <path d="M449 439 C 500 400, 520 320, 511 255" />
          <path d="M511 255 C 500 200, 470 170, 430 160" />
          <path d="M86 382 C 120 450, 220 500, 319 489" />
        </svg>

        <div className={s.bob}>
          <div className={s.iso}>
            <div className={cn(s.sheet, s.sheetBack)}>
              <span className={s.sheetTab}>{t.back2}</span>
            </div>
            <div className={cn(s.sheet, s.sheetBack)}>
              <span className={s.sheetTab}>{t.back1}</span>
            </div>

            <div className={cn(s.sheet, s.sheetTop)}>
              <div className={s.beam} />
              <div className={s.sheetHead}>
                <span className={s.sheetKind}>{t.sheet}</span>
                <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#1c3150" strokeWidth="1.8">
                  <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" strokeLinejoin="round" />
                  <path d="M14 3v5h5" strokeLinejoin="round" />
                </svg>
              </div>
              <div className={s.sheetId}>{t.id}</div>
              <span className={s.statusPill}>
                <Check className="size-3" strokeWidth={3} />
                {t.status}
              </span>

              <div className={s.rows}>
                {t.rows.map((row, i) => (
                  <div key={row} className={s.row}>
                    {i === 2 ? (
                      <span className={s.flag}>!</span>
                    ) : (
                      <span className={s.tick}>
                        <Check className="size-3" strokeWidth={3.5} />
                      </span>
                    )}
                    <span>{row}</span>
                    {i === 2 ? <span className={s.flagText}>{t.clarify}</span> : <span className={s.rowBar} />}
                  </div>
                ))}
              </div>

              <div className={s.signRow}>
                <span>{t.sign}</span>
                <svg className={s.signature} viewBox="0 0 92 30" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
                  <path d="M4 22c6-10 10-16 13-14s-6 14-2 14 8-12 12-12-2 10 2 10 6-8 10-8 1 7 5 7 8-5 12-6" />
                  <path d="M3 27h86" strokeWidth="0.8" opacity="0.5" />
                </svg>
              </div>
            </div>
          </div>
        </div>

        {/* gold seal: a ring of text, a milled rim and a tick, not any official emblem */}
        <div className={cn(s.float, s.seal)}>
          <div className={s.coin}>
            <svg viewBox="0 0 132 132">
              <defs>
                <path id="home-seal-ring" d="M66 66 m-44 0 a44 44 0 1 1 88 0 a44 44 0 1 1 -88 0" />
              </defs>
              <circle cx="66" cy="66" r="52" fill="none" stroke="rgb(124 82 8 / 45%)" strokeWidth="1.2" />
              <circle cx="66" cy="66" r="34" fill="rgb(255 240 190 / 35%)" stroke="rgb(124 82 8 / 45%)" strokeWidth="1.2" />
              <text fontSize="9.5" fontWeight="700" letterSpacing="1.6" fill="rgb(92 56 0 / 80%)">
                <textPath href="#home-seal-ring" startOffset="0">
                  {t.seal} · {t.seal}
                </textPath>
              </text>
              <path d="m52 66 9 9 19-19" fill="none" stroke="rgb(92 56 0 / 85%)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
        </div>

        <div className={cn(s.float, s.shield)}>
          <ShieldMark id="hero" className="size-full" />
        </div>

        <div className={cn(s.float, s.chip, s.chipSource, s.glass)}>
          <span className={s.chipIcon} style={{ background: "linear-gradient(180deg,#2a4a74,#1a3152)" }}>
            <FileSearch className="size-3.5" />
          </span>
          {t.source}
        </div>
        <div className={cn(s.float, s.chip, s.chipSign, s.glass)}>
          <span className={s.chipIcon} style={{ background: "linear-gradient(180deg,#17807a,#0c5955)" }}>
            <PenLine className="size-3.5" />
          </span>
          {t.sign}
        </div>

        <span className={cn(s.float, s.node, s.nodeBlue, s.n1)}>₹</span>
        <span className={cn(s.float, s.node, s.nodeGold, s.n2)}>₹</span>
        <span className={cn(s.float, s.node, s.nodeGreen, s.n3)}>₹</span>
      </div>
    </figure>
  );
}
