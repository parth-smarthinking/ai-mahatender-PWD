import "server-only";

import { ApiError, apiFetch } from "./api";
import { getToken } from "./auth";
import type { SignatureList } from "./signatures";

/** The signatures found in a bidder's files (backend app/api/routes/signatures.py). */
export async function getSignatures(tenderId: string, bidId: string): Promise<SignatureList | null> {
  try {
    return await apiFetch<SignatureList>(`/tenders/${tenderId}/bids/${bidId}/signatures`, { token: await getToken() });
  } catch (err) {
    // The other steps work without them
    if (err instanceof ApiError && err.status >= 400) return null;
    throw err;
  }
}
