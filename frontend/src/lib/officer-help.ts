import type { HelpAnswer } from "@/dummy-data";

/*
  Help page: ready answers for officers about this app. The words in “…” are the buttons and
  names on the screens (i18n/dictionaries): change them here too when a button is renamed.
*/
export const officerHelpAnswers: HelpAnswer[] = [
  {
    id: "upload-tender",
    keywords: ["upload", "upload tender", "tender file", "add a tender", "dtp", "notice", "अपलोड", "निविदा अपलोड", "निविदा जोड", "निविदा कशी जोड", "सूचना"],
    question: { en: "How do I add a tender from its own papers?", mr: "निविदेच्या कागदपत्रांवरून निविदा कशी जोडावी?" },
    answer: {
      en: "1. Open “Technical Evaluation” and press “Upload tender”.\n2. Choose the DTP, the notice or the BOQ. One of them is enough.\n3. Press “Upload tender”. Details you leave empty are read from the files.\nIf the estimated cost cannot be read, you are asked to type it.",
      mr: "1. “तांत्रिक मूल्यांकन” उघडा आणि “निविदा अपलोड करा” दाबा.\n2. DTP, सूचना किंवा BOQ निवडा. यांपैकी एकही पुरेसे आहे.\n3. “निविदा अपलोड करा” दाबा. रिकामे ठेवलेले तपशील फाइल्समधून वाचले जातात.\nअंदाजित किंमत वाचता आली नाही, तर ती टाइप करायला सांगितले जाते.",
    },
  },
  {
    id: "create-tender",
    keywords: ["create", "new tender", "template", "draft", "नवीन निविदा", "निविदा तयार", "साचा", "मसुदा"],
    question: { en: "How do I make a new tender?", mr: "नवीन निविदा कशी तयार करावी?" },
    answer: {
      en: "1. Open “Create tender with AI” and choose your division's template.\n2. Press “Open the form” and fill it in, step by step.\n3. In the last step press “Generate documents”. The DTP, notice and BOQ are made from the template.\n4. Read all three, then approve them. The final files can be downloaded after that.",
      mr: "1. “AI ने निविदा तयार करा” उघडा आणि तुमच्या विभागाचा साचा निवडा.\n2. “फॉर्म उघडा” दाबा आणि तो टप्प्याटप्प्याने भरा.\n3. शेवटच्या टप्प्यात “कागदपत्रे तयार करा” दाबा. साच्यातून DTP, नोटीस आणि BOQ तयार होतात.\n4. तिन्ही वाचा आणि मंजूर करा. त्यानंतर अंतिम फाइल्स डाउनलोड करता येतात.",
    },
  },
  {
    id: "add-bidder",
    keywords: ["add bidder", "add a bidder", "new bidder", "upload", "file", "बोलीदार जोड", "बोलीदार कसा जोड", "निविदाकार जोड", "अपलोड", "फाइल"],
    question: { en: "How do I add a bidder and upload the file?", mr: "बोलीदार कसा जोडावा आणि फाइल कशी अपलोड करावी?" },
    answer: {
      en: "1. Open the tender in “Technical Evaluation” and press “Add bidder”.\n2. Type the company name and press “Continue to upload”.\n3. Choose the bidder's files: PDF, Excel, JPG or PNG. One PDF with many documents is fine.\n4. Wait until the files are checked, and see that each document has the right type.\n5. Press “Continue to checklist”.",
      mr: "1. “तांत्रिक मूल्यांकन” मध्ये निविदा उघडा आणि “बोलीदार जोडा” दाबा.\n2. कंपनीचे नाव टाइप करा आणि “अपलोडकडे पुढे जा” दाबा.\n3. बोलीदाराच्या फाइल्स निवडा: PDF, Excel, JPG किंवा PNG. अनेक कागदपत्रांची एकच PDF चालते.\n4. फाइल्स तपासून होईपर्यंत थांबा, आणि प्रत्येक कागदपत्राचा प्रकार बरोबर आहे का ते पाहा.\n5. “तपासणी यादीकडे पुढे जा” दाबा.",
    },
  },
  {
    id: "checklist",
    keywords: ["checklist", "requirement", "condition", "criteria", "तपासणी यादी", "अटी", "निकष"],
    question: { en: "How do I confirm the checklist?", mr: "तपासणी यादी निश्चित कशी करावी?" },
    answer: {
      en: "1. In the “Checklist” step, read every requirement and compare it with the tender.\n2. Fill in the highlighted values. Remove what does not belong, and add what is missing.\n3. Press “Confirm and start verification”.\nAll bidders of the tender are checked with this same list. If you change it later, they must be verified again.",
      mr: "1. “तपासणी यादी” या टप्प्यात प्रत्येक अट वाचा आणि निविदेशी तुलना करा.\n2. ठळक केलेली माहिती भरा. जे लागू नाही ते काढा आणि जे राहिले आहे ते जोडा.\n3. “निश्चित करा आणि पडताळणी सुरू करा” दाबा.\nया निविदेचे सर्व बोलीदार याच यादीने तपासले जातात. ती नंतर बदलल्यास त्यांची पुन्हा पडताळणी करावी लागते.",
    },
  },
  {
    id: "doubtful",
    keywords: ["doubtful", "doubt", "unclear", "yellow", "mark", "pass", "fail", "review", "शंका", "शंकास्पद", "अस्पष्ट", "पिवळ", "उत्तीर्ण"],
    question: { en: "How do I check the doubtful items?", mr: "शंकास्पद बाबी कशा तपासाव्या?" },
    answer: {
      en: "1. In “Results”, see the list “To do”. It has the doubtful and failed items.\n2. Click an item. Its page in the bidder's file opens, with the words that were found marked in yellow. Sometimes the place cannot be marked: then look for it on the page yourself.\n3. Choose “Pass”, “Fail” or “Ask bidder”. If your answer differs from the system's, write a short reason.\nThe system only suggests. The decision is yours.",
      mr: "1. “निकाल” मध्ये “तपासायचे” ही यादी पाहा. तिच्यात शंकास्पद आणि अनुत्तीर्ण बाबी असतात.\n2. एका बाबीवर क्लिक करा. बोलीदाराच्या फाइलमधील तिचे पान उघडते आणि सापडलेले शब्द पिवळ्या रंगात दिसतात. कधी कधी जागा दाखवता येत नाही: तेव्हा ती पानावर स्वतः शोधा.\n3. “उत्तीर्ण”, “अनुत्तीर्ण” किंवा “बोलीदाराला विचारा” निवडा. तुमचे उत्तर प्रणालीपेक्षा वेगळे असल्यास थोडक्यात कारण लिहा.\nप्रणाली फक्त सुचवते. निर्णय तुमचाच.",
    },
  },
  {
    id: "ask-bidder",
    keywords: ["ask", "document", "missing", "shortfall", "clarification", "email", "letter", "त्रुटी", "ईमेल", "पत्र", "कागदपत्रे माग", "स्पष्टीकरण"],
    question: { en: "How do I ask the bidder for missing documents?", mr: "बोलीदाराकडून राहिलेली कागदपत्रे कशी मागवावी?" },
    answer: {
      en: "1. In “Results” press “Add to shortfall”.\n2. Tick the documents the bidder must still send, and check each reason: the bidder will read it.\n3. By email: type the bidder's email and press “Send email”.\n4. By letter: download it as Word or PDF, leave the email empty and press “I will share the letter myself”.\n5. When the documents come, upload them on the same bidder's page and press “Mark verified”.",
      mr: "1. “निकाल” मध्ये “त्रुटी (शॉर्टफॉल) मध्ये टाका” दाबा.\n2. बोलीदाराने अजून पाठवायची कागदपत्रे निवडा आणि प्रत्येक कारण तपासा: ते बोलीदार वाचेल.\n3. ईमेलने: बोलीदाराचा ईमेल टाइप करा आणि “ईमेल पाठवा” दाबा.\n4. पत्राने: ते Word किंवा PDF मध्ये डाउनलोड करा, ईमेल रिकामा ठेवा आणि “मी पत्र स्वतः देईन” दाबा.\n5. कागदपत्रे आल्यावर त्याच बोलीदाराच्या पानावर अपलोड करा आणि “पडताळले म्हणून नोंदवा” दाबा.",
    },
  },
  {
    id: "final-report",
    keywords: ["report", "final", "final result", "finalize", "result", "अहवाल", "अंतिम निकाल", "निकाल"],
    question: { en: "How do I give the final result and make the report?", mr: "अंतिम निकाल कसा द्यावा आणि अहवाल कसा तयार करावा?" },
    answer: {
      en: "1. In “Results”, decide every compulsory item. Then a tender officer presses “Finalize result”. A bidder who is qualified or disqualified this way cannot be changed any more.\n2. Do this for every bidder.\n3. On the tender's page press “Generate report”. Fill in the office and who signs. The PDF downloads straight away.\nUntil every bidder has a final result, the report is marked as a draft.",
      mr: "1. “निकाल” मध्ये प्रत्येक आवश्यक बाबीचा निर्णय घ्या. मग निविदा अधिकारी “निकाल अंतिम करा” दाबतात. असा पात्र किंवा अपात्र ठरवलेला निकाल नंतर बदलता येत नाही.\n2. प्रत्येक बोलीदारासाठी हे करा.\n3. निविदेच्या पानावर “अहवाल तयार करा” दाबा. कार्यालय आणि सही करणाऱ्यांची नावे भरा. PDF लगेच डाउनलोड होतो.\nसर्व बोलीदारांचा निकाल अंतिम होईपर्यंत अहवालावर मसुदा असे लिहिलेले असते.",
    },
  },
  {
    id: "rank-prices",
    keywords: ["price", "rank", "ranking", "l1", "lowest", "comparative", "किंमत", "किमती", "क्रमवारी", "तुलनात्मक", "दर मूल्यांकन"],
    question: { en: "How do I compare the prices?", mr: "किमतींची तुलना कशी करावी?" },
    answer: {
      en: "1. First give every bidder a final result in “Technical Evaluation”.\n2. Open the tender in “Price Evaluation”. Upload the priced BOQ (Excel) of each qualified bidder.\n3. Press “Rank bids”. The lowest total is L1. The prices are locked after this.\n4. Press “Download comparative statement” to get the Excel file.",
      mr: "1. आधी “तांत्रिक मूल्यांकन” मध्ये प्रत्येक बोलीदाराचा निकाल अंतिम करा.\n2. “दर मूल्यांकन” मध्ये निविदा उघडा. प्रत्येक पात्र बोलीदाराचा दर भरलेला BOQ (Excel) अपलोड करा.\n3. “बोलींची क्रमवारी लावा” दाबा. सर्वात कमी एकूण रक्कम म्हणजे L1. त्यानंतर किमती लॉक होतात.\n4. Excel फाइलसाठी “तुलनात्मक तक्ता डाउनलोड करा” दाबा.",
    },
  },
];
