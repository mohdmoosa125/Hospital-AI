/* Aarogyam — Multilingual Locale Registry (English + all 22 Eighth Schedule Languages)
   Adding a new language:
   1. Append an entry to LANGUAGES (code, nativeLabel, navLabels[7], searchLabel, optional rtl: true).
   2. Optionally add overrides to STRINGS[code] — any omitted key falls back cleanly to English.
   3. Add search aliases in SEARCH_ALIASES if needed.
   Note: Medical & official scheme text falls back to English until human translation review is complete. */

export const RTL_LOCALES = new Set(["ur", "ks", "sd"]);

// [code, nativeName, home, schemes, estimator, compare, hospitals, plan, search]
export const LANGUAGES = [
  ["en", "English", "Home", "Yojana Portal", "Kharch Anuman", "Tulna", "Aspataal", "My Plan", "Search"],
  ["hi", "हिन्दी", "मुखपृष्ठ", "योजना पोर्टल", "खर्च अनुमान", "तुलना", "अस्पताल", "मेरी योजना", "खोजें"],
  ["as", "অসমীয়া", "মুখ্য পৃষ্ঠা", "আঁচনি", "খৰচৰ অনুমান", "তুলনা", "চিকিৎসালয়", "মোৰ পৰিকল্পনা", "সন্ধান"],
  ["bn", "বাংলা", "প্রথম পাতা", "প্রকল্প", "খরচের হিসাব", "তুলনা", "হাসপাতাল", "আমার পরিকল্পনা", "খুঁজুন"],
  ["brx", "बड़ो · Bodo", "गाहाय बिलाइ", "बिथांखि", "खरसानि अनुमान", "रुजुनाय", "देहा फाहामसालि", "आंनि बिथांखि", "नागिर"],
  ["doi", "डोगरी", "मुख पन्ना", "योजनां", "खर्चे दा अंदाज़ा", "तुलना", "अस्पताल", "मेरी योजना", "तुप्पो"],
  ["gu", "ગુજરાતી", "મુખ્ય પૃષ્ઠ", "યોજનાઓ", "ખર્ચનો અંદાજ", "સરખામણી", "હોસ્પિટલ", "મારી યોજના", "શોધો"],
  ["kn", "ಕನ್ನಡ", "ಮುಖಪುಟ", "ಯೋಜನೆಗಳು", "ವೆಚ್ಚದ ಅಂದಾಜು", "ಹೋಲಿಕೆ", "ಆಸ್ಪತ್ರೆಗಳು", "ನನ್ನ ಯೋಜನೆ", "ಹುಡುಕಿ"],
  ["ks", "کٲشُر", "گَرٕ", "سکیمہٕ", "خرچُک اندازٕ", "موازنہٕ", "ہسپتال", "میٛون پلان", "ژھانڈیو"],
  ["kok", "कोंकणी", "मुखेल पान", "येवजण्यो", "खर्चाचो अदमास", "तुळणा", "हॉस्पिटलां", "म्हजी येवजण", "सोद"],
  ["mai", "मैथिली", "मुखपृष्ठ", "योजना", "खर्चक अनुमान", "तुलना", "अस्पताल", "हमर योजना", "खोजू"],
  ["ml", "മലയാളം", "മുഖപ്പേജ്", "പദ്ധതികൾ", "ചെലവ് കണക്കാക്കുക", "താരതമ്യം", "ആശുപത്രികൾ", "എന്റെ പദ്ധതി", "തിരയുക"],
  ["mni", "মৈতৈলোন্ · Manipuri", "য়ুম", "থৌরাং", "চাংদম", "চাংদম্নবা", "হোস্পিতাল", "ঐগী থৌরাং", "থিবা"],
  ["mr", "मराठी", "मुखपृष्ठ", "योजना", "खर्चाचा अंदाज", "तुलना", "रुग्णालये", "माझी योजना", "शोधा"],
  ["ne", "नेपाली", "गृहपृष्ठ", "योजनाहरू", "खर्च अनुमान", "तुलना", "अस्पताल", "मेरो योजना", "खोज्नुहोस्"],
  ["or", "ଓଡ଼ିଆ", "ମୂଳ ପୃଷ୍ଠା", "ଯୋଜନା", "ଖର୍ଚ୍ଚ ଆକଳନ", "ତୁଳନା", "ଡାକ୍ତରଖାନା", "ମୋ ଯୋଜନା", "ଖୋଜନ୍ତୁ"],
  ["pa", "ਪੰਜਾਬੀ", "ਮੁੱਖ ਪੰਨਾ", "ਯੋਜਨਾਵਾਂ", "ਖਰਚੇ ਦਾ ਅੰਦਾਜ਼ਾ", "ਤੁਲਨਾ", "ਹਸਪਤਾਲ", "ਮੇਰੀ ਯੋਜਨਾ", "ਖੋਜੋ"],
  ["sa", "संस्कृतम्", "मुखपृष्ठम्", "योजनाः", "व्ययानुमानम्", "तुलना", "चिकित्सालयाः", "मम योजना", "अन्वेषणम्"],
  ["sat", "ᱥᱟᱱᱛᱟᱲᱤ · Santali", "ᱚᱲᱟᱜ", "ᱡᱚᱡᱚᱱᱟ", "ᱠᱷᱚᱨᱚᱪ ᱟᱱᱢᱟᱱ", "ᱛᱩᱞᱟᱹ", "ᱦᱟᱥᱯᱟᱛᱟᱞ", "ᱤᱧᱟᱜ ᱡᱚᱡᱚᱱᱟ", "ᱥᱮᱸᱫᱽᱨᱟ"],
  ["sd", "سنڌي", "مک صفحو", "اسڪيمون", "خرچ جو اندازو", "ڀيٽ", "اسپتالون", "منهنجو منصوبو", "ڳوليو"],
  ["ta", "தமிழ்", "முகப்பு", "திட்டங்கள்", "செலவு மதிப்பீடு", "ஒப்பிடுக", "மருத்துவமனைகள்", "என் திட்டம்", "தேடு"],
  ["te", "తెలుగు", "ముఖపుట", "పథకాలు", "ఖర్చు అంచనా", "పోల్చండి", "ఆసుపత్రులు", "నా ప్రణాళిక", "వెతకండి"],
  ["ur", "اردو", "صفحۂ اول", "اسکیمیں", "اخراجات کا تخمینہ", "موازنہ", "ہسپتال", "میرا منصوبہ", "تلاش کریں"],
].map(([code, name, home, schemes, estimator, compare, hospitals, plan, search]) => ({
  code,
  name,
  rtl: RTL_LOCALES.has(code),
  labels: { home, schemes, estimator, compare, hospitals, plan, search },
}));

export const STRINGS = {
  en: {
    skip_link: "Skip to main content",
    pilot_bar: "India · Independent public-information platform",
    brand_title: "Aarogyam",
    brand_sub: "Health Services Navigator",
    city_label: "City",
    emergency: "Emergency 112",
    nav_assistant: "Assistant",
    hero_kicker: "HEALTH SERVICES · INDIA",
    hero_h1_a: "Find care.",
    hero_h1_b: "Plan your costs.",
    hero_intro:
      "India-wide scheme discovery with special focus on Tier 2 and Tier 3 cities. Verified hospital listings and cost estimates currently cover Bhopal.",
    search_placeholder: "Search hospitals, tests, symptoms navigation or schemes",
    search_aria: "Search healthcare services",
    card_schemes_sub: "Explore financial aid",
    card_est_sub: "Tests & treatment",
    card_cmp_sub: "Side by side",
    card_hosp_sub: "Find a specialist",
    panel_schemes: "Health schemes",
    panel_costs: "Test costs in Bhopal",
    view_all: "View all →",
    estimate_link: "Estimate →",
    price_note: "Indicative published ranges. Select a test to view its source and exclusions.",
    asst_entry_title: "Ask the English / Hindi Navigator",
    asst_entry_sub: "Guided retrieval over Bhopal sources, schemes, and specialties. No diagnoses or prescriptions.",
    asst_entry_btn: "Open Assistant",
    plan_entry_title: "My Plan & Reminders",
    plan_entry_sub: "Save standalone estimates, track planned vs paid expenses, and set private due reminders.",
    plan_entry_btn: "Open My Plan",
    footer_text:
      "Independent prototype · No government affiliation or endorsement · Confirm services, prices and eligibility directly before visiting. Plans clear on refresh.",
    fallback_en: "",
    fallback_hi:
      "आधिकारिक योजनाओं का विस्तृत विवरण और कुछ अस्पताल नाम अंग्रेज़ी में हैं। पूर्ण चिकित्सीय अनुवाद हेतु मानव समीक्षा आवश्यक है।",
    fallback_other: (name) =>
      `${name} navigation preview · Official details, medical terms and provider listings fall back to English. Human translation review is required before claiming full medical accuracy.`,
    unsupported_title: (city) => `Hospital and price data for ${city} is not yet available`,
    unsupported_body:
      "Aarogyam aims to serve Tier 2 and Tier 3 cities across India, and currently provides verified facility and cost records for Bhopal only. National health schemes remain available to review below. We never invent local hospitals, distances or prices.",
    unsupported_switch: "Switch back to Bhopal",
    emerg_title: "Emergency Help — Call 112 (India ERSS)",
    emerg_body:
      "For severe breathing difficulty, sudden vision loss, chest pain, unconsciousness or heavy bleeding, call 112 immediately or go to the nearest emergency department. Routine cost guidance is paused.",
    yojana_title: "Yojana Portal — Health Assistance Schemes",
    yojana_sub: "National programmes and Madhya Pradesh routes are shown separately. Never guarantees benefits or deducts from hospital bills.",
    kharch_title: "Kharch Anuman — Medical Cost Estimator",
    kharch_sub: "Keep city ranges, named provider fees and government reimbursement schedules strictly separate. Double-counting is blocked automatically.",
    tulna_title: "Tulna — Compare Facilities Side by Side",
    tulna_sub: "Compare 2 or 3 Bhopal facilities for one service. Unknown fees never count as zero.",
    aspataal_title: "Aspataal — Bhopal Hospital & Doctor Directory",
    aspataal_sub: "Search by doctor, locality, specialty or service. No invented distances, appointment slots or ratings.",
    asst_title: "English / Hindi Care Assistant",
    asst_sub: "Matched against verified navigation cards and linked Bhopal records. No diagnoses, prescriptions or test selection.",
    plan_title: "My Plan — Care Schedule & Expenses",
    plan_sub: "Stored only inside this browser tab after you opt in. Clears immediately on refresh or Reset.",
    national_schemes: "National Schemes (All India)",
    mp_schemes: "Madhya Pradesh State Routes",
    pmjay_note: "PM-JAY family routes share rules — do not add the base ₹5,00,000 limit more than once.",
  },
  hi: {
    skip_link: "मुख्य सामग्री पर जाएँ",
    pilot_bar: "भारत · स्वतंत्र जन-सूचना मंच",
    brand_title: "आरोग्यम",
    brand_sub: "स्वास्थ्य सेवा मार्गदर्शक",
    city_label: "शहर",
    emergency: "आपातकाल 112",
    nav_assistant: "सहायक",
    hero_kicker: "स्वास्थ्य सेवाएँ · भारत",
    hero_h1_a: "सेवा खोजें।",
    hero_h1_b: "खर्च समझें।",
    hero_intro:
      "भारत-स्तरीय स्वास्थ्य योजनाओं की जानकारी, विशेष रूप से टियर 2 और टियर 3 शहरों के लिए। अस्पतालों की सत्यापित सूची और खर्च अनुमान अभी भोपाल के लिए उपलब्ध हैं।",
    search_placeholder: "अस्पताल, जाँच, विभाग या योजना खोजें",
    search_aria: "स्वास्थ्य सेवाएँ खोजें",
    card_schemes_sub: "सहायता और पात्रता",
    card_est_sub: "जाँच और इलाज",
    card_cmp_sub: "आमने-सामने तुलना",
    card_hosp_sub: "विशेषज्ञ और पता",
    panel_schemes: "स्वास्थ्य योजनाएँ",
    panel_costs: "भोपाल में जाँच शुल्क",
    view_all: "सभी देखें →",
    estimate_link: "अनुमान →",
    price_note: "सांकेतिक प्रकाशित दायरे। स्रोत और शामिल/अतिरिक्त शुल्क देखने के लिए जाँच चुनें।",
    asst_entry_title: "अंग्रेज़ी / हिन्दी मार्गदर्शक सहायक",
    asst_entry_sub: "भोपाल के सत्यापित स्रोतों, योजनाओं और विभागों की खोज। कोई निदान या दवाई की सलाह नहीं।",
    asst_entry_btn: "सहायक खोलें",
    plan_entry_title: "मेरी योजना और रिमाइंडर",
    plan_entry_sub: "अनुमान सहेजें, खर्च ट्रैक करें और निजी तारीख रिमाइंडर रखें।",
    plan_entry_btn: "मेरी योजना खोलें",
    footer_text:
      "स्वतंत्र प्रोटोटाइप · किसी सरकारी संस्था से संबद्ध नहीं। जाने से पहले शुल्क, सेवा और पात्रता की पुष्टि करें। रिफ्रेश पर योजना मिट जाएगी।",
    fallback_en: "",
    fallback_hi:
      "कुछ आधिकारिक योजना विवरण और अस्पतालों के नाम मूल अंग्रेज़ी स्रोत में हैं। पूर्ण चिकित्सीय अनुवाद हेतु मानव समीक्षा आवश्यक है।",
    unsupported_title: (city) => `${city} के लिए अस्पताल और शुल्क डेटा अभी उपलब्ध नहीं है`,
    unsupported_body:
      "आरोग्यम भारत के टियर 2 और टियर 3 शहरों तक पहुँचने का लक्ष्य रखता है, और अभी केवल भोपाल के सत्यापित अस्पताल व खर्च रिकॉर्ड उपलब्ध हैं। राष्ट्रीय योजनाएँ नीचे देखी जा सकती हैं। हम कभी काल्पनिक डेटा नहीं दिखाते।",
    unsupported_switch: "भोपाल पर वापस जाएँ",
    emerg_title: "आपातकालीन सहायता — 112 कॉल करें (ERSS भारत)",
    emerg_body:
      "सांस लेने में तकलीफ, अचानक दिखना बंद होना, सीने में तेज दर्द, बेहोशी या अत्यधिक रक्तस्राव होने पर तुरंत 112 पर कॉल करें। नियमित कीमतें रोक दी गई हैं।",
    yojana_title: "योजना पोर्टल — स्वास्थ्य सहायता योजनाएँ",
    yojana_sub: "राष्ट्रीय योजनाएँ और मध्य प्रदेश की योजनाएँ अलग दिखाई गई हैं। पात्रता की गारंटी नहीं दी जाती।",
    kharch_title: "खर्च अनुमान — चिकित्सा लागत अनुमान",
    kharch_sub: "शहर का दायरा, अस्पताल शुल्क और सरकारी संदर्भ दरें अलग रखी जाती हैं। दोहरी गिनती रोकी जाती है।",
    tulna_title: "तुलना — अस्पतालों की आमने-सामने तुलना",
    tulna_sub: "एक सेवा के लिए 2 या 3 भोपाल अस्पतालों की तुलना करें। अज्ञात शुल्क कभी शून्य नहीं माना जाता।",
    aspataal_title: "अस्पताल — भोपाल अस्पताल और डॉक्टर निर्देशिका",
    aspataal_sub: "डॉक्टर, क्षेत्र, विभाग या सेवा से खोजें। कोई काल्पनिक दूरी, स्लॉट या रेटिंग नहीं।",
    asst_title: "अंग्रेज़ी / हिन्दी केयर सहायक",
    asst_sub: "सत्यापित कार्ड और भोपाल रिकॉर्ड से उत्तर। कोई निदान या दवाई की सलाह नहीं।",
    plan_title: "मेरी योजना — विज़िट और खर्च",
    plan_sub: "सहमति के बाद केवल इस ब्राउज़र टैब में सुरक्षित रहता है। रिफ्रेश या रीसेट पर मिट जाता है।",
    national_schemes: "राष्ट्रीय योजनाएँ (संपूर्ण भारत)",
    mp_schemes: "मध्य प्रदेश राज्य योजनाएँ",
    pmjay_note: "PM-JAY परिवार की योजनाएँ एक ही नियम साझा करती हैं — मूल ₹5,00,000 सीमा दो बार न जोड़ें।",
  },
};

// Supported & preview cities (default: Bhopal; unsupported cities show honest coverage notice + official links)
export const CITIES = [
  { id: "bhopal", label: "Bhopal, MP", supported: true, state: "MP" },
  { id: "indore", label: "Indore, MP (Coming soon)", supported: false, state: "MP" },
  { id: "jabalpur", label: "Jabalpur, MP (Coming soon)", supported: false, state: "MP" },
  { id: "jaipur", label: "Jaipur, RJ (Coming soon)", supported: false, state: "OTHER" },
  { id: "lucknow", label: "Lucknow, UP (Coming soon)", supported: false, state: "OTHER" },
  { id: "nagpur", label: "Nagpur, MH (Coming soon)", supported: false, state: "OTHER" },
  { id: "other", label: "Other city in India", supported: false, state: "OTHER" },
];

// Regional-script & local search aliases mapped to canonical terms for client-side catalogue filtering
export const SEARCH_ALIASES = {
  // Hindi / Devanagari
  "सीबीसी": "cbc",
  "ईसीजी": "ecg",
  "एचबीए1सी": "hba1c",
  "शुगर": "glucose",
  "अल्ट्रासाउंड": "ultrasound",
  "सीटी स्कैन": "ct",
  "इको": "echo",
  "एक्स-रे": "x-ray",
  "एक्स रे": "x-ray",
  "छाती": "chest",
  "आँख": "ophthalmology",
  "आंख": "ophthalmology",
  "नेत्र": "ophthalmology",
  "हृदय": "cardiology",
  "दिल": "cardiology",
  "हड्डी": "orthopaedics",
  "बच्चे": "paediatrics",
  "महिला": "gynaecology",
  "त्वचा": "dermatology",
  "अपेंडिक्स": "appendectomy",
  "हर्निया": "hernia",
  "पित्ताशय": "gallbladder",
  "मोतियाबिंद": "cataract",
  "प्रसव": "delivery",
  "कमरा": "room",
  "आईसीयू": "icu",
  "ओपीडी": "opd",
  "आयुष्मान": "pm-jay",
  "भोपाल": "bhopal",
  // Bengali / Assamese
  "হাসপাতাল": "hospital",
  "চিকিৎসালয়": "hospital",
  "এক্স-রে": "x-ray",
  "চোখ": "ophthalmology",
  // Gujarati
  "હોસ્પિટલ": "hospital",
  "આંખ": "ophthalmology",
  // Tamil
  "மருத்துவமனை": "hospital",
  "கண்": "ophthalmology",
  // Telugu
  "ఆసుపత్రి": "hospital",
  "కన్ను": "ophthalmology",
  // Kannada
  "ಆಸ್ಪತ್ರೆ": "hospital",
  // Malayalam
  "ആശുപത്രി": "hospital",
  // Marathi / Nepali / Konkani
  "रुग्णालय": "hospital",
  // Punjabi
  "ਹਸਪਤਾਲ": "hospital",
  // Odia
  "ଡାକ୍ତରଖାନା": "hospital",
  // Urdu / Sindhi / Kashmiri (RTL)
  "ہسپتال": "hospital",
  "اسپتال": "hospital",
  "آنکھ": "ophthalmology",
  "ایکس رے": "x-ray",
  "سی بی سی": "cbc",
  "آیوشمان": "pm-jay",
  // Hinglish
  "aankh": "ophthalmology",
  "haddi": "orthopaedics",
  "dil": "cardiology",
  "bukhar": "medicine",
  "jaanch": "test",
  "dawai": "medicine",
  "sarkari": "government",
};

export function getLocaleMeta(code) {
  return LANGUAGES.find((l) => l.code === code) || LANGUAGES[0];
}

export function tr(code, key, ...args) {
  const dict = STRINGS[code] || STRINGS.en;
  const val = dict[key] !== undefined ? dict[key] : STRINGS.en[key];
  return typeof val === "function" ? val(...args) : val ?? key;
}

export function expandSearchTerm(raw) {
  const q = String(raw || "").trim().toLowerCase();
  if (!q) return "";
  if (SEARCH_ALIASES[q]) return SEARCH_ALIASES[q];
  for (const [alias, canonical] of Object.entries(SEARCH_ALIASES)) {
    if (q.includes(alias)) return canonical;
  }
  return q;
}
