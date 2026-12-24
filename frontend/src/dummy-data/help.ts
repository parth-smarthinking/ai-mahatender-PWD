// Help desk answers. The real help desk (backend step 12) searches the Mahatenders
// manuals; this list fakes that with keyword matching.

import type { Localized } from "./types";

export interface HelpAnswer {
  id: string;
  keywords: string[]; // English and Marathi words that point to this answer
  question: Localized;
  answer: Localized;
  source?: string; // none for the answers about this app (lib/officer-help.ts)
}

export const helpAnswers: HelpAnswer[] = [
  {
    id: "dsc",
    keywords: ["dsc", "digital signature", "token", "signer", "डीएससी", "डिजिटल स्वाक्षरी", "टोकन"],
    question: { en: "My DSC is not detected while signing", mr: "स्वाक्षरी करताना माझे DSC ओळखले जात नाही" },
    answer: {
      en: "1. Remove and re-insert the USB token.\n2. Check the token driver is installed (it comes with your token).\n3. Restart the DSC signer utility and refresh the page.\n4. Make sure your certificate has not expired.\nIf it still fails, try another USB port or computer.",
      mr: "1. USB टोकन काढून पुन्हा लावा.\n2. टोकनचा ड्रायव्हर इन्स्टॉल आहे का ते तपासा (तो टोकनसोबत येतो).\n3. DSC साइनर युटिलिटी पुन्हा सुरू करा आणि पान रिफ्रेश करा.\n4. तुमच्या प्रमाणपत्राची मुदत संपली नाही ना ते पाहा.\nतरीही अडचण असल्यास दुसरा USB पोर्ट किंवा संगणक वापरा.",
    },
    source: "Mahatenders bidder manual, DSC troubleshooting",
  },
  {
    id: "emd",
    keywords: ["emd", "payment", "fee", "refund", "पेमेंट", "शुल्क", "परतावा", "इसारा"],
    question: { en: "How do I pay the EMD and when is it refunded?", mr: "EMD कसे भरावे आणि ते परत कधी मिळते?" },
    answer: {
      en: "Pay the tender fee and EMD online on the tender's payment page (net banking or NEFT/RTGS challan). Keep the payment receipt. If you are not selected, the EMD is refunded to the same account after the award is published.",
      mr: "निविदा शुल्क व EMD निविदेच्या पेमेंट पानावर ऑनलाइन भरा (नेट बँकिंग किंवा NEFT/RTGS चलन). पावती जपून ठेवा. तुमची निवड न झाल्यास, कार्यारंभ आदेश प्रसिद्ध झाल्यानंतर EMD त्याच खात्यात परत मिळते.",
    },
    source: "Mahatenders bidder manual, online payment",
  },
  {
    id: "clarification",
    keywords: ["clarification", "disqualified", "reject", "स्पष्टीकरण", "अपात्र", "नाकारले"],
    question: { en: "What happens if my document is unclear?", mr: "माझे कागदपत्र अस्पष्ट असल्यास काय होते?" },
    answer: {
      en: "The officer may ask for a clarification: a clear copy of the SAME document you already uploaded, usually within a few days. You cannot add a new document created after the bid deadline. If you do not reply in time, the bid can be rejected.",
      mr: "अधिकारी स्पष्टीकरण मागवू शकतात: तुम्ही आधीच अपलोड केलेल्या त्याच कागदपत्राची स्पष्ट प्रत, सहसा काही दिवसांत. बोलीच्या अंतिम तारखेनंतर तयार केलेले नवीन कागदपत्र जोडता येत नाही. वेळेत उत्तर न दिल्यास बोली नाकारली जाऊ शकते.",
    },
    source: "Standard NIT conditions, clause 4.1",
  },
  {
    id: "boq",
    keywords: ["boq", "excel", "rate", "macro", "price", "दर भर", "एक्सेल"],
    question: { en: "How should I fill the BOQ?", mr: "BOQ कसे भरावे?" },
    answer: {
      en: "Download the BOQ Excel from the tender, open it in desktop Excel with macros enabled, and fill only the rate cells. Do not rename the file or save it in another format. Upload it in Cover 2 (financial).",
      mr: "निविदेतून BOQ एक्सेल डाउनलोड करा, डेस्कटॉप एक्सेलमध्ये मॅक्रो सुरू करून उघडा आणि फक्त दराचे रकाने भरा. फाइलचे नाव बदलू नका किंवा दुसऱ्या प्रकारात सेव्ह करू नका. ती लिफाफा 2 (आर्थिक) मध्ये अपलोड करा.",
    },
    source: "Mahatenders bidder manual, preparing the financial bid",
  },
  {
    id: "licence",
    keywords: ["licence", "license", "electrical licence", "परवाना", "लायसन्स"],
    question: { en: "Which electrical licence is needed?", mr: "कोणता विद्युत परवाना आवश्यक आहे?" },
    answer: {
      en: "PWD Electrical tenders need a valid Electrical Contractor Licence from the Industries, Energy & Labour Department, Government of Maharashtra, valid on the bid end date. You also need PWD registration in the Electrical category.",
      mr: "सा. बां. विद्युत निविदांसाठी उद्योग, ऊर्जा व कामगार विभाग, महाराष्ट्र शासन यांचा, बोलीच्या अंतिम तारखेला वैध असलेला विद्युत कंत्राटदार परवाना आवश्यक आहे. तसेच सा. बां. विभागाकडे विद्युत वर्गवारीत नोंदणी हवी.",
    },
    source: "PWD Electrical NIT, eligibility C1 and C2",
  },
  {
    id: "deadline",
    keywords: ["deadline", "last date", "closing time", "late", "अंतिम", "तारीख", "वेळ", "उशीर"],
    question: { en: "Can I submit after the deadline?", mr: "अंतिम वेळेनंतर बोली सादर करता येते का?" },
    answer: {
      en: "No. The portal locks the tender at the closing time shown on the server clock. Submit at least a day early, because the portal is slow near deadlines.",
      mr: "नाही. सर्व्हरच्या घड्याळानुसार अंतिम वेळेला पोर्टल निविदा बंद करते. किमान एक दिवस आधी बोली सादर करा, कारण अंतिम वेळेजवळ पोर्टल मंद होते.",
    },
    source: "Mahatenders bidder manual, bid submission",
  },
];
