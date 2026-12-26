import Link from "next/link";
import { Suspense } from "react";

import { LoginForm } from "@/components/login-form";
import { Emblem } from "@/components/portal/emblem";
import { GovStrip } from "@/components/portal/gov-strip";
import { Skeleton } from "@/components/ui/skeleton";
import { getDictionary, getLocale } from "@/i18n/dictionaries";

export async function generateMetadata() {
  return { title: (await getDictionary()).auth.title };
}

/** Officer sign-in: the form, and beside it what the system is and the legal notice. */
export default async function LoginPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const a = dict.auth;
  const p = dict.portal;

  return (
    <div className="rg-page flex min-h-svh flex-col">
      <GovStrip dict={dict} locale={locale} path="/login" />
      <div className="flex items-center gap-3.5 border-b bg-card px-6 py-3.5">
        <Link href={`/${locale}`} aria-label={p.nav.home}>
          <Emblem alt={dict.app.emblem} className="size-14" />
        </Link>
        <div className="flex flex-col leading-[1.3]">
          <span className="text-[0.8125rem] text-muted-foreground">{p.department}</span>
          <span className="text-[1.25rem] font-bold max-sm:text-[1rem]">
            {dict.app.name} — {p.system}
          </span>
        </div>
      </div>

      <main id="main" className="flex flex-1 flex-wrap items-start justify-center gap-8 px-6 py-12 max-sm:px-4 max-sm:py-6">
        <div className="flex flex-[0_1_27.5rem] flex-col gap-[1.125rem] rounded-[0.375rem] border border-t-4 border-t-primary bg-card p-8 max-sm:p-5">
          <div>
            <h1 className="text-[1.75rem] font-extrabold">{a.title}</h1>
            <p className="mt-1.5 text-[0.8125rem] text-muted-foreground">{a.subtitle}</p>
          </div>
          {/* The form reads the address (?next=, ?for=), which needs a Suspense boundary */}
          <Suspense fallback={<Skeleton className="h-64 w-full rounded-[0.375rem]" />}>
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
          <p className="text-[0.75rem] text-muted-foreground">{a.forgot}</p>
        </div>

        <aside className="flex flex-[0_1_27.5rem] flex-col gap-4">
          <section className="flex flex-col gap-3 rounded-[0.375rem] border bg-card p-[1.375rem]">
            <h2 className="text-[0.875rem] font-bold tracking-[0.05em] text-accent-foreground uppercase">{a.about}</h2>
            <p className="text-[0.8125rem] leading-[1.6] text-[#3a3935]">{a.aboutText}</p>
            <ul className="list-disc pl-[1.125rem] text-[0.8125rem] leading-[1.8] text-[#3a3935]">
              <li>{a.about1}</li>
              <li>{a.about2}</li>
              <li>{a.about3}</li>
            </ul>
          </section>
          <section className="rounded-[0.375rem] border border-[#ebcb8b] bg-[#fff8ea] px-[1.125rem] py-4 text-[0.75rem] leading-[1.6] text-[#5e3c00]">
            <b>{a.notice}</b> {a.noticeText}
          </section>
        </aside>
      </main>

      <footer className="flex flex-wrap gap-4 border-t px-6 py-3.5 text-[0.75rem] text-muted-foreground">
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
