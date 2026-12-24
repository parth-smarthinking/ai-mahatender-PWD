import { Sparkles } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { IdTag, PageHeader } from "@/components/page-header";
import { RegionPicker } from "@/components/region-picker";
import { Pill, TenderStatusBadge } from "@/components/status-badge";
import { TenderTabs, type TenderTab } from "@/components/tender-tabs";
import type { Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { getCurrentUser } from "@/lib/auth";
import { fill } from "@/lib/format";
import type { TenderView } from "@/lib/tenders-api";

/**
 * The same top part on every tender tab: back link, reference, status, title, tabs.
 * A tender made with Create tender also says which draft version it comes from, links to the
 * draft, and says whether that version is approved yet (until then its files are previews).
 */
export async function TenderHeader({
  tender,
  locale,
  active,
  labels,
  description,
  actions,
  showEvaluation = true,
}: {
  tender: TenderView;
  locale: Locale;
  active: TenderTab;
  labels: { back: string; status: string; tabs: Record<TenderTab | "documents", string> };
  description?: ReactNode;
  actions?: ReactNode;
  showEvaluation?: boolean;
}) {
  const [dict, user] = await Promise.all([getDictionary(), getCurrentUser()]);
  const t = dict.tenders;
  const canEdit = user?.role === "admin" || user?.role === "tender_officer";
  const draft = tender.draft;
  const origin = draft && (
    <span className="mt-2 flex flex-wrap items-center gap-2 text-sm">
      <span>{draft.version ? fill(t.fromDraft, { n: draft.version }) : t.source.generated}</span>
      <Pill tone={draft.approved ? "success" : "warning"} label={draft.approved ? t.approved : t.preview} />
      <Link className="font-semibold text-primary underline" href={`/${locale}/officer/drafts/${draft.id}`}>
        {t.openDraft}
      </Link>
    </span>
  );
  return (
    <>
      <PageHeader
        back={{ href: `/${locale}/officer/tenders`, label: labels.back }}
        eyebrow={
          <>
            <IdTag>{tender.reference}</IdTag>
            <TenderStatusBadge status={tender.status} label={labels.status} />
            {tender.source === "generated" && <Pill tone="info" Icon={Sparkles} label={t.source.generated} />}
            <RegionPicker tenderId={tender.id} region={tender.region} canEdit={canEdit} locale={locale}
              labels={{ region: t.region, notSet: t.regionNotSet, failed: t.regionFailed, names: dict.regions }} />
          </>
        }
        title={tender.title}
        description={
          origin ? (
            <>
              {description}
              {origin}
            </>
          ) : (
            description
          )
        }
        actions={actions}
      />
      <TenderTabs base={`/${locale}/officer/tenders/${tender.id}`} active={active} labels={labels.tabs}
        showEvaluation={showEvaluation} />
    </>
  );
}
