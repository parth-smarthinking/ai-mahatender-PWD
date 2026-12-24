import { AlertTriangle, CalendarClock, FileText, ScanLine } from "lucide-react";

import { PageHeader } from "@/components/page-header";
import { Pill, QualityBadge, type Tone } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { UploadButton } from "@/components/upload-button";
import { DEMO_TODAY } from "@/dummy-data";
import { getDictionary, getLocale } from "@/i18n/dictionaries";
import { getVaultDocuments } from "@/lib/data";
import { fill, formatDate, tr } from "@/lib/format";

export async function generateMetadata() {
  return { title: (await getDictionary()).bidderDocs.title };
}

type ExpiryState = "valid" | "expiring" | "expired";

function expiryState(validUntil: string | undefined): ExpiryState {
  if (!validUntil) return "valid";
  if (validUntil < DEMO_TODAY) return "expired";
  const days = (Date.parse(validUntil) - Date.parse(DEMO_TODAY)) / 864e5;
  return days <= 60 ? "expiring" : "valid";
}

const expiryTone: Record<ExpiryState, Tone> = { valid: "success", expiring: "warning", expired: "danger" };

export default async function DocumentsPage() {
  const [dict, locale, docs] = await Promise.all([getDictionary(), getLocale(), getVaultDocuments()]);
  const d = dict.bidderDocs;
  const rows = docs.map((doc) => ({ ...doc, state: expiryState(doc.validUntil) }));
  const expiring = rows.filter((r) => r.state !== "valid").length;
  const unreadable = rows.filter((r) => r.quality === "blurry").length;

  return (
    <>
      <PageHeader title={d.title} description={d.subtitle} actions={<UploadButton label={d.upload} addedLabel={dict.bidderCheck.added} />} />

      <div className="mb-6 space-y-3">
        {expiring > 0 && (
          <p className="flex items-center gap-3 rounded-2xl bg-warning-soft p-4 text-[15px] text-warning">
            <CalendarClock className="size-5 shrink-0" aria-hidden />
            {fill(d.expiringAlert, { n: expiring })}
          </p>
        )}
        {unreadable > 0 && (
          <p className="flex items-center gap-3 rounded-2xl bg-danger-soft p-4 text-[15px] text-danger">
            <ScanLine className="size-5 shrink-0" aria-hidden />
            {fill(d.qualityAlert, { n: unreadable })}
          </p>
        )}
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {rows.map((doc) => (
          <Card key={doc.id} className="gap-4 py-5">
            <CardContent className="space-y-4 px-5">
              <div className="flex items-start gap-3">
                <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-secondary text-primary">
                  <FileText className="size-5" aria-hidden />
                </span>
                <div className="min-w-0">
                  <p className="leading-snug font-semibold">{tr(doc.title, locale)}</p>
                  <p className="truncate font-mono text-xs text-muted-foreground">{doc.fileName}</p>
                  <p className="text-xs text-muted-foreground">{fill(d.uploaded, { date: formatDate(doc.uploaded, locale) })}</p>
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-4">
                <span className="text-sm">
                  <span className="text-muted-foreground">{d.validUntil}: </span>
                  <b>{doc.validUntil ? formatDate(doc.validUntil, locale) : d.noExpiry}</b>
                </span>
                <div className="flex flex-wrap gap-2">
                  {doc.quality !== "clear" && <QualityBadge quality={doc.quality} label={dict.docQuality[doc.quality]} />}
                  <Pill
                    tone={expiryTone[doc.state]}
                    Icon={doc.state === "valid" ? undefined : AlertTriangle}
                    label={d.state[doc.state]}
                  />
                </div>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </>
  );
}
