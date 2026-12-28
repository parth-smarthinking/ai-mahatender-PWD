import type { HelpAnswer } from "@/dummy-data";

/*
  The fixed help library for officers. The words in “…” are the buttons and names on the
  screens (i18n/dictionaries): change them here too when a button is renamed.
  "common" questions are listed first; the others are found by topic or by searching.
*/
export type HelpTopic = "start" | "technical" | "price" | "drafts";
export const HELP_TOPICS: HelpTopic[] = ["start", "technical", "price", "drafts"];

export interface OfficerAnswer extends HelpAnswer {
  topic: HelpTopic;
  common?: boolean;
}

export const officerHelpAnswers: OfficerAnswer[] = [
  // ------------------------------------------------------------------ common questions
  {
    id: "ai-decides",
    topic: "technical",
    common: true,
    keywords: ["ai", "decide", "qualify", "qualifies", "automatic", "निर्णय", "पात्र", "स्वयंचलित"],
    question: { en: "Does the AI decide whether a bid qualifies?", mr: "बोली पात्र आहे की नाही हे AI ठरवते का?" },
    answer: {
      en: "No. AI reads documents and suggests a result with the page and quote it used. A tender officer decides every item and finalises the bid. Changing an AI answer needs a short note, which is recorded.",
      mr: "नाही. AI कागदपत्रे वाचते आणि ज्या पानावरून व ज्या शब्दांवरून निष्कर्ष काढला ते दाखवून निकाल सुचवते. प्रत्येक बाबीचा निर्णय निविदा अधिकारी घेतात आणि बोली अंतिम करतात. AI चे उत्तर बदलताना थोडक्यात कारण लिहावे लागते, आणि त्याची नोंद होते.",
    },
  },
  {
    id: "continue-checklist",
    topic: "technical",
    common: true,
    keywords: ["continue", "disabled", "checklist", "type", "waiting", "पुढे", "बंद", "प्रकार", "तपासणी यादी"],
    question: { en: "Why is “Continue to checklist” disabled?", mr: "“तपासणी यादीकडे पुढे जा” बंद का आहे?" },
    answer: {
      en: "You can continue once every file of the bidder has been checked and every document has a type. Until then the page says what is missing: upload at least one file, wait until the files are checked, or choose the type of a document.",
      mr: "बोलीदाराच्या सर्व फाइल्स तपासून झाल्या आणि प्रत्येक कागदपत्राचा प्रकार निवडला की पुढे जाता येते. तोपर्यंत काय राहिले आहे ते पानावर दिसते: किमान एक फाइल अपलोड करा, फाइल्स तपासून होईपर्यंत थांबा, किंवा कागदपत्राचा प्रकार निवडा.",
    },
  },
  {
    id: "ask-bidder",
    topic: "technical",
    common: true,
    keywords: ["ask", "document", "missing", "shortfall", "clarification", "email", "letter", "hand", "त्रुटी", "ईमेल", "पत्र", "कागदपत्रे माग", "स्पष्टीकरण"],
    question: { en: "How do I raise a shortfall and send it by hand?", mr: "त्रुटी कागदपत्रे कशी मागवावी आणि पत्र स्वतः कसे द्यावे?" },
    answer: {
      en: "1. Open the bidder and press “Raise shortfall”.\n2. Tick the documents the bidder must still send, and check each reason: the bidder will read it.\n3. Download the letter as Word or PDF, leave the email empty and press “I will share the letter myself”.\n4. When the documents come, upload them on the same bidder's page and press “Mark verified”.\nTo send it by email instead, type the bidder's email and press “Send email”.",
      mr: "1. बोलीदार उघडा आणि “त्रुटी कागदपत्रे मागवा” दाबा.\n2. बोलीदाराने अजून पाठवायची कागदपत्रे निवडा आणि प्रत्येक कारण तपासा: ते बोलीदार वाचेल.\n3. पत्र Word किंवा PDF मध्ये डाउनलोड करा, ईमेल रिकामा ठेवा आणि “मी पत्र स्वतः देईन” दाबा.\n4. कागदपत्रे आल्यावर त्याच बोलीदाराच्या पानावर अपलोड करा आणि “पडताळले म्हणून नोंदवा” दाबा.\nत्याऐवजी ईमेलने पाठवायचे असल्यास बोलीदाराचा ईमेल टाइप करा आणि “ईमेल पाठवा” दाबा.",
    },
  },
  {
    id: "not-all-final",
    topic: "price",
    common: true,
    keywords: ["not all bids final", "sealed", "final", "price", "blocked", "बंद", "अंतिम", "किमती"],
    question: { en: "Why does price evaluation say “not all bids final”?", mr: "दर मूल्यांकनात “सर्व बोली अंतिम नाहीत” असे का दिसते?" },
    answer: {
      en: "Prices stay sealed until every bidder of the tender has a final technical result. Open the tender in “Technical Evaluation”, decide what is left and press “Finalise bid” for each bidder. If a bidder's papers or the checklist changed afterwards, that bidder must be verified again first.",
      mr: "निविदेतील प्रत्येक बोलीदाराचा तांत्रिक निकाल अंतिम होईपर्यंत किमती बंद राहतात. “तांत्रिक मूल्यांकन” मध्ये निविदा उघडा, राहिलेले निर्णय घ्या आणि प्रत्येक बोलीदारासाठी “बोली अंतिम करा” दाबा. त्यानंतर बोलीदाराची कागदपत्रे किंवा यादी बदलली असल्यास आधी त्या बोलीदाराची पुन्हा पडताळणी करावी लागते.",
    },
  },
  {
    id: "dashed",
    topic: "start",
    common: true,
    keywords: ["dashed", "border", "dotted", "तुटक", "चौकट", "रेषा"],
    question: { en: "What does a dashed border mean?", mr: "तुटक चौकटीचा अर्थ काय?" },
    answer: {
      en: "The value or the answer was read or suggested by the system, and no officer has confirmed it yet. Look at the page it came from, correct it if it is wrong, and save or decide.",
      mr: "ती माहिती किंवा ते उत्तर प्रणालीने वाचलेले किंवा सुचवलेले आहे आणि अजून कोणत्याही अधिकाऱ्याने ते निश्चित केलेले नाही. ते ज्या पानावरून आले ते पाहा, चूक असल्यास दुरुस्त करा, आणि जतन करा किंवा निर्णय घ्या.",
    },
  },
  {
    id: "draft-report",
    topic: "price",
    common: true,
    keywords: ["draft", "report", "file name", "मसुदा", "अहवाल", "फाइलचे नाव"],
    question: { en: "Why is the report file named DRAFT-?", mr: "अहवालाच्या फाइलचे नाव DRAFT- ने का सुरू होते?" },
    answer: {
      en: "At least one bidder of the tender has no final result yet, so the report is a draft and says so on every page. Finalise every bid and make the report again: the name then has no DRAFT-.",
      mr: "निविदेतील किमान एका बोलीदाराचा निकाल अजून अंतिम नाही, म्हणून हा अहवाल मसुदा आहे आणि प्रत्येक पानावर तसे लिहिलेले असते. प्रत्येक बोली अंतिम करा आणि अहवाल पुन्हा तयार करा: मग नावात DRAFT- नसते.",
    },
  },

  // ------------------------------------------------------------------ getting started
  {
    id: "sign-in",
    topic: "start",
    keywords: ["sign in", "login", "password", "locked", "account", "साइन इन", "लॉगिन", "पासवर्ड", "खाते"],
    question: { en: "I cannot sign in. What can I do?", mr: "साइन इन होत नाही. काय करावे?" },
    answer: {
      en: "Check the email and the password. After 10 wrong passwords the sign-in is locked for 15 minutes: wait, then try again. If the password is lost or the account is switched off, ask your division's administrator.",
      mr: "ईमेल आणि पासवर्ड तपासा. 10 वेळा चुकीचा पासवर्ड दिल्यास साइन इन 15 मिनिटे बंद राहते: थांबा आणि पुन्हा प्रयत्न करा. पासवर्ड आठवत नसल्यास किंवा खाते बंद असल्यास तुमच्या विभागाच्या प्रशासकांना विचारा.",
    },
  },
  {
    id: "roles",
    topic: "start",
    keywords: ["role", "evaluator", "officer", "administrator", "allowed", "भूमिका", "मूल्यांकनकर्ता", "अधिकारी", "प्रशासक", "परवानगी"],
    question: { en: "Who may do what?", mr: "कोणाला काय करता येते?" },
    answer: {
      en: "Tender officer: creates and uploads tenders, adds bidders, confirms the checklist, decides and finalises bids, ranks prices and makes reports.\nEvaluator: sees the same tenders and results, but does not decide.\nAdministrator: everything a tender officer can do, for all divisions, and the users.",
      mr: "निविदा अधिकारी: निविदा तयार व अपलोड करतात, बोलीदार जोडतात, यादी निश्चित करतात, निर्णय घेऊन बोली अंतिम करतात, किमतींची क्रमवारी लावतात आणि अहवाल तयार करतात.\nमूल्यांकनकर्ता: त्याच निविदा आणि निकाल पाहू शकतात, पण निर्णय घेत नाहीत.\nप्रशासक: निविदा अधिकारी जे करतात ते सर्व, सर्व विभागांसाठी, आणि वापरकर्त्यांचे व्यवस्थापन.",
    },
  },
  {
    id: "division",
    topic: "start",
    keywords: ["division", "department", "which tenders", "विभाग", "कोणत्या निविदा"],
    question: { en: "Which tenders do I see?", mr: "मला कोणत्या निविदा दिसतात?" },
    answer: {
      en: "Those of your own division. Its name is at the top of the left panel. Administrators see the tenders of all divisions.",
      mr: "तुमच्या स्वतःच्या विभागाच्या. विभागाचे नाव डाव्या पट्टीच्या वरच्या भागात आहे. प्रशासकांना सर्व विभागांच्या निविदा दिसतात.",
    },
  },

  // ------------------------------------------------------------------ technical evaluation
  {
    id: "upload-tender",
    topic: "technical",
    keywords: ["upload", "upload tender", "tender file", "add a tender", "dtp", "notice", "अपलोड", "निविदा अपलोड", "निविदा जोड", "निविदा कशी जोड", "सूचना"],
    question: { en: "How do I add a tender from its own papers?", mr: "निविदेच्या कागदपत्रांवरून निविदा कशी जोडावी?" },
    answer: {
      en: "1. Open “Technical Evaluation” and press “Upload tender”.\n2. Choose the DTP, the notice or the BOQ. One of them is enough.\n3. Check the values that were found in the files, fill in what is missing, and save.",
      mr: "1. “तांत्रिक मूल्यांकन” उघडा आणि “निविदा अपलोड करा” दाबा.\n2. DTP, सूचना किंवा BOQ निवडा. यांपैकी एकही पुरेसे आहे.\n3. फाइल्समध्ये सापडलेली माहिती तपासा, राहिलेली भरा आणि जतन करा.",
    },
  },
  {
    id: "add-bidder",
    topic: "technical",
    keywords: ["add bidder", "add a bidder", "new bidder", "upload", "file", "बोलीदार जोड", "बोलीदार कसा जोड", "निविदाकार जोड", "अपलोड", "फाइल"],
    question: { en: "How do I add a bidder and upload the file?", mr: "बोलीदार कसा जोडावा आणि फाइल कशी अपलोड करावी?" },
    answer: {
      en: "1. Open the tender in “Technical Evaluation” and press “Add bidder”.\n2. Type the company name and press “Continue to upload”.\n3. Choose the bidder's files: PDF, Excel, JPG or PNG. One PDF with many documents is fine.\n4. Wait until the files are checked, and see that each document has the right type.\n5. Press “Continue to checklist”.",
      mr: "1. “तांत्रिक मूल्यांकन” मध्ये निविदा उघडा आणि “बोलीदार जोडा” दाबा.\n2. कंपनीचे नाव टाइप करा आणि “अपलोडकडे पुढे जा” दाबा.\n3. बोलीदाराच्या फाइल्स निवडा: PDF, Excel, JPG किंवा PNG. अनेक कागदपत्रांची एकच PDF चालते.\n4. फाइल्स तपासून होईपर्यंत थांबा, आणि प्रत्येक कागदपत्राचा प्रकार बरोबर आहे का ते पाहा.\n5. “तपासणी यादीकडे पुढे जा” दाबा.",
    },
  },
  {
    id: "checklist",
    topic: "technical",
    keywords: ["checklist", "requirement", "condition", "criteria", "तपासणी यादी", "अटी", "निकष"],
    question: { en: "How do I confirm the checklist?", mr: "तपासणी यादी निश्चित कशी करावी?" },
    answer: {
      en: "1. In the “Checklist” step, read every item and compare it with the tender.\n2. Fill in the values that are asked for. Untick what does not belong, and add what is missing.\n3. Press “Confirm checklist and verify”.\nAll bidders of the tender are checked with this same list. If you change it later, they must be verified again.",
      mr: "1. “तपासणी यादी” या टप्प्यात प्रत्येक बाब वाचा आणि निविदेशी तुलना करा.\n2. विचारलेली माहिती भरा. जे लागू नाही त्यावरील खूण काढा आणि जे राहिले आहे ते जोडा.\n3. “यादी निश्चित करा आणि पडताळा” दाबा.\nया निविदेचे सर्व बोलीदार याच यादीने तपासले जातात. ती नंतर बदलल्यास त्यांची पुन्हा पडताळणी करावी लागते.",
    },
  },
  {
    id: "doubtful",
    topic: "technical",
    keywords: ["doubtful", "doubt", "unclear", "yellow", "mark", "pass", "fail", "review", "शंका", "शंकास्पद", "अस्पष्ट", "पिवळ", "उत्तीर्ण"],
    question: { en: "How do I check the doubtful items?", mr: "शंकास्पद बाबी कशा तपासाव्या?" },
    answer: {
      en: "1. In the “Results” step the doubtful and failed items come first.\n2. Click an item. Its page in the bidder's file opens, with the words that were found marked in yellow. Sometimes the place cannot be marked: then look for it on the page yourself.\n3. Choose your answer. If it differs from the system's, write a short reason.\nThe system only suggests. The decision is yours.",
      mr: "1. “निकाल” या टप्प्यात शंकास्पद आणि अनुत्तीर्ण बाबी आधी दिसतात.\n2. एका बाबीवर क्लिक करा. बोलीदाराच्या फाइलमधील तिचे पान उघडते आणि सापडलेले शब्द पिवळ्या रंगात दिसतात. कधी कधी जागा दाखवता येत नाही: तेव्हा ती पानावर स्वतः शोधा.\n3. तुमचे उत्तर निवडा. ते प्रणालीपेक्षा वेगळे असल्यास थोडक्यात कारण लिहा.\nप्रणाली फक्त सुचवते. निर्णय तुमचाच.",
    },
  },

  // ------------------------------------------------------------------ price and reports
  {
    id: "rank-prices",
    topic: "price",
    keywords: ["price", "rate", "compare", "rank", "ranking", "l1", "lowest", "comparative", "किंमत", "किमती", "क्रमवारी", "तुलनात्मक", "दर मूल्यांकन"],
    question: { en: "How do I compare the prices?", mr: "किमतींची तुलना कशी करावी?" },
    answer: {
      en: "1. First give every bidder a final result in “Technical Evaluation”.\n2. Open the tender in “Price Evaluation”. Upload the priced BOQ (Excel) of each qualified bidder.\n3. Press “Rank bids”. The lowest total is L1. The prices are locked after this.\n4. Download the comparative statement (Excel) from “Reports”.",
      mr: "1. आधी “तांत्रिक मूल्यांकन” मध्ये प्रत्येक बोलीदाराचा निकाल अंतिम करा.\n2. “दर मूल्यांकन” मध्ये निविदा उघडा. प्रत्येक पात्र बोलीदाराचा दर भरलेला BOQ (Excel) अपलोड करा.\n3. “बोलींची क्रमवारी लावा” दाबा. सर्वात कमी एकूण रक्कम म्हणजे L1. त्यानंतर किमती लॉक होतात.\n4. “अहवाल” मधून तुलनात्मक तक्ता (Excel) डाउनलोड करा.",
    },
  },
  {
    id: "final-report",
    topic: "price",
    keywords: ["report", "final", "final result", "finalize", "finalise", "result", "अहवाल", "अंतिम निकाल", "निकाल"],
    question: { en: "How do I give the final result and make the report?", mr: "अंतिम निकाल कसा द्यावा आणि अहवाल कसा तयार करावा?" },
    answer: {
      en: "1. In the “Results” step, decide every compulsory item. Then a tender officer presses “Finalise bid”. A bidder who is qualified or disqualified this way cannot be changed any more.\n2. Do this for every bidder.\n3. On the tender's page make the technical report. Fill in the office and who signs. The PDF downloads straight away.",
      mr: "1. “निकाल” या टप्प्यात प्रत्येक आवश्यक बाबीचा निर्णय घ्या. मग निविदा अधिकारी “बोली अंतिम करा” दाबतात. असा पात्र किंवा अपात्र ठरवलेला निकाल नंतर बदलता येत नाही.\n2. प्रत्येक बोलीदारासाठी हे करा.\n3. निविदेच्या पानावर तांत्रिक अहवाल तयार करा. कार्यालय आणि सही करणाऱ्यांची नावे भरा. PDF लगेच डाउनलोड होतो.",
    },
  },

  // ------------------------------------------------------------------ creating tenders
  {
    id: "create-tender",
    topic: "drafts",
    keywords: ["create", "new tender", "template", "draft", "नवीन निविदा", "निविदा तयार", "साचा", "मसुदा"],
    question: { en: "How do I make a new tender?", mr: "नवीन निविदा कशी तयार करावी?" },
    answer: {
      en: "1. Open “Create tender with AI” and choose your division's template.\n2. Press “Open the form” and fill it in, step by step.\n3. In the last step press “Generate documents”. The DTP, notice and BOQ are made from the template.\n4. Read all three, then approve them. The final files can be downloaded after that.",
      mr: "1. “AI ने निविदा तयार करा” उघडा आणि तुमच्या विभागाचा साचा निवडा.\n2. “फॉर्म उघडा” दाबा आणि तो टप्प्याटप्प्याने भरा.\n3. शेवटच्या टप्प्यात “कागदपत्रे तयार करा” दाबा. साच्यातून DTP, सूचना आणि BOQ तयार होतात.\n4. तिन्ही वाचा आणि मंजूर करा. त्यानंतर अंतिम फाइल्स डाउनलोड करता येतात.",
    },
  },
  {
    id: "draft-versions",
    topic: "drafts",
    keywords: ["version", "change", "correct", "again", "आवृत्ती", "बदल", "दुरुस्त"],
    question: { en: "Can I change a value after the documents are made?", mr: "कागदपत्रे तयार झाल्यानंतर माहिती बदलता येते का?" },
    answer: {
      en: "Yes. Change it in “Form and documents”, press “Save changes” and then “Generate again”: a new version is made. The older versions stay as they were, also an approved one, until you approve a newer version.",
      mr: "हो. “फॉर्म आणि कागदपत्रे” मध्ये ती बदला, “बदल जतन करा” दाबा आणि मग “पुन्हा तयार करा” दाबा: नवीन आवृत्ती तयार होते. जुन्या आवृत्त्या तशाच राहतात, मंजूर केलेलीही, तुम्ही नवीन आवृत्ती मंजूर करेपर्यंत.",
    },
  },
  {
    id: "draft-approval",
    topic: "drafts",
    keywords: ["approve", "approval", "download", "final file", "मंजूर", "मंजुरी", "डाउनलोड", "अंतिम फाइल"],
    question: { en: "When can I download the final files?", mr: "अंतिम फाइल्स कधी डाउनलोड करता येतात?" },
    answer: {
      en: "After approval. Before that you see a preview stamped DRAFT - NOT APPROVED. Read the DTP, the notice and the BOQ, tick that you have reviewed them, and approve the version.",
      mr: "मंजुरीनंतर. त्याआधी DRAFT - NOT APPROVED असा शिक्का असलेले पूर्वावलोकन दिसते. DTP, सूचना आणि BOQ वाचा, तपासल्याची खूण करा आणि ती आवृत्ती मंजूर करा.",
    },
  },
];
