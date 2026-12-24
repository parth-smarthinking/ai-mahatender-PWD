/*
  Tender PWDE-2026-001 in full: criteria, BOQ, five bidders, their documents and the
  AI's evaluation results. Numbers match samples/expected/PWDE-2026-001.expected.yaml.

  The results are BUILT from each bidder's raw facts by small functions below, the same
  way the backend's rule engine will do it, so the reasons always agree with the numbers.
*/

import { overallStatus } from "@/lib/evaluation-rules";

import { tenders } from "./tenders";
import type {
  Bid,
  BidDocument,
  BoqItem,
  Criterion,
  CriterionResult,
  Localized,
  TenderDetail,
} from "./types";

const tender = tenders.find((t) => t.id === "PWDE-2026-001")!;
const COST = tender.estimatedCost;
const BID_END = "2026-12-15";
const FY = ["2023-24", "2024-25", "2025-26"];
const MIN_AVG_TURNOVER = COST * 0.5;
const ONE_WORK_MIN = COST * 0.4;
const TWO_WORKS_MIN = COST * 0.3;
const LOOKBACK_FROM = "2021-12-15";

// ---------------------------------------------------------------- helpers

const rs = (n: number) =>
  `₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.round(n))}`;
/** ISO -> dd/mm/yyyy, the format printed on Indian certificates */
const dmy = (iso: string) => iso.split("-").reverse().join("/");
const L = (en: string, mr: string): Localized => ({ en, mr });

const F = {
  licenceNo: L("Licence No.", "परवाना क्रमांक"),
  holder: L("Name of licensee", "परवानाधारकाचे नाव"),
  validUpto: L("Valid upto", "वैधता"),
  issued: L("Date of issue", "जारी दिनांक"),
  regNo: L("Registration No.", "नोंदणी क्रमांक"),
  category: L("Category", "वर्गवारी"),
  class: L("Class", "वर्ग"),
  certNo: L("Certificate No.", "प्रमाणपत्र क्रमांक"),
  supervisor: L("Supervisor", "पर्यवेक्षक"),
  gstin: L("GSTIN", "GSTIN"),
  legalName: L("Legal name", "कायदेशीर नाव"),
  constitution: L("Constitution", "संस्थेचा प्रकार"),
  pan: L("PAN", "PAN"),
  name: L("Name", "नाव"),
  work: L("Name of work", "कामाचे नाव"),
  client: L("Client", "ग्राहक विभाग"),
  value: L("Value of work completed", "पूर्ण कामाची किंमत"),
  completed: L("Date of completion", "पूर्णत्वाची तारीख"),
  maxTurnover: L("A: Maximum turnover", "A: कमाल उलाढाल"),
  commitments: L("B: Existing commitments", "B: चालू कामांची रक्कम"),
  capacity: L("Bid capacity stated", "नमूद बोली क्षमता"),
};

export const criteria: Criterion[] = [
  {
    code: "C1",
    method: "rule",
    title: L("Electrical Contractor Licence", "विद्युत कंत्राटदार परवाना"),
    requirement: L(
      `Valid licence from the Industries, Energy & Labour Dept. on the bid end date (${dmy(BID_END)}).`,
      `बोली अंतिम तारखेला (${dmy(BID_END)}) उद्योग, ऊर्जा व कामगार विभागाचा वैध परवाना.`,
    ),
  },
  {
    code: "C2",
    method: "rule",
    title: L("PWD registration", "सा. बां. विभाग नोंदणी"),
    requirement: L("Registered with PWD in the Electrical category, Class A.", "सा. बां. विभागाकडे विद्युत वर्गवारीत वर्ग A मध्ये नोंदणी."),
  },
  {
    code: "C3",
    method: "rule",
    title: L("Average turnover", "सरासरी उलाढाल"),
    requirement: L(
      `Average of ${FY.join(", ")} at least 50% of estimated cost: ${rs(MIN_AVG_TURNOVER)}.`,
      `${FY.join(", ")} ची सरासरी अंदाजित किमतीच्या किमान 50%: ${rs(MIN_AVG_TURNOVER)}.`,
    ),
  },
  {
    code: "C4",
    method: "ai",
    title: L("Similar work experience", "समान कामाचा अनुभव"),
    requirement: L(
      `Building electrification since ${dmy(LOOKBACK_FROM)}: one work of ${rs(ONE_WORK_MIN)}, or two of ${rs(TWO_WORKS_MIN)} each.`,
      `${dmy(LOOKBACK_FROM)} नंतर इमारत विद्युतीकरण: ${rs(ONE_WORK_MIN)} चे एक काम, किंवा प्रत्येकी ${rs(TWO_WORKS_MIN)} ची दोन कामे.`,
    ),
  },
  {
    code: "C5",
    method: "rule",
    title: L("Bid capacity", "बोली क्षमता"),
    requirement: L(
      `2.5 × A × N − B must be at least the estimated cost: ${rs(COST)}.`,
      `2.5 × A × N − B ही रक्कम किमान अंदाजित किमतीइतकी: ${rs(COST)}.`,
    ),
  },
  {
    code: "C6",
    method: "rule",
    title: L("GST registration", "GST नोंदणी"),
    requirement: L("Valid GST registration in Maharashtra matching the bidder's PAN.", "निविदाकाराच्या PAN शी जुळणारी महाराष्ट्रातील वैध GST नोंदणी."),
  },
  {
    code: "C7",
    method: "rule",
    title: L("PAN", "PAN"),
    requirement: L("PAN of the bidder.", "निविदाकाराचा PAN."),
  },
  {
    code: "C8",
    method: "rule",
    title: L("Electrical supervisor", "विद्युत पर्यवेक्षक"),
    requirement: L("Employs a supervisor with a valid Certificate of Competency.", "वैध सक्षमता प्रमाणपत्रधारक पर्यवेक्षक नेमलेला असावा."),
  },
];

export const boq: BoqItem[] = [
  { no: 1, description: "3.5C x 300 sq.mm XLPE armoured aluminium LT cable, laid in trench", unit: "m", quantity: 600, estimatedRate: 2950 },
  { no: 2, description: "Light point wiring, 1.5 sq.mm FR copper wire in PVC conduit", unit: "point", quantity: 1800, estimatedRate: 1150 },
  { no: 3, description: "6/16 A power point wiring, 4 sq.mm FR copper wire", unit: "point", quantity: 450, estimatedRate: 1850 },
  { no: 4, description: "36 W LED recessed panel light, supply and fixing", unit: "no", quantity: 1200, estimatedRate: 2400 },
  { no: 5, description: "8-way TPN MCB distribution board with incomer", unit: "no", quantity: 40, estimatedRate: 9800 },
  { no: 6, description: "Main LT panel 800 A with ACB incomer and feeders", unit: "no", quantity: 1, estimatedRate: 950000 },
  { no: 7, description: "250 kVA DG set with acoustic enclosure and AMF panel", unit: "no", quantity: 1, estimatedRate: 2200000 },
  { no: 8, description: "Copper plate earthing with GI pipe and chamber", unit: "set", quantity: 20, estimatedRate: 14500 },
  { no: 9, description: "9 m octagonal pole with 90 W LED street light", unit: "no", quantity: 30, estimatedRate: 38000 },
  { no: 10, description: "1200 mm ceiling fan with regulator, BEE 5 star", unit: "no", quantity: 300, estimatedRate: 3100 },
];

// ---------------------------------------------------------------- raw bidder facts

interface Work {
  name: string;
  client: string;
  value: number;
  completed: string;
}

interface RawBidder {
  code: string;
  bidder: string;
  constitution: string;
  pan: string;
  city: string;
  licenceNo: string;
  licenceValidUpto: string;
  turnover: number[];
  works: Work[];
  commitments: number;
  supervisor: string;
  scanned: string[]; // document ids that are scans
  blurry: string[]; // document ids that are unreadable scans
  quotedRates: number[];
}

const raw: RawBidder[] = [
  {
    code: "B1", bidder: "Suryaprakash Electricals Pvt. Ltd.", constitution: "Private Limited Company",
    pan: "ZZZCS0001A", city: "Nashik", licenceNo: "EC/NSK/2019/1001", licenceValidUpto: "2028-03-31",
    turnover: [10500000, 11800000, 13200000],
    works: [{ name: "Internal and external electrification of District Court building, Dhule", client: "PWD Electrical Division, Dhule", value: 7200000, completed: "2025-03-28" }],
    commitments: 11000000, supervisor: "Ramesh K. Patil", scanned: ["01"], blurry: [],
    quotedRates: [2826, 1102, 1772, 2299, 9388, 910100, 2107600, 13891, 36404, 2970],
  },
  {
    code: "B2", bidder: "Ganesh Power Works", constitution: "Partnership Firm",
    pan: "ZZZFG0002B", city: "Igatpuri", licenceNo: "EC/NSK/2019/1002", licenceValidUpto: "2027-12-31",
    turnover: [5200000, 5800000, 6400000],
    works: [{ name: "Electrification of Gram Panchayat office complex, Igatpuri", client: "Zilla Parishad, Nashik", value: 5500000, completed: "2024-11-15" }],
    commitments: 1000000, supervisor: "Sunil D. Jadhav", scanned: ["04"], blurry: [],
    quotedRates: [2862, 1116, 1794, 2328, 9506, 921500, 2134000, 14065, 36860, 3007],
  },
  {
    code: "B3", bidder: "Vidyut Engineering Services", constitution: "Proprietorship",
    pan: "ZZZFV0003C", city: "Nashik", licenceNo: "EC/NSK/2019/1003", licenceValidUpto: "2026-09-30",
    turnover: [9000000, 9500000, 10000000],
    works: [{ name: "Electrification of Government Medical College library, Nashik", client: "PWD Electrical Division, Nashik", value: 6000000, completed: "2023-06-30" }],
    commitments: 5000000, supervisor: "Anil V. Kulkarni", scanned: [], blurry: [],
    quotedRates: [2773, 1081, 1739, 2256, 9212, 893000, 2068000, 13630, 35720, 2914],
  },
  {
    code: "B4", bidder: "Shree Sai Electric Contractors", constitution: "Proprietorship",
    pan: "ZZZFS0004D", city: "Jalgaon", licenceNo: "EC/NSK/2019/1004", licenceValidUpto: "2029-01-31",
    turnover: [8000000, 8800000, 9600000],
    works: [{ name: "Internal electrification of Government Polytechnic building, Jalgaon", client: "PWD Electrical Division, Jalgaon", value: 6100000, completed: "2024-07-10" }],
    commitments: 4000000, supervisor: "Prakash S. More", scanned: ["07-1"], blurry: ["07-1"],
    quotedRates: [2360, 920, 1480, 1920, 7840, 760000, 1760000, 11600, 30400, 2480],
  },
  {
    code: "B5", bidder: "Om Electricals & Contractors", constitution: "Partnership Firm",
    pan: "ZZZFO0005E", city: "Manmad", licenceNo: "EC/NSK/2019/1005", licenceValidUpto: "2028-06-30",
    turnover: [9000000, 9800000, 10500000],
    works: [
      { name: "Electrification of Panchayat Samiti building, Chandwad", client: "PWD Electrical Division, Nashik", value: 4200000, completed: "2023-01-20" },
      { name: "Internal and external electrification of girls' hostel, Yeola", client: "Social Welfare Department, Nashik", value: 4500000, completed: "2025-05-30" },
    ],
    commitments: 16000000, supervisor: "Vijay M. Deshmukh", scanned: [], blurry: [],
    quotedRates: [3009, 1173, 1887, 2448, 9996, 969000, 2244000, 14790, 38760, 3162],
  },
];

// ---------------------------------------------------------------- builders

function buildDocuments(b: RawBidder): BidDocument[] {
  const id = (n: string) => `${b.code}-${n}`;
  const quality = (n: string): BidDocument["quality"] =>
    b.blurry.includes(n) ? "blurry" : b.scanned.includes(n) ? "scanned" : "clear";
  const docs: BidDocument[] = [
    {
      id: id("01"), fileName: "01_electrical_contractor_licence.pdf", docType: "electrical_contractor_licence", pages: 1, quality: quality("01"),
      fields: [
        { label: F.licenceNo, value: b.licenceNo },
        { label: F.holder, value: b.bidder },
        { label: F.issued, value: "01/04/2019" },
        { label: F.validUpto, value: dmy(b.licenceValidUpto) },
      ],
    },
    {
      id: id("02"), fileName: "02_pwd_registration_certificate.pdf", docType: "pwd_registration_certificate", pages: 1, quality: quality("02"),
      fields: [
        { label: F.regNo, value: `PWD/ELE/A/2022/${500 + Number(b.code.slice(1))}` },
        { label: F.category, value: "Electrical" },
        { label: F.class, value: "A" },
        { label: F.validUpto, value: "30/06/2027" },
      ],
    },
    {
      id: id("03"), fileName: "03_supervisor_competency_certificate.pdf", docType: "supervisor_competency_certificate", pages: 1, quality: quality("03"),
      fields: [
        { label: F.certNo, value: `ES/MH/${20150 + Number(b.code.slice(1))}` },
        { label: F.supervisor, value: b.supervisor },
        { label: F.validUpto, value: "31/12/2029" },
      ],
    },
    {
      id: id("04"), fileName: "04_gst_registration_certificate.pdf", docType: "gst_registration_certificate", pages: 1, quality: quality("04"),
      fields: [
        { label: F.gstin, value: `27${b.pan}1Z5` },
        { label: F.legalName, value: b.bidder },
        { label: F.constitution, value: b.constitution },
      ],
    },
    {
      id: id("05"), fileName: "05_pan_details.pdf", docType: "pan_details", pages: 1, quality: quality("05"),
      fields: [
        { label: F.pan, value: b.pan },
        { label: F.name, value: b.bidder },
      ],
    },
    {
      id: id("06"), fileName: "06_turnover_ca_certificate.pdf", docType: "turnover_ca_certificate", pages: 1, quality: quality("06"),
      fields: FY.map((fy, i) => ({ label: L(`Turnover ${fy}`, `उलाढाल ${fy}`), value: rs(b.turnover[i]) })),
    },
    ...b.works.map((w, i): BidDocument => {
      const n = `07-${i + 1}`;
      const unreadable = b.blurry.includes(n);
      return {
        id: id(n), fileName: `07_work_completion_certificate_${i + 1}.pdf`, docType: "work_completion_certificate", pages: 1, quality: quality(n),
        fields: unreadable
          ? [{ label: F.work, value: "? (unreadable)" }, { label: F.value, value: "? (unreadable)" }, { label: F.completed, value: "? (unreadable)" }]
          : [
              { label: F.work, value: w.name },
              { label: F.client, value: w.client },
              { label: F.value, value: rs(w.value) },
              { label: F.completed, value: dmy(w.completed) },
            ],
      };
    }),
    {
      id: id("08"), fileName: "08_bid_capacity_statement.pdf", docType: "bid_capacity_statement", pages: 1, quality: quality("08"),
      fields: [
        { label: F.maxTurnover, value: rs(Math.max(...b.turnover)) },
        { label: F.commitments, value: rs(b.commitments) },
        { label: F.capacity, value: rs(2.5 * Math.max(...b.turnover) - b.commitments) },
      ],
    },
  ];
  return docs;
}

function buildResults(b: RawBidder): CriterionResult[] {
  const id = (n: string) => `${b.code}-${n}`;
  const ocr = (n: string) => (b.scanned.includes(n) ? 0.93 : 0.99);
  const results: CriterionResult[] = [];

  // C1 licence
  const licenceOk = b.licenceValidUpto >= BID_END;
  results.push({
    code: "C1", status: licenceOk ? "met" : "not_met", confidence: ocr("01"),
    reason: licenceOk
      ? L(`Licence ${b.licenceNo} is valid until ${dmy(b.licenceValidUpto)}, after the bid end date (${dmy(BID_END)}).`,
          `परवाना ${b.licenceNo} ${dmy(b.licenceValidUpto)} पर्यंत वैध आहे, म्हणजे बोली अंतिम तारखेनंतरही (${dmy(BID_END)}).`)
      : L(`Licence ${b.licenceNo} expired on ${dmy(b.licenceValidUpto)}, before the bid end date (${dmy(BID_END)}).`,
          `परवाना ${b.licenceNo} ची मुदत ${dmy(b.licenceValidUpto)} रोजी संपली, म्हणजे बोली अंतिम तारखेपूर्वी (${dmy(BID_END)}).`),
    evidence: [{ documentId: id("01"), page: 1, quote: `Valid upto: ${dmy(b.licenceValidUpto)}` }],
  });

  // C2 registration
  results.push({
    code: "C2", status: "met", confidence: 0.99,
    reason: L("Registered with PWD in the Electrical category, Class A, valid until 30/06/2027.",
              "सा. बां. विभागाकडे विद्युत वर्गवारीत वर्ग A मध्ये नोंदणी, 30/06/2027 पर्यंत वैध."),
    evidence: [{ documentId: id("02"), page: 1, quote: "Category: Electrical | Class: A | Valid upto: 30/06/2027" }],
  });

  // C3 turnover
  const avg = b.turnover.reduce((s, t) => s + t, 0) / b.turnover.length;
  const turnoverOk = avg >= MIN_AVG_TURNOVER;
  results.push({
    code: "C3", status: turnoverOk ? "met" : "not_met", confidence: 0.98,
    reason: turnoverOk
      ? L(`Average turnover ${rs(avg)} is above the required ${rs(MIN_AVG_TURNOVER)}.`,
          `सरासरी उलाढाल ${rs(avg)} आहे, जी आवश्यक ${rs(MIN_AVG_TURNOVER)} पेक्षा जास्त आहे.`)
      : L(`Average turnover ${rs(avg)} is below the required ${rs(MIN_AVG_TURNOVER)}.`,
          `सरासरी उलाढाल ${rs(avg)} आहे, जी आवश्यक ${rs(MIN_AVG_TURNOVER)} पेक्षा कमी आहे.`),
    evidence: FY.map((fy, i) => ({ documentId: id("06"), page: 1, quote: `${fy} | Rs. ${rs(b.turnover[i]).slice(1)}` })),
    calculation: [
      ...FY.map((fy, i) => ({ label: L(`Turnover ${fy}`, `उलाढाल ${fy}`), value: rs(b.turnover[i]) })),
      { label: L("Average", "सरासरी"), value: rs(avg) },
      { label: L("Required (50% of estimated cost)", "आवश्यक (अंदाजित किमतीच्या 50%)"), value: rs(MIN_AVG_TURNOVER) },
    ],
  });

  // C4 similar work (AI judges "similar", code checks value and date)
  if (b.blurry.some((n) => n.startsWith("07"))) {
    results.push({
      code: "C4", status: "unclear", confidence: 0.31,
      reason: L("The work completion certificate is a blurry scan. The value and the completion date cannot be read reliably.",
                "काम पूर्णत्व प्रमाणपत्राची स्कॅन प्रत अस्पष्ट आहे. कामाची किंमत व पूर्णत्वाची तारीख विश्वसनीयपणे वाचता येत नाही."),
      evidence: [{ documentId: id("07-1"), page: 1, quote: "(text not readable)" }],
    });
  } else {
    const eligible = b.works.filter((w) => w.completed >= LOOKBACK_FROM).map((w) => w.value).sort((x, y) => y - x);
    const one = eligible[0] >= ONE_WORK_MIN;
    const two = eligible.length >= 2 && eligible[1] >= TWO_WORKS_MIN;
    const w0 = b.works.find((w) => w.value === eligible[0])!;
    results.push({
      code: "C4", status: one || two ? "met" : "not_met", confidence: 0.9,
      reason: one
        ? L(`"${w0.name}" (${rs(w0.value)}, completed ${dmy(w0.completed)}) is similar work and is at least 40% of the estimated cost (${rs(ONE_WORK_MIN)}).`,
            `"${w0.name}" (${rs(w0.value)}, पूर्ण ${dmy(w0.completed)}) हे समान स्वरूपाचे काम असून ते अंदाजित किमतीच्या किमान 40% (${rs(ONE_WORK_MIN)}) आहे.`)
        : two
          ? L(`No single work reaches ${rs(ONE_WORK_MIN)}, but two similar works of ${rs(eligible[0])} and ${rs(eligible[1])} are each at least 30% (${rs(TWO_WORKS_MIN)}).`,
              `एकही काम ${rs(ONE_WORK_MIN)} पर्यंत नाही, पण ${rs(eligible[0])} व ${rs(eligible[1])} ची दोन समान कामे प्रत्येकी किमान 30% (${rs(TWO_WORKS_MIN)}) आहेत.`)
          : L(`Similar works found are below the required value.`, `आढळलेली समान कामे आवश्यक रकमेपेक्षा कमी आहेत.`),
      evidence: b.works.map((w, i) => ({ documentId: id(`07-${i + 1}`), page: 1, quote: `${w.name} | Rs. ${rs(w.value).slice(1)} | ${dmy(w.completed)}` })),
      calculation: [
        ...b.works.map((w, i) => ({ label: L(`Work ${i + 1}`, `काम ${i + 1}`), value: `${rs(w.value)} · ${dmy(w.completed)}` })),
        { label: L("One work needs (40%)", "एका कामासाठी (40%)"), value: rs(ONE_WORK_MIN) },
        { label: L("Two works need each (30%)", "दोन कामांसाठी प्रत्येकी (30%)"), value: rs(TWO_WORKS_MIN) },
      ],
    });
  }

  // C5 bid capacity
  const A = Math.max(...b.turnover);
  const N = tender.completionMonths / 12;
  const cap = 2.5 * A * N - b.commitments;
  const capOk = cap >= COST;
  results.push({
    code: "C5", status: capOk ? "met" : "not_met", confidence: 0.97,
    reason: capOk
      ? L(`Bid capacity ${rs(cap)} is above the estimated cost ${rs(COST)}.`, `बोली क्षमता ${rs(cap)} आहे, जी अंदाजित किंमत ${rs(COST)} पेक्षा जास्त आहे.`)
      : L(`Bid capacity ${rs(cap)} is below the estimated cost ${rs(COST)}.`, `बोली क्षमता ${rs(cap)} आहे, जी अंदाजित किंमत ${rs(COST)} पेक्षा कमी आहे.`),
    evidence: [
      { documentId: id("08"), page: 1, quote: `A = Rs. ${rs(A).slice(1)} | B = Rs. ${rs(b.commitments).slice(1)}` },
      { documentId: id("06"), page: 1, quote: `2025-26 | Rs. ${rs(b.turnover[2]).slice(1)}` },
    ],
    calculation: [
      { label: L("A: maximum annual turnover", "A: कमाल वार्षिक उलाढाल"), value: rs(A) },
      { label: L("N: completion period (years)", "N: पूर्णत्व कालावधी (वर्षे)"), value: String(N) },
      { label: L("B: existing commitments", "B: चालू कामांची रक्कम"), value: rs(b.commitments) },
      { label: L("Bid capacity = 2.5 × A × N − B", "बोली क्षमता = 2.5 × A × N − B"), value: rs(cap) },
      { label: L("Required (estimated cost)", "आवश्यक (अंदाजित किंमत)"), value: rs(COST) },
    ],
  });

  // C6-C8 documents
  results.push({
    code: "C6", status: "met", confidence: ocr("04"),
    reason: L(`GSTIN 27${b.pan}1Z5 is valid and contains the bidder's PAN ${b.pan}.`, `GSTIN 27${b.pan}1Z5 वैध असून त्यात निविदाकाराचा PAN ${b.pan} आहे.`),
    evidence: [{ documentId: id("04"), page: 1, quote: `Registration Number: 27${b.pan}1Z5` }],
  });
  results.push({
    code: "C7", status: "met", confidence: 0.99,
    reason: L(`PAN ${b.pan} matches the bidder's name.`, `PAN ${b.pan} निविदाकाराच्या नावाशी जुळतो.`),
    evidence: [{ documentId: id("05"), page: 1, quote: `Permanent Account Number: ${b.pan}` }],
  });
  results.push({
    code: "C8", status: "met", confidence: 0.99,
    reason: L(`Supervisor ${b.supervisor} holds a Certificate of Competency valid until 31/12/2029.`,
              `पर्यवेक्षक ${b.supervisor} यांच्याकडे 31/12/2029 पर्यंत वैध सक्षमता प्रमाणपत्र आहे.`),
    evidence: [{ documentId: id("03"), page: 1, quote: `Name of holder: ${b.supervisor} | Valid upto: 31/12/2029` }],
  });

  return results;
}

const bids: Bid[] = raw.map((b) => {
  const results = buildResults(b);
  return {
    code: b.code,
    bidder: b.bidder,
    constitution: b.constitution,
    pan: b.pan,
    gstin: `27${b.pan}1Z5`,
    city: b.city,
    status: overallStatus(results),
    documents: buildDocuments(b),
    results,
    quotedRates: b.quotedRates,
    quotedTotal: b.quotedRates.reduce((s, r, i) => s + r * boq[i].quantity, 0),
  };
});

export const pwde2026001: TenderDetail = {
  tender,
  criteria,
  bids,
  boq,
  timeline: [
    { date: "2026-11-25", label: L("Tender published on Mahatenders", "महाटेंडर्सवर निविदा प्रसिद्ध"), done: true },
    { date: "2026-12-15", label: L("Bid submission closed: 5 bids", "बोली सादरीकरण बंद: 5 बोली"), done: true },
    { date: "2026-12-17", label: L("Technical bids opened", "तांत्रिक बोली उघडल्या"), done: true },
    { date: "2026-12-17", label: L("AI evaluation completed", "AI मूल्यांकन पूर्ण"), done: true },
    { date: "2026-12-22", label: L("Committee review of evaluation", "मूल्यांकनाचा समिती आढावा"), done: false },
    { date: "2026-12-29", label: L("Financial bids opened", "आर्थिक बोली उघडणे"), done: false },
  ],
};

/** Draft clarification letter for an unclear criterion. The officer edits it before sending. */
export function clarificationLetter(bid: Bid, criterion: Criterion): Localized {
  return {
    en: `To,
${bid.bidder}, ${bid.city}

Subject: Clarification on your bid for tender ${tender.id}

Sir/Madam,

While evaluating your technical bid for "${tender.nameOfWork}", the committee could not verify the criterion "${criterion.title.en}" because the uploaded work completion certificate is not legible.

You are requested to submit a clear copy of the SAME certificate already uploaded with your bid within 3 working days. No new document created after the bid submission end date (${dmy(BID_END)}) will be considered.

Executive Engineer
PWD Electrical Division, Nashik`,
    mr: `प्रति,
${bid.bidder}, ${bid.city}

विषय: निविदा ${tender.id} मधील आपल्या बोलीबाबत स्पष्टीकरण

महोदय/महोदया,

"${tender.nameOfWork}" या कामासाठी आपल्या तांत्रिक बोलीचे मूल्यांकन करताना, अपलोड केलेले काम पूर्णत्व प्रमाणपत्र वाचता येत नसल्यामुळे समिती "${criterion.title.mr}" हा निकष पडताळू शकली नाही.

आपल्या बोलीसोबत आधीच अपलोड केलेल्या त्याच प्रमाणपत्राची स्पष्ट प्रत 3 कामकाजाच्या दिवसांत सादर करावी. बोली सादरीकरणाच्या अंतिम तारखेनंतर (${dmy(BID_END)}) तयार केलेले कोणतेही नवीन कागदपत्र विचारात घेतले जाणार नाही.

कार्यकारी अभियंता
सा. बां. विद्युत विभाग, नाशिक`,
  };
}
