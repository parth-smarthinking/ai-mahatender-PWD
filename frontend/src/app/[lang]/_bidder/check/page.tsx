import { ChevronRight, Lock } from "lucide-react";
import Link from "next/link";

import { IdTag, PageHeader } from "@/components/page-header";
import { FirmForm } from "@/components/precheck/firm-form";
import { StartCheckForm } from "@/components/precheck/start-check-form";
import { Pill, type Tone } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getMyCompany, listPrechecks, listPublishedTenders, type Overall } from "@/lib/bidder-api";
import { fill, formatDate } from "@/lib/format";

export async function generateMetadata() {
  return { title: (await getDictionary()).bidderCheck.title };
}

const tone: Record<Overall, Tone> = { READY: "success", CHECK_NEEDED: "warning", FIX_NEEDED: "danger", STILL_READING: "info" };

/** Start a private pre-submission check, or reopen an earlier one (feature B, live). */
export default async function CheckPage() {
  const [dict, locale, company] = await Promise.all([getDictionary(), getLocale(), getMyCompany()]);
  const p = dict.precheck;

  if (!company) {
    return (
      <>
        <PageHeader title={dict.bidderCheck.title} description={dict.bidderCheck.subtitle} />
        <Card>
          <CardHeader>
            <CardTitle>{p.firm.title}</CardTitle>
            <CardDescription className="text-[15px]">{p.firm.hint}</CardDescription>
          </CardHeader>
          <CardContent>
            <FirmForm locale={locale} labels={p.firm} errors={dict.actionErrors} />
          </CardContent>
        </Card>
      </>
    );
  }

  const [tenders, prechecks] = await Promise.all([listPublishedTenders(), listPrechecks()]);

  return (
    <>
      <PageHeader title={dict.bidderCheck.title} description={dict.bidderCheck.subtitle} />
      <div className="space-y-6">
        <p className="flex items-start gap-3 rounded-2xl bg-muted p-4 text-[15px] text-muted-foreground">
          <Lock className="mt-0.5 size-5 shrink-0" aria-hidden />
          {fill(p.privateFirm, { firm: company.name })}
        </p>

        <Card className="max-w-2xl">
          <CardHeader>
            <CardTitle>{p.newTitle}</CardTitle>
          </CardHeader>
          <CardContent>
            {tenders.length === 0 ? (
              <p className="text-muted-foreground">{p.noTenders}</p>
            ) : (
              <StartCheckForm
                locale={locale}
                tenders={tenders.map((t) => ({ id: t.id, label: `${t.reference_no} · ${t.title}` }))}
                labels={{ tender: p.chooseTender, start: p.start }}
                errors={dict.actionErrors}
              />
            )}
          </CardContent>
        </Card>

        {prechecks.length > 0 && (
          <section className="space-y-3">
            <h2 className="text-xl font-semibold">{p.earlier}</h2>
            <ul className="space-y-3">
              {prechecks.map((pc) => (
                <li key={pc.id}>
                  <Link
                    href={`/${locale}/bidder/check/${pc.id}`}
                    className="group flex items-center gap-4 rounded-2xl border bg-card p-5 shadow-xs transition-shadow hover:shadow-md"
                  >
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <IdTag>{pc.tender_reference}</IdTag>
                        {pc.result.overall ? (
                          <Pill tone={tone[pc.result.overall]} label={p.overall[pc.result.overall]} />
                        ) : (
                          <Pill tone="neutral" label={p.notRunShort} />
                        )}
                      </div>
                      <p className="text-sm text-muted-foreground">
                        {fill(p.filesCount, { n: pc.files.length })}
                        {pc.checked_at && ` · ${fill(p.checkedOn, { date: formatDate(pc.checked_at.slice(0, 10), locale) })}`}
                      </p>
                    </div>
                    <ChevronRight className="size-5 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </>
  );
}
