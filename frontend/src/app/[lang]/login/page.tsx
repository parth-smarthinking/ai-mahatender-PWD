import { FileCheck2, ServerCog, UserCheck } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { ShieldMark } from "@/components/home/shield-mark";
import { s } from "@/components/home/styles";
import { LoginForm } from "@/components/login-form";
import { Emblem } from "@/components/portal/emblem";
import { GovStrip } from "@/components/portal/gov-strip";
import { Skeleton } from "@/components/ui/skeleton";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { cn } from "@/lib/utils";

export async function generateMetadata() {
  return { title: (await getDictionary()).auth.title };
}

/**
 * Officer sign-in, in the look of the front page: one frosted panel with the form on the left
 * and what the system is on a navy side (below the form on phones), then the legal notice.
 */
export default async function LoginPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const a = dict.auth;
  const p = dict.portal;
  const about = [
    { Icon: FileCheck2, text: a.about1 },
    { Icon: UserCheck, text: a.about2 },
    { Icon: ServerCog, text: a.about3 },
  ];

  return (
    <div className={cn(s.page, "flex flex-col")}>
      <GovStrip dict={dict} locale={locale} path="/login" withDepartment />
      <header className="px-3 pt-3 sm:px-6">
        <div className={cn(s.glass, s.nav, "mx-auto flex max-w-5xl items-center gap-3 py-2.5 pr-4 pl-3 sm:pl-4")}>
          <Link href={`/${locale}`} className="flex shrink-0 items-center gap-2.5 rounded-xl">
            <Emblem alt={dict.app.emblem} className="size-11" />
            <span className="text-lg font-extrabold tracking-tight whitespace-nowrap sm:text-xl">{dict.app.name}</span>
          </Link>
          <Link href={`/${locale}`} className={cn(s.navLink, "ml-auto")}>
            {p.nav.home}
          </Link>
        </div>
      </header>

      <main id="main" className="flex flex-1 flex-col items-center justify-center gap-5 px-3 py-8 sm:px-6 sm:py-12">
        <div className={cn(s.glass, "grid w-full max-w-5xl overflow-hidden rounded-[2rem] p-2 lg:grid-cols-[1fr_0.95fr]")}>
          <section className="px-4 py-7 sm:px-10 sm:py-10">
            <h1 className="text-[2rem] leading-tight font-extrabold tracking-tight">{a.title}</h1>
            <p className="mt-2 text-[0.9375rem] leading-relaxed text-muted-foreground">{a.subtitle}</p>
            <div className="mt-7">
              {/* The form reads the address (?next=, ?for=), which needs a Suspense boundary */}
              <Suspense fallback={<Skeleton className="h-64 w-full rounded-xl" />}>
                <LoginForm
                  locale={locale}
                  labels={{
                    email: a.email,
                    emailHint: a.emailHint,
                    password: a.password,
                    show: a.show,
                    hide: a.hide,
                    submit: a.submit,
                    signingIn: a.signingIn,
                    remember: a.remember,
                    errors: a.errors,
                  }}
                />
              </Suspense>
            </div>
            <p className="mt-6 text-sm leading-relaxed text-muted-foreground">{a.forgot}</p>
          </section>

          <aside className="relative flex flex-col overflow-hidden rounded-[1.6rem] bg-[linear-gradient(160deg,#2c4c78_0%,#1f3a5f_50%,#13243d_100%)] p-7 text-white shadow-[inset_0_1px_0_rgb(255_255_255/14%)] sm:p-10">
            <div
              aria-hidden
              className="pointer-events-none absolute inset-0 bg-[radial-gradient(rgb(255_255_255/10%)_1px,transparent_1.4px)] [background-size:22px_22px] [mask-image:radial-gradient(ellipse_80%_70%_at_70%_20%,black,transparent_75%)]"
            />
            <div aria-hidden className="pointer-events-none absolute -right-16 -bottom-24 size-72 rounded-full bg-[#c19a45]/15 blur-3xl" />
            <ShieldMark id="login" className="relative h-24 w-[5.3rem] drop-shadow-[0_18px_22px_rgb(15_23_42/40%)]" />
            <p className="relative mt-6 text-2xl leading-snug font-extrabold tracking-tight">{dict.app.tagline}</p>
            <h2 className="sr-only">{a.about}</h2>
            <p className="relative mt-3 text-sm leading-relaxed text-white/80">{a.aboutText}</p>
            <ul className="relative mt-6 space-y-3.5">
              {about.map(({ Icon, text }) => (
                <li key={text} className="flex items-center gap-3 text-[0.9375rem] leading-snug font-medium text-white/90">
                  <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-white/10 shadow-[inset_0_0_0_1px_rgb(255_255_255/18%)]">
                    <Icon className="size-[1.125rem]" aria-hidden />
                  </span>
                  {text}
                </li>
              ))}
            </ul>
            <p className="relative mt-auto pt-8 text-sm font-semibold text-white/75">{dict.app.footer}</p>
          </aside>
        </div>

        <p className="w-full max-w-5xl rounded-2xl border border-[#ebcb8b] bg-[#fff8ea] px-5 py-3.5 text-[0.8125rem] leading-relaxed text-[#5e3c00]">
          <b>{a.notice}</b> {a.noticeText}
        </p>
      </main>

      <footer className="flex flex-wrap gap-4 px-6 py-3.5 text-[0.75rem] text-muted-foreground">
        <span>{p.footer.copyright}</span>
        <span className="ml-auto flex flex-wrap gap-4 text-foreground underline">
          <Link href={`/${locale}/officer/help`}>{p.footer.helpLink}</Link>
          {/* Texts that the department has not given yet */}
          <span>{p.footer.accessibilityLink}</span>
          <span>{p.footer.privacy}</span>
          <span>{p.footer.terms}</span>
        </span>
      </footer>
    </div>
  );
}
