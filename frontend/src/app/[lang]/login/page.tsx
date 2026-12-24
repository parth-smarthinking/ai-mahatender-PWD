import { FileCheck2, ServerCog, UserCheck } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { LanguageSwitcher } from "@/components/language-switcher";
import { LoginForm } from "@/components/login-form";
import { Logo } from "@/components/logo";
import { ShieldMark } from "@/components/shield-mark";
import { Skeleton } from "@/components/ui/skeleton";
import { getDictionary, getLocale } from "@/i18n/dictionaries";

export async function generateMetadata() {
  return { title: (await getDictionary()).auth.title };
}

// Sign-in: one frosted panel, the form on the left and a royal-blue side with the
// portal's promises on the right (on phones the blue side is hidden).
export default async function LoginPage() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const a = dict.auth;
  const w = dict.welcome;
  const trust = [
    { Icon: FileCheck2, text: w.trust1 },
    { Icon: UserCheck, text: w.trust2 },
    { Icon: ServerCog, text: w.trust3 },
  ];

  return (
    <div className="flex min-h-svh flex-col">
      <header className="px-3 pt-3 sm:px-6">
        <div className="glass mx-auto flex max-w-6xl items-center justify-between rounded-[22px] py-2.5 pr-3 pl-4">
          <Link href={`/${locale}`}>
            <Logo name={dict.app.name} id="login-bar" />
          </Link>
          <LanguageSwitcher current={locale} label={dict.language.label} />
        </div>
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-10 sm:py-16">
        <div className="glass grid w-full max-w-5xl overflow-hidden rounded-[2rem] p-2 lg:grid-cols-[1fr_0.95fr]">
          {/* The form */}
          <section className="px-6 py-8 sm:px-10 sm:py-12">
            <h1 className="text-[2rem] leading-tight font-extrabold tracking-tight">{a.title}</h1>
            <p className="mt-2 text-[15px] text-muted-foreground">{a.subtitle}</p>
            <div className="mt-8">
              {/* The form reads ?next= from the URL, which needs a Suspense boundary */}
              <Suspense fallback={<Skeleton className="h-64 w-full rounded-xl" />}>
                <LoginForm
                  locale={locale}
                  labels={{
                    email: a.email,
                    password: a.password,
                    showPassword: a.showPassword,
                    hidePassword: a.hidePassword,
                    submit: a.submit,
                    signingIn: a.signingIn,
                    remember: a.remember,
                    rememberHint: a.rememberHint,
                    errors: a.errors,
                  }}
                />
              </Suspense>
            </div>
            <p className="mt-6 text-sm text-muted-foreground">{a.noAccount}</p>
          </section>

          {/* The promise side */}
          <aside className="relative hidden overflow-hidden rounded-[1.6rem] bg-[linear-gradient(160deg,#24426b_0%,#1a3152_55%,#121f33_100%)] p-10 text-white shadow-[inset_0_1px_0_rgb(255_255_255/14%)] lg:flex lg:flex-col">
            <div
              aria-hidden
              className="pointer-events-none absolute inset-0 bg-[radial-gradient(rgb(255_255_255/10%)_1px,transparent_1.4px)] [background-size:22px_22px] [mask-image:radial-gradient(ellipse_80%_70%_at_70%_20%,black,transparent_75%)]"
            />
            <div aria-hidden className="pointer-events-none absolute -right-16 -bottom-24 size-72 rounded-full bg-[#c19a45]/15 blur-3xl" />
            <ShieldMark id="login-hero" className="relative h-28 w-24 drop-shadow-[0_18px_22px_rgb(15_23_42/40%)]" />
            <p className="relative mt-8 text-2xl leading-snug font-extrabold tracking-tight">{dict.app.tagline}</p>
            <ul className="relative mt-8 space-y-4">
              {trust.map(({ Icon, text }) => (
                <li key={text} className="flex items-start gap-3 text-[15px] leading-snug font-medium text-white/90">
                  <span className="clay-icon size-9">
                    <Icon className="size-[18px]" aria-hidden />
                  </span>
                  <span className="pt-1.5">{text}</span>
                </li>
              ))}
            </ul>
            <p className="relative mt-auto pt-10 text-sm font-semibold text-white/75">{dict.app.footer}</p>
          </aside>
        </div>
      </main>
    </div>
  );
}
