import { ArrowRight, BarChart3, Cog, FileCheck2, FileUp, Languages, PlayCircle, ServerCog, ShieldCheck, Signature, UserCheck } from "lucide-react";
import Link from "next/link";
import { Fragment } from "react";

import { HeroVisual } from "@/components/home/hero-visual";
import { s } from "@/components/home/styles";
import { Emblem } from "@/components/portal/emblem";
import { GovStrip } from "@/components/portal/gov-strip";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { fill, formatShortDay } from "@/lib/format";
import { cn } from "@/lib/utils";

const UPDATED = "2026-12-28"; // the day the texts of this page last changed

/** The public front page: what the system does, the way in for officers, and how a tender is verified. */
export default async function PortalHome() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const p = dict.portal;
  const h = dict.landing;
  const base = `/${locale}`;

  const links = [
    { href: `${base}/officer/tenders`, label: h.nav.tenders },
    { href: `${base}/officer/evaluations`, label: h.nav.scrutiny },
    { href: "#how", label: h.nav.process },
    { href: `${base}/officer/help`, label: h.nav.help },
    { href: "#contact", label: p.nav.contact },
  ];
  const stats = [
    { Icon: BarChart3, tone: s.statNavy, ...h.stats[0] },
    { Icon: Languages, tone: s.statGold, ...h.stats[1] },
    { Icon: UserCheck, tone: s.statTeal, ...h.stats[2] },
  ];
  const steps = [
    { Icon: FileUp, tone: s.stepNavy, ...h.process.steps[0] },
    { Icon: Cog, tone: s.stepTeal, ...h.process.steps[1] },
    { Icon: Signature, tone: s.stepGold, ...h.process.steps[2] },
  ];
  const trust = [
    { Icon: FileCheck2, text: h.trust[0] },
    { Icon: UserCheck, text: h.trust[1] },
    { Icon: ServerCog, text: p.promises.secure.text },
  ];
  const notices = [
    { date: "2026-12-20", text: p.notice1 },
    { date: "2026-12-12", text: p.notice2 },
    { date: "2026-12-01", text: p.notice3 },
  ];

  return (
    <div className={s.page}>
      <GovStrip dict={dict} locale={locale} path="" withDepartment />
      <header className="sticky top-0 z-30 px-3 pt-3 sm:px-6">
        <nav aria-label={p.menu} className={cn(s.glass, s.nav, "mx-auto flex max-w-7xl items-center gap-3 py-2.5 pr-2.5 pl-3 sm:pl-4")}>
          <Link href={base} className="flex shrink-0 items-center gap-2.5 rounded-xl">
            <Emblem alt={dict.app.emblem} className="size-11" />
            <span className="text-lg font-extrabold tracking-tight whitespace-nowrap sm:text-xl">{dict.app.name}</span>
          </Link>
          <ul className="mx-auto hidden items-center gap-1 lg:flex">
            <li>
              <a href="#main" aria-current="page" className={cn(s.navLink, s.navLinkActive)}>
                {h.nav.home}
              </a>
            </li>
            {links.map(({ href, label }) => (
              <li key={href}>
                <Link href={href} className={s.navLink}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
          <Link href={`${base}/login`} className={cn(s.btn, s.btnNavy, s.btnSmall, "ml-auto lg:ml-0")}>
            {p.signIn}
            <ShieldCheck className="size-4" aria-hidden />
          </Link>
        </nav>
      </header>

      <main id="main">
        <section className="mx-auto grid w-full max-w-7xl items-center gap-10 px-4 pt-12 pb-10 sm:px-8 lg:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)] lg:gap-6">
          <div className="@container min-w-0 space-y-8">
            <div className="space-y-7">
              {/* Three set lines: the lead, the highlighted task, and who it is for */}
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
                    <svg className={s.titleSwash} viewBox="0 0 400 18" preserveAspectRatio="none" aria-hidden>
                      <path d="M3 13 C 90 3, 230 2, 397 9" />
                      <path d="M40 16 C 150 9, 260 8, 360 13" />
                    </svg>
                  </span>
                </span>
                {h.titleTail && <span className={s.titleTail}>{h.titleTail}</span>}
              </h1>
              <p className={cn(s.subtitle, "max-w-[40rem] text-lg leading-relaxed")}>{h.subtitle}</p>
            </div>

            <div className="flex flex-wrap gap-3 sm:gap-4">
              <Link href={`${base}/officer`} className={cn(s.btn, s.btnPrimary, "group")}>
                <ShieldCheck className="size-5" aria-hidden />
                {h.primary}
                <ArrowRight className="size-4 transition-transform duration-150 group-hover:translate-x-0.5" aria-hidden />
              </Link>
              <a href="#how" className={cn(s.btn, s.btnGlass)}>
                <PlayCircle className="size-5 text-primary" aria-hidden />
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

        <section id="how" className="mx-auto w-full max-w-7xl scroll-mt-28 px-4 pb-10 sm:px-8">
          <div className={cn(s.glass, s.panel, "grid gap-8 p-6 sm:p-8 lg:grid-cols-[minmax(0,13rem)_1fr] lg:items-center lg:gap-10 lg:p-10")}>
            <div>
              <p className="text-xs font-bold tracking-[0.16em] text-primary uppercase">{h.process.kicker}</p>
              <h2 className="mt-2 text-[1.75rem] leading-tight font-extrabold tracking-tight">{h.process.title}</h2>
            </div>
            <ol className="grid gap-8 md:grid-cols-[1fr_2.5rem_1fr_2.5rem_1fr] md:items-start md:gap-4">
              {steps.map(({ Icon, tone, title, desc }, i) => (
                <li key={title} className="contents">
                  {i > 0 && <span className={cn(s.connector, "mt-8 hidden md:block")} aria-hidden />}
                  <div className="flex gap-4 md:flex-col">
                    <span className={cn(s.stepIcon, tone)}>
                      <Icon className="relative z-[1] size-8" aria-hidden />
                      <span className={s.stepBadge}>{i + 1}</span>
                    </span>
                    <div>
                      <h3 className="text-[1.05rem] leading-snug font-bold">{title}</h3>
                      <p className="mt-1.5 text-[0.92rem] leading-relaxed text-muted-foreground">{desc}</p>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto w-full max-w-7xl px-4 pb-10 sm:px-8">
          <ul className="grid gap-4 sm:grid-cols-3">
            {trust.map(({ Icon, text }) => (
              <li key={text} className="flex items-start gap-3 text-[0.95rem] leading-snug font-medium text-[#3a3935]">
                <span className={s.trustIcon}>
                  <Icon className="size-[18px]" aria-hidden />
                </span>
                <span className="pt-1.5">{text}</span>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="notices" className="mx-auto w-full max-w-7xl px-4 pb-12 sm:px-8">
          <h2 id="notices" className="mb-3 text-xs font-bold tracking-[0.16em] text-primary uppercase">{p.notices}</h2>
          <ul className="grid gap-4 sm:grid-cols-3">
            {notices.map(({ date, text }) => (
              <li key={date} className="flex flex-col gap-1 rounded-2xl border bg-card px-5 py-4">
                <span className="text-[0.75rem] text-muted-foreground">{formatShortDay(date, locale)}</span>
                <span className="text-[0.9rem] font-semibold">{text}</span>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer id="contact" className="border-t text-[0.8125rem] text-muted-foreground">
        <div className="mx-auto grid max-w-[80.5rem] grid-cols-[repeat(auto-fit,minmax(13.75rem,1fr))] gap-6 px-6 py-7">
          <div className="flex flex-col gap-1.5">
            <b className="text-foreground">{p.footer.dept}</b>
            <span>{p.footer.gov}</span>
            <span>{p.footer.owner}</span>
          </div>
          <div className="flex flex-col gap-1.5">
            <b className="text-foreground">{p.footer.help}</b>
            <span>{p.footer.phone}</span>
            <span>{p.footer.email}</span>
            <span>{p.footer.hours}</span>
          </div>
          <div className="flex flex-col gap-1.5">
            <b className="text-foreground">{p.footer.policies}</b>
            {/* The department has not given these texts yet, so there is nothing to open */}
            {[p.footer.privacy, p.footer.terms, p.footer.accessibility].map((name) => (
              <span key={name} className="text-foreground underline">
                {name}
              </span>
            ))}
          </div>
        </div>
        <div className="border-t px-6 py-3 text-center text-[0.75rem]">{fill(p.footer.updated, { date: formatShortDay(UPDATED, locale) })}</div>
      </footer>
    </div>
  );
}
