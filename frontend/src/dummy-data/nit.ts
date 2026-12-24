// Data for the NIT drafting assistant: default rules and example clauses to check.

import type { Localized } from "./types";

/** Default PWD Electrical rules (see domain/criteria_template_pwd_electrical.yaml). */
export const nitDefaults = {
  emdPercent: 1,
  turnoverPercent: 50,
  oneWorkPercent: 40,
  twoWorksPercent: 30,
  threeWorksPercent: 20,
  lookbackYears: 5,
  bidCapacityMultiplier: 2.5,
};

export type ClauseVerdict = "ok" | "review" | "restrictive";

export interface ExampleClause {
  id: string;
  text: string;
  verdict: ClauseVerdict;
  explanation: Localized;
}

/** Clauses an officer might paste in; the AI explains which ones may cause trouble. */
export const exampleClauses: ExampleClause[] = [
  {
    id: "K1",
    text: "The bidder shall hold a valid Electrical Contractor Licence issued by the Industries, Energy & Labour Department, Government of Maharashtra.",
    verdict: "ok",
    explanation: { en: "Standard licence requirement.", mr: "प्रमाणित परवाना अट." },
  },
  {
    id: "K2",
    text: "Only bidders who have completed works for PWD Electrical Division, Nashik shall be eligible.",
    verdict: "restrictive",
    explanation: {
      en: "Limits competition to past contractors of one division. Accept similar works from any government department instead.",
      mr: "एकाच विभागाच्या जुन्या कंत्राटदारांपुरती स्पर्धा मर्यादित होते. त्याऐवजी कोणत्याही शासकीय विभागाची समान कामे ग्राह्य धरा.",
    },
  },
  {
    id: "K3",
    text: "LED fittings shall be of make 'Brand X' only.",
    verdict: "restrictive",
    explanation: {
      en: "A single brand restricts competition. List at least three approved makes or write 'or equivalent'.",
      mr: "एकच ब्रँड स्पर्धा मर्यादित करतो. किमान तीन मान्य ब्रँड द्या किंवा 'किंवा समतुल्य' लिहा.",
    },
  },
  {
    id: "K4",
    text: "Average annual turnover of the last three years shall be at least 150% of the estimated cost.",
    verdict: "review",
    explanation: {
      en: "Higher than the usual 50% for PWD Electrical works. Check the government order you rely on.",
      mr: "सा. बां. विद्युत कामांसाठी नेहमीच्या 50% पेक्षा जास्त. आधारभूत शासन निर्णय तपासा.",
    },
  },
  {
    id: "K5",
    text: "The tender-inviting authority may seek clarification on documents already uploaded.",
    verdict: "ok",
    explanation: { en: "Standard and fair: allows clarification without new documents.", mr: "प्रमाणित व न्याय्य: नवीन कागदपत्रांशिवाय स्पष्टीकरणाची मुभा." },
  },
];
