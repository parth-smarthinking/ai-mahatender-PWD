import "server-only";

/*
  Tenders come from the backend: lib/tenders-api.ts. Price Evaluation and Reports have their own
  readers (features/pricing/server, features/reports/server). Only the bidder's document vault
  and the old help desk have no backend yet: they are sample data, and officers never see them.
*/

import { helpAnswers, vaultDocuments } from "@/dummy-data";

export { getTenderById as getTender, type TenderView } from "./tenders-api";

export async function getVaultDocuments() {
  return vaultDocuments;
}

export async function getHelpAnswers() {
  return helpAnswers;
}
