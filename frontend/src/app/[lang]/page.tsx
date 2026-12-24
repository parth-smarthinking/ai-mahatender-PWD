import {
  ArrowRight,
  BarChart3,
  Cog,
  FileCheck2,
  FileUp,
  Languages,
  PlayCircle,
  ServerCog,
  ShieldCheck,
  Signature,
  UserCheck,
} from "lucide-react";
import Link from "next/link";
import { Fragment, Suspense } from "react";

import {
  BackendStatus,
  BackendStatusFallback,
} from "@/components/backend-status";
import { HeroVisual } from "@/components/home/hero-visual";
import { s } from "@/components/home/styles";
import { ShieldMark } from "@/components/shield-mark";
import { locales } from "@/i18n/config";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { cn } from "@/lib/utils";

const langNames = { en: "English", mr: "मराठी" } as const;

// Welcome page: what the portal does, the way in for officers, and how a tender is verified.
export default async function WelcomePage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const h = dict.home;
  const w = dict.welcome;
  const base = `/${locale}`;

  const links = [
    { href: base, label: h.nav.home, active: true },
    { href: `${base}/officer/tenders`, label: h.nav.tenders },
    { href: `${base}/officer/evaluations`, label: h.nav.scrutiny },
    { href: "#how", label: h.nav.process },
    { href: `${base}/officer/help`, label: h.nav.help },
  ];

  const stats = [
    { Icon: BarChart3, tone: s.statIndigo, ...h.stats[0] },
    { Icon: Languages, tone: s.statCoral, ...h.stats[1] },
    { Icon: UserCheck, tone: s.statTeal, ...h.stats[2] },
  ];

  const steps = [
    { Icon: FileUp, tone: s.stepBlue, ...h.process.steps[0] },
    { Icon: Cog, tone: s.stepIndigo, ...h.process.steps[1] },
    { Icon: Signature, tone: s.stepGreen, ...h.process.steps[2] },
  ];

  const trust = [
    { Icon: FileCheck2, text: w.trust1 },
    { Icon: UserCheck, text: w.trust2 },
    { Icon: ServerCog, text: w.trust3 },
  ];

  return (
    <div id="top" className={s.page}>
      {/* ---------- Top bar ---------- */}
      <header className="sticky top-3 z-30 px-3 pt-3 sm:px-6">
        <nav
          className={cn(
            s.glass,
            s.nav,
            "mx-auto flex max-w-7xl items-center gap-3 py-2.5 pr-2.5 pl-3 sm:pl-4",
          )}
        >
          <Link
            href={base}
            className="flex shrink-0 items-center gap-2.5 rounded-xl"
          >
            <ShieldMark id="nav" className="h-10 w-9" />
            <span className="text-lg font-extrabold tracking-tight whitespace-nowrap sm:text-xl">
              {dict.app.name}
            </span>
          </Link>

          <ul className="mx-auto hidden items-center gap-1 lg:flex">
            {links.map(({ href, label, active }) => (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={cn(s.navLink, active && s.navLinkActive)}
                >
                  {label}
                </Link>
              </li>
            ))}
          </ul>

          <div className="ml-auto flex items-center gap-2 lg:ml-0">
            <div
              role="group"
              aria-label={dict.language.label}
              className={cn(s.lang, "hidden sm:inline-flex")}
            >
              {locales.map((l) => (
                <Link
                  key={l}
                  href={`/${l}`}
                  lang={l}
                  aria-current={l === locale ? "true" : undefined}
                >
                  {langNames[l]}
                </Link>
              ))}
            </div>
            <Link
              href={`${base}/login`}
              className={cn(s.btn, s.btnNavy, s.btnSmall)}
            >
              <span className="hidden sm:inline">{h.signIn}</span>
              <span className="sm:hidden">{dict.auth.signIn}</span>
              <ShieldCheck className="size-4" aria-hidden />
            </Link>
          </div>
        </nav>
      </header>

      <main>
        {/* ---------- Hero ---------- */}
        <section className="mx-auto grid w-full max-w-7xl items-center gap-10 px-4 pt-12 pb-10 sm:px-8 lg:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)] lg:gap-6 lg:pt-16">
          <div className="@container space-y-8">
            <div className="space-y-7">
              {/* Three set lines: the lead, the highlighted task, and who it is for. */}
              <h1 className={s.title}>
                <span className="block">
                  {/* Keep hyphenated words ("AI-powered", "AI-आधारित") from breaking at the hyphen */}
                  {h.titleLead.split(" ").map((word, i) => (
                    <Fragment key={i}>
                      {i > 0 && " "}
                      {word.includes("-") ? <span className="whitespace-nowrap">{word}</span> : word}
                    </Fragment>
                  ))}
                </span>
                <span className="block">
                  <span className={s.titleAccent}>
                    {h.titleAccent}
                    <svg
                      className={s.titleSwash}
                      viewBox="0 0 400 18"
                      preserveAspectRatio="none"
                      aria-hidden
                    >
                      <path d="M3 13 C 90 3, 230 2, 397 9" />
                      <path d="M40 16 C 150 9, 260 8, 360 13" />
                    </svg>
                  </span>
                </span>
                {h.titleTail && <span className={s.titleTail}>{h.titleTail}</span>}
              </h1>
              <p className={cn(s.subtitle, "max-w-[40rem] text-lg leading-relaxed")}>
                {h.subtitle}
              </p>
            </div>

            <div className="flex flex-wrap gap-3 sm:gap-4">
              <Link
                href={`${base}/officer`}
                className={cn(s.btn, s.btnPrimary, "group")}
              >
                <ShieldCheck className="size-5" aria-hidden />
                {h.primary}
                <ArrowRight
                  className="size-4 transition-transform duration-150 group-hover:translate-x-0.5"
                  aria-hidden
                />
              </Link>
              <a href="#how" className={cn(s.btn, s.btnGlass)}>
                <PlayCircle className="size-5 text-[#0f6e68]" aria-hidden />
                {h.secondary}
              </a>
            </div>

            <ul className="grid gap-4 pt-2 sm:grid-cols-3">
              {stats.map(({ Icon, tone, value, label }) => (
                <li key={label} className={cn(s.stat, tone)}>
                  <span className={s.statIcon}>
                    <Icon className="size-6" aria-hidden />
                  </span>
                  <span className="min-w-0">
                    <span className={cn(s.statValue, "block")}>{value}</span>
                    <span className={cn(s.statLabel, "block")}>{label}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <HeroVisual t={h.visual} />
        </section>

        {/* ---------- How verification works ---------- */}
        <section
          id="how"
          className="mx-auto w-full max-w-7xl scroll-mt-28 px-4 pb-10 sm:px-8"
        >
          <div
            className={cn(
              s.glass,
              s.panel,
              "grid gap-8 p-6 sm:p-8 lg:grid-cols-[minmax(0,13rem)_1fr] lg:items-center lg:gap-10 lg:p-10",
            )}
          >
            <div>
              <p className="text-xs font-bold tracking-[0.16em] text-[#0f6e68] uppercase">
                {h.process.kicker}
              </p>
              <h2 className="mt-2 text-[1.75rem] leading-tight font-extrabold tracking-tight">
                {h.process.title}
              </h2>
            </div>

            <ol className="grid gap-8 md:grid-cols-[1fr_2.5rem_1fr_2.5rem_1fr] md:items-start md:gap-4">
              {steps.map(({ Icon, tone, title, desc }, i) => (
                <li key={title} className="contents">
                  {i > 0 && (
                    <span
                      className={cn(s.connector, "mt-8 hidden md:block")}
                      aria-hidden
                    />
                  )}
                  <div className="flex gap-4 md:flex-col">
                    <span className={cn(s.stepIcon, tone)}>
                      <Icon className="relative z-[1] size-8" aria-hidden />
                      <span className={s.stepBadge}>{i + 1}</span>
                    </span>
                    <div>
                      <h3 className="text-[1.05rem] leading-snug font-bold">
                        {title}
                      </h3>
                      <p className="mt-1.5 text-[0.92rem] leading-relaxed text-slate-600">
                        {desc}
                      </p>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* ---------- Promises ---------- */}
        <section className="mx-auto w-full max-w-7xl px-4 pb-12 sm:px-8">
          <ul className="grid gap-4 sm:grid-cols-3">
            {trust.map(({ Icon, text }) => (
              <li
                key={text}
                className="flex items-start gap-3 text-[0.95rem] leading-snug font-medium text-slate-700"
              >
                <span className={s.trustIcon}>
                  <Icon className="size-[18px]" aria-hidden />
                </span>
                <span className="pt-1.5">{text}</span>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="border-t border-slate-900/10">
        <div className="mx-auto flex w-full max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-5 text-sm text-slate-600 sm:px-8">
          <span className="font-medium">{dict.app.footer}</span>
          <div className="flex items-center gap-4">
            <div
              role="group"
              aria-label={dict.language.label}
              className={cn(s.lang, "sm:hidden")}
            >
              {locales.map((l) => (
                <Link
                  key={l}
                  href={`/${l}`}
                  lang={l}
                  aria-current={l === locale ? "true" : undefined}
                >
                  {langNames[l]}
                </Link>
              ))}
            </div>
            <Suspense
              fallback={<BackendStatusFallback label={dict.status.checking} />}
            >
              <BackendStatus
                online={dict.status.online}
                offline={dict.status.offline}
              />
            </Suspense>
          </div>
        </div>
      </footer>
    </div>
  );
}
