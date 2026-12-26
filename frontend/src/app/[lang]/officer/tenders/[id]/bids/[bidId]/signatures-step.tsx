import Link from "next/link";

import { RefreshWhile } from "@/components/bid/refresh-while";
import { SignatureBoard } from "@/components/verification/signature-board";
import type { Dictionary } from "@/i18n/dictionaries";
import type { SignatureList } from "@/lib/signatures";
import type { ApiDocument } from "@/lib/tenders-api";

/** Step 3: every signature in the bidder's files, for the officer to approve. */
export function SignaturesStep({
  dict,
  fields,
  list,
  documents,
  canDecide,
  resultsHref,
}: {
  dict: Dictionary;
  fields: { locale: string; tender_id: string; bid_id: string };
  list: SignatureList;
  documents: ApiDocument[];
  canDecide: boolean;
  resultsHref?: string; // none: not verified yet
}) {
  const t = dict.bidPage.signatures;
  const typeName = (type: string | null) => (type && dict.docTypes[type as keyof typeof dict.docTypes]) || null;
  /** The paper a page belongs to: a document inside a merged file, or the file itself. */
  const paperOf = (id: string, page: number) => {
    const part = documents.find((d) => d.part_of === id && (d.page_from ?? 1) <= page && page <= (d.page_to ?? 1));
    const file = documents.find((d) => d.id === id);
    return typeName((part ?? file)?.doc_type ?? null) ?? file?.original_filename ?? "";
  };
  return (
    <div className="bd bd-page">
      <RefreshWhile running={list.state === "running"} />
      <SignatureBoard list={list} fields={fields} canDecide={canDecide} texts={t} words={dict.flow.signatures} errors={dict.actionErrors}
        files={documents.filter((d) => !d.part_of).length}
        papers={Object.fromEntries(list.signatures.map((s) => [s.id, paperOf(s.document_id, s.page)]))} />
      <p className="bd-note">{t.note}</p>
      <div className="flex justify-end">
        {resultsHref ? (
          <Link href={resultsHref} className="rg-btn bd-wide">{t.toResults} <span aria-hidden>›</span></Link>
        ) : (
          <button type="button" disabled title={dict.bidPage.header.verifyFirst} className="rg-btn bd-wide">{t.toResults} <span aria-hidden>›</span></button>
        )}
      </div>
    </div>
  );
}
