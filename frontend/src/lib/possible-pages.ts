import type { ApiDocument } from "./tenders-api";

/*
  Where in the bidder's file might the paper for a requirement be? Found from the list of
  documents in the file (made when it was uploaded), so it needs no AI. Only a place to look:
  it proves nothing.
*/

// requirement wording -> document types, and words in the name of a document
const HINTS: { asks: RegExp; types: string[]; named?: RegExp }[] = [
  { asks: /affidavit/i, types: ["document_affidavit"], named: /affidavit|शपथ|प्रतिज्ञापत्र/i },
  {
    asks: /partnership|proprietor|memorandum|power of attorney|article of association/i,
    types: ["firm_constitution"],
    named: /power of attorney|memorandum|articles? of association|partnership/i,
  },
  {
    asks: /turnover|balance sheet|income tax|profit/i,
    types: ["turnover_ca_certificate"],
    named: /turnover|balance sheet|income tax|forming part of the accounts|profit/i,
  },
  { asks: /machiner|equipment/i, types: [], named: /machiner|equipment|statement no\.? ?iii/i },
  { asks: /\btools?\b/i, types: [], named: /\btools?\b/i },
  { asks: /apprentice/i, types: [], named: /apprentice/i },
  { asks: /integrity pact/i, types: [], named: /integrity/i },
  { asks: /bar chart/i, types: [], named: /bar chart|programme of work/i },
  { asks: /\bVAT\b|\bTIN\b/, types: [], named: /\bVAT\b|\bTIN\b|sales tax/i },
  { asks: /bank account|IFSC/i, types: [], named: /\bbank account|IFSC|cancelled cheque|agency details/i },
  { asks: /site visit|visited the site/i, types: ["site_visit_report"], named: /site visit/i },
  {
    asks: /technical (?:personnel|staff)|engineer|manpower/i,
    types: ["technical_personnel", "supervisor_competency_certificate"],
    named: /technical staff|engineering|diploma|supervisor/i,
  },
  { asks: /black.?list|banned/i, types: ["non_blacklisting"], named: /black.?list/i },
  { asks: /works? (?:tendered|in hand)|statement no\.? ?i\b/i, types: ["works_in_hand"], named: /works? order|in hand/i },
  { asks: /EMD|earnest/i, types: ["emd_receipt", "emd_exemption"], named: /earnest|bank guarantee/i },
  { asks: /tender fee/i, types: ["tender_fee_receipt"], named: /tender fee/i },
  { asks: /bid capacity/i, types: ["bid_capacity_statement"], named: /bid capacity/i },
];

const MOST = 12;

export interface PossiblePage {
  document_id: string; // the uploaded file
  filename: string;
  from: number;
  to: number;
}

export function possiblePages(requirement: string, documents: ApiDocument[]): PossiblePage[] {
  const hints = HINTS.filter((hint) => hint.asks.test(requirement));
  const pages: PossiblePage[] = [];
  for (const doc of documents) {
    if (doc.doc_type === "merged_file") continue; // the documents in it are listed themselves
    const upload = documents.find((d) => d.id === doc.part_of) ?? doc;
    const from = doc.page_from ?? 1;
    const name = upload.quality.found_parts?.find((p) => p.page_from === from)?.title ?? doc.original_filename;
    if (hints.some((h) => h.types.includes(doc.doc_type ?? "") || h.named?.test(name))) {
      pages.push({ document_id: upload.id, filename: upload.original_filename, from, to: doc.page_to ?? from });
    }
  }
  return pages.sort((a, b) => a.document_id.localeCompare(b.document_id) || a.from - b.from).slice(0, MOST);
}
