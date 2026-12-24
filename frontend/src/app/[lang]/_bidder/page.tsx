import { ArrowRight, FileSearch, Info, Search, ShieldCheck, Upload, Wrench } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getMyCompany } from "@/lib/bidder-api";

export async function generateMetadata() {
  return { title: (await getDictionary()).welcome.bidder.title };
}

export default async function BidderHome() {
  const [dict, locale, company] = await Promise.all([getDictionary(), getLocale(), getMyCompany()]);
  const b = dict.bidder;
  const base = `/${locale}/bidder`;

  const actions = [
    { Icon: FileSearch, href: `${base}/check`, ...b.check, primary: true },
    { Icon: Search, href: `${base}/tenders`, ...b.find, primary: false },
  ];
  const steps = [
    { Icon: Upload, text: b.steps.s1 },
    { Icon: ShieldCheck, text: b.steps.s2 },
    { Icon: Wrench, text: b.steps.s3 },
  ];

  return (
    <div className="space-y-10">
      <div className="rounded-3xl bg-gradient-to-br from-primary to-[oklch(0.38_0.15_272)] p-8 text-primary-foreground shadow-md sm:p-10">
        <p className="text-sm font-medium opacity-85">
          {company ? `${b.greeting}, ${company.name}` : b.greeting} 🙏
        </p>
        <h1 className="mt-2 max-w-2xl text-3xl font-bold tracking-tight text-balance sm:text-4xl">{b.title}</h1>
        <p className="mt-3 max-w-2xl text-lg opacity-90">{b.subtitle}</p>
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        {actions.map(({ Icon, href, title, desc, cta, primary }) => (
          <Card key={title} className="gap-0 py-6">
            <CardContent className="flex h-full flex-col px-6">
              <span className="mb-5 grid size-12 place-items-center rounded-xl bg-secondary text-primary">
                <Icon className="size-6" aria-hidden />
              </span>
              <h2 className="text-xl font-semibold">{title}</h2>
              <p className="mt-2 mb-6 text-[15px] text-muted-foreground">{desc}</p>
              <Button asChild size="lg" variant={primary ? "default" : "outline"} className="mt-auto w-full">
                <Link href={href}>
                  {cta}
                  <ArrowRight className="size-5" aria-hidden />
                </Link>
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>

      <section>
        <h2 className="mb-5 text-xl font-semibold">{b.steps.title}</h2>
        <ol className="grid gap-4 sm:grid-cols-3">
          {steps.map(({ Icon, text }, i) => (
            <li key={text} className="flex items-start gap-4 rounded-2xl border bg-card p-5">
              <span className="grid size-10 shrink-0 place-items-center rounded-full bg-primary text-base font-bold text-primary-foreground">
                {i + 1}
              </span>
              <div className="pt-1.5">
                <Icon className="mb-2 size-5 text-muted-foreground" aria-hidden />
                <p className="text-[15px] font-medium">{text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <p className="flex items-start gap-3 rounded-2xl bg-info-soft p-5 text-[15px] text-info">
        <Info className="mt-0.5 size-5 shrink-0" aria-hidden />
        {b.reminder}
      </p>
    </div>
  );
}
