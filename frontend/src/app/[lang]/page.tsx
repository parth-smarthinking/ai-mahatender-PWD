import Link from "next/link";

import { Emblem } from "@/components/portal/emblem";
import { GovStrip } from "@/components/portal/gov-strip";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { fill, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const UPDATED = "2026-12-26"; // the day the texts of this page last changed

const navLink = "px-4 py-3 text-[0.875rem] hover:bg-[#e2e6e1]";
const card = "rounded-[0.375rem] border bg-card";

/** The public front page: what the system is, how a tender moves through it, and the way in. */
export default async function PortalHome() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const p = dict.portal;
  const base = `/${locale}`;
  const signIn = `${base}/login`;
  const bidder = `${signIn}?for=bidder`; // the bidder side is not open in the pilot: the page says so

  const nav = [
    { href: "#process", label: p.nav.process },
    { href: bidder, label: p.nav.tenders },
    { href: bidder, label: p.nav.bidders },
    { href: `${base}/officer/help`, label: p.nav.help },
    { href: "#contact", label: p.nav.contact },
  ];
  const notices = [
    { date: "2026-12-20", text: p.notice1 },
    { date: "2026-12-12", text: p.notice2 },
    { date: "2026-12-01", text: p.notice3 },
  ];
  const steps = [p.steps.prepare, p.steps.criteria, p.steps.bids, p.steps.evaluate, p.steps.report];
  const promises = [
    { ...p.promises.traceable, line: "border-l-[#2c6e68]" },
    { ...p.promises.accountable, line: "border-l-[#1e1e1c]" },
    { ...p.promises.secure, line: "border-l-[#1e7b45]" },
  ];

  return (
    <div className="rg-page">
      <GovStrip dict={dict} locale={locale} path="" withDepartment />
      <header className="flex flex-wrap items-center gap-4 border-b px-6 py-4">
        <Emblem alt={dict.app.emblem} className="size-16" />
        <div className="flex min-w-[17.5rem] flex-1 flex-col leading-[1.3]">
          <span className="text-[0.8125rem] text-muted-foreground">{p.department}</span>
          <span className="text-[1.375rem] font-bold">{dict.app.name}</span>
          <span className="text-[0.8125rem] text-[#3a3935]">{p.system}</span>
        </div>
        <Link href={signIn} className="inline-flex h-[2.625rem] items-center rounded-full bg-primary px-[1.125rem] text-[0.875rem] font-bold text-white hover:bg-accent-foreground">
          {p.signIn}
        </Link>
      </header>
      <nav aria-label={p.menu} className="flex flex-wrap border-b-[3px] border-primary px-6">
        <a href="#main" aria-current="page" className={cn(navLink, "bg-[#e2e6e1] font-bold shadow-[inset_0_-3px_0_#2c6e68]")}>
          {p.nav.home}
        </a>
        {nav.map(({ href, label }) => (
          <Link key={label} href={href} className={cn(navLink, "font-medium")}>
            {label}
          </Link>
        ))}
      </nav>

      <main id="main" className="mx-auto flex max-w-[80.5rem] flex-col gap-7 px-6 py-8">
        <div className="flex flex-wrap items-stretch gap-6">
          <section className={cn(card, "flex min-w-0 flex-[2_1_39.125rem] flex-col gap-[1.125rem] border-t-4 border-t-primary p-8 max-sm:p-5")}>
            <span className="text-[0.75rem] font-bold tracking-[0.08em] text-[#9a4f0a] uppercase">{p.pilot}</span>
            <h1 className="text-[2.125rem] leading-[1.2] font-bold tracking-normal max-sm:text-[1.625rem]">{p.title}</h1>
            <p className="max-w-[42.5rem] text-[0.9375rem] leading-[1.7] text-[#3a3935]">{p.intro}</p>
            <div className="flex flex-wrap gap-3">
              <Link href={signIn} className="inline-flex h-11 items-center rounded-full bg-primary px-5 text-[0.875rem] font-bold text-white hover:bg-accent-foreground">
                {p.signIn}
              </Link>
              <Link href={bidder} className="inline-flex min-h-11 items-center rounded-full border border-primary px-5 text-[0.875rem] font-bold text-primary hover:bg-accent">
                {p.bidderButton}
              </Link>
            </div>
          </section>
          <aside className={cn(card, "flex min-w-0 flex-[1_1_20.125rem] flex-col")}>
            <h2 className="rounded-t-[0.375rem] border-b bg-[#f0efeb] px-[1.125rem] py-3.5 text-[0.875rem] font-bold tracking-[0.05em] text-accent-foreground uppercase">
              {p.notices}
            </h2>
            {notices.map(({ date, text }) => (
              <div key={date} className="flex flex-col gap-[0.1875rem] border-b border-[#e4e2dd] px-[1.125rem] py-3.5 last:border-b-0">
                <span className="text-[0.6875rem] text-muted-foreground">{formatDate(date, locale)}</span>
                <span className="text-[0.8125rem] font-semibold">{text}</span>
              </div>
            ))}
          </aside>
        </div>

        <section id="process" className={cn(card, "flex flex-col gap-5 p-7 max-sm:p-5")}>
          <h2 className="text-[1.25rem] font-bold tracking-normal">{p.process}</h2>
          <ol className="grid grid-cols-[repeat(auto-fit,minmax(11.875rem,1fr))] overflow-hidden rounded-[0.375rem] border">
            {steps.map(({ title, text }, i) => (
              <li key={title} className="flex flex-col gap-2 border-r p-[1.125rem] last:border-r-0">
                <b className="text-[0.75rem] text-[#9a4f0a] uppercase">{fill(p.step, { n: i + 1 })}</b>
                <b className="text-[0.875rem]">{title}</b>
                <span className="text-[0.8125rem] leading-[1.5] text-[#4a4844]">{text}</span>
              </li>
            ))}
          </ol>
        </section>

        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(17.5rem,100%),1fr))] gap-5">
          {promises.map(({ title, text, line }) => (
            <section key={title} className={cn(card, "flex flex-col gap-2 border-l-4 p-5", line)}>
              <h2 className="text-[0.9375rem] font-bold tracking-normal">{title}</h2>
              <p className="text-[0.8125rem] leading-[1.6] text-[#4a4844]">{text}</p>
            </section>
          ))}
        </div>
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
        <div className="border-t px-6 py-3 text-center text-[0.75rem]">{fill(p.footer.updated, { date: formatDate(UPDATED, locale) })}</div>
      </footer>
    </div>
  );
}
