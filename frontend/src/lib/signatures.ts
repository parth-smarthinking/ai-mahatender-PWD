/** Shapes of the signatures API, used on the server and in the browser. */

export type SignatureStatus = "review" | "approved" | "matched" | "rejected" | "not_signature";
export type SignerSide = "bidder" | "department" | "other";

export interface Signature {
  id: string;
  document_id: string;
  page: number;
  box: [number, number, number, number]; // left, top, right, bottom: shares (0-1) of the page
  label: string; // the word next to it: "Director"
  side: SignerSide;
  status: SignatureStatus;
  by_officer: boolean; // decided by an officer, not because it looks like another one
  decided_at: string | null;
  decided_by: string | null; // the name of the officer who decided it
  like: { id: string; page: number; status: SignatureStatus; alike: number } | null; // the decided one it looks like
  would_pass: number; // how many others pass if this one is approved
  similar: { id: string; page: number; alike: number }[]; // others in review that look like it
}

export interface SignatureList {
  state: "none" | "running" | "failed" | "done"; // of the search
  percent: number;
  signatures: Signature[];
}

export const toReview = (list: SignatureList | null) => list?.signatures.filter((s) => s.status === "review").length ?? 0;
