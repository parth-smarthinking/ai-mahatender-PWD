/*
  The demo bidder: "Shree Sai Electric Contractors" (B4 in the main tender).
  Chosen because its documents include the blurry certificate, so the pre-submission
  check has something real to catch.
*/

import type { DocType, Localized, WorkType } from "./types";

export interface PastWork {
  name: string;
  workType: WorkType;
  value: number;
  completed: string;
}

export interface BidderProfile {
  name: string;
  pan: string;
  city: string;
  registrationClass: string;
  licenceValidUpto: string;
  turnover: { fy: string; amount: number }[];
  commitments: number;
  works: PastWork[];
}

export const bidderProfile: BidderProfile = {
  name: "Shree Sai Electric Contractors",
  pan: "ZZZFS0004D",
  city: "Jalgaon",
  registrationClass: "A",
  licenceValidUpto: "2029-01-31",
  turnover: [
    { fy: "2023-24", amount: 8000000 },
    { fy: "2024-25", amount: 8800000 },
    { fy: "2025-26", amount: 9600000 },
  ],
  commitments: 4000000,
  works: [
    { name: "Internal electrification of Government Polytechnic building, Jalgaon", workType: "building_electrification", value: 6100000, completed: "2024-07-10" },
    { name: "Street lighting, Pachora Municipal Council", workType: "street_lighting", value: 2800000, completed: "2025-02-14" },
    { name: "Electrical maintenance, Collector office, Jalgaon (2 years)", workType: "maintenance", value: 1400000, completed: "2025-09-30" },
  ],
};

export interface VaultDocument {
  id: string;
  title: Localized;
  docType: DocType;
  fileName: string;
  uploaded: string;
  validUntil?: string; // no date = does not expire
  quality: "clear" | "scanned" | "blurry";
}

export const vaultDocuments: VaultDocument[] = [
  { id: "V1", docType: "electrical_contractor_licence", title: { en: "Electrical Contractor Licence", mr: "विद्युत कंत्राटदार परवाना" }, fileName: "electrical_licence.pdf", uploaded: "2026-10-02", validUntil: "2029-01-31", quality: "clear" },
  { id: "V2", docType: "pwd_registration_certificate", title: { en: "PWD registration (Electrical, Class A)", mr: "सा. बां. नोंदणी (विद्युत, वर्ग A)" }, fileName: "pwd_registration.pdf", uploaded: "2026-10-02", validUntil: "2027-06-30", quality: "clear" },
  { id: "V3", docType: "supervisor_competency_certificate", title: { en: "Supervisor certificate (Prakash S. More)", mr: "पर्यवेक्षक प्रमाणपत्र (प्रकाश स. मोरे)" }, fileName: "supervisor_certificate.pdf", uploaded: "2026-10-02", validUntil: "2026-12-31", quality: "clear" },
  { id: "V4", docType: "gst_registration_certificate", title: { en: "GST registration certificate", mr: "GST नोंदणी प्रमाणपत्र" }, fileName: "gst_certificate.pdf", uploaded: "2026-10-02", quality: "clear" },
  { id: "V5", docType: "pan_details", title: { en: "PAN", mr: "PAN" }, fileName: "pan.pdf", uploaded: "2026-10-02", quality: "clear" },
  { id: "V6", docType: "turnover_ca_certificate", title: { en: "CA turnover certificate 2023-26", mr: "CA उलाढाल प्रमाणपत्र 2023-26" }, fileName: "turnover_ca_certificate.pdf", uploaded: "2026-10-20", quality: "clear" },
  { id: "V7", docType: "work_completion_certificate", title: { en: "Completion certificate: Govt. Polytechnic, Jalgaon", mr: "पूर्णत्व प्रमाणपत्र: शासकीय तंत्रनिकेतन, जळगाव" }, fileName: "completion_polytechnic_jalgaon.pdf", uploaded: "2026-10-21", quality: "blurry" },
  { id: "V8", docType: "work_completion_certificate", title: { en: "Completion certificate: Street lighting, Pachora", mr: "पूर्णत्व प्रमाणपत्र: पथदिवे, पाचोरा" }, fileName: "completion_pachora_lighting.pdf", uploaded: "2026-10-21", quality: "scanned" },
  { id: "V9", docType: "bid_capacity_statement", title: { en: "Bid capacity statement", mr: "बोली क्षमता विवरणपत्र" }, fileName: "bid_capacity_statement.pdf", uploaded: "2026-11-30", quality: "clear" },
];

/** "Today" for the demo, so expiry warnings stay the same whenever you open the app. */
export const DEMO_TODAY = "2026-12-01";

export type CheckLevel = "ok" | "warning" | "problem";

export interface PrecheckFinding {
  documentId: string;
  level: CheckLevel;
  message: Localized;
  fix?: Localized;
}

/** What the pre-submission check finds in the demo bidder's vault. */
export const precheckFindings: PrecheckFinding[] = [
  { documentId: "V1", level: "ok", message: { en: "Readable. Valid until 31/01/2029.", mr: "वाचनीय. 31/01/2029 पर्यंत वैध." } },
  { documentId: "V2", level: "ok", message: { en: "Electrical category, Class A. Valid until 30/06/2027.", mr: "विद्युत वर्गवारी, वर्ग A. 30/06/2027 पर्यंत वैध." } },
  {
    documentId: "V3", level: "warning",
    message: { en: "Expires on 31/12/2026, soon after the bid end dates of most open tenders.", mr: "31/12/2026 रोजी मुदत संपते, बहुतेक खुल्या निविदांच्या अंतिम तारखेनंतर लगेच." },
    fix: { en: "Renew it now so it stays valid during evaluation.", mr: "मूल्यांकनादरम्यान वैध राहण्यासाठी आताच नूतनीकरण करा." },
  },
  { documentId: "V4", level: "ok", message: { en: "GSTIN matches your PAN.", mr: "GSTIN तुमच्या PAN शी जुळतो." } },
  { documentId: "V5", level: "ok", message: { en: "Readable. Name matches.", mr: "वाचनीय. नाव जुळते." } },
  { documentId: "V6", level: "ok", message: { en: "3 years of turnover found, with UDIN.", mr: "3 वर्षांची उलाढाल व UDIN आढळला." } },
  {
    documentId: "V7", level: "problem",
    message: { en: "Too blurry to read. The value and completion date cannot be checked. Officers will have to ask you for a clarification.", mr: "खूप अस्पष्ट आहे. कामाची किंमत व पूर्णत्वाची तारीख तपासता येत नाही. अधिकाऱ्यांना तुमच्याकडून स्पष्टीकरण मागवावे लागेल." },
    fix: { en: "Scan the original again at 300 dpi, flat and in good light, then replace this file.", mr: "मूळ प्रत 300 dpi वर, सपाट ठेवून व चांगल्या प्रकाशात पुन्हा स्कॅन करा आणि ही फाइल बदला." },
  },
  { documentId: "V8", level: "ok", message: { en: "Scanned copy, readable. Value ₹28,00,000, completed 14/02/2025.", mr: "स्कॅन प्रत, वाचनीय. किंमत ₹28,00,000, पूर्ण 14/02/2025." } },
  { documentId: "V9", level: "ok", message: { en: "Signed statement found. Bid capacity ₹2,00,00,000.", mr: "स्वाक्षरीत विवरणपत्र आढळले. बोली क्षमता ₹2,00,00,000." } },
];
