/* Aarogyam — Modular Multilingual Locale Registry & Dynamic Loader
   Supports English + all 22 Eighth Schedule Indian languages (23 total).
   Adding a new language:
   1. Create static/locales/<code>.js matching the key structure of static/locales/en.js.
   2. Add an entry to LANGUAGES below (add to RTL_LOCALES if right-to-left).
   3. Add regional search aliases in SEARCH_ALIASES if helpful.
   4. Run: node validate_i18n.mjs to verify 100% key coverage.
   Note: Locale code ONLY is saved in localStorage. Zero patient data is sent to external translators. */

export const RTL_LOCALES = new Set(["ur", "ks", "sd"]);

const STORAGE_KEY = "aarogyam_lang";

export const LANGUAGES = [
  { code: "en", name: "English", rtl: false },
  { code: "hi", name: "हिन्दी", rtl: false },
  { code: "as", name: "অসমীয়া", rtl: false },
  { code: "bn", name: "বাংলা", rtl: false },
  { code: "brx", name: "बड़ो · Bodo", rtl: false },
  { code: "doi", name: "डोगरी", rtl: false },
  { code: "gu", name: "ગુજરાતી", rtl: false },
  { code: "kn", name: "ಕನ್ನಡ", rtl: false },
  { code: "ks", name: "کٲشُر", rtl: true },
  { code: "kok", name: "कोंकणी", rtl: false },
  { code: "mai", name: "मैथिली", rtl: false },
  { code: "ml", name: "മലയാളം", rtl: false },
  { code: "mni", name: "মৈতৈলোন্ · Manipuri", rtl: false },
  { code: "mr", name: "मराठी", rtl: false },
  { code: "ne", name: "नेपाली", rtl: false },
  { code: "or", name: "ଓଡ଼ିଆ", rtl: false },
  { code: "pa", name: "ਪੰਜਾਬੀ", rtl: false },
  { code: "sa", name: "संस्कृतम्", rtl: false },
  { code: "sat", name: "ᱥᱟᱱᱛᱟᱲᱤ · Santali", rtl: false },
  { code: "sd", name: "سنڌي", rtl: true },
  { code: "ta", name: "தமிழ்", rtl: false },
  { code: "te", name: "తెలుగు", rtl: false },
  { code: "ur", name: "اردو", rtl: true },
];

export const CITIES = [
  { id: "bhopal", labelKey: "ui.city_bhopal", supported: true, state: "MP" },
  { id: "indore", labelKey: "ui.city_indore", supported: false, state: "MP" },
  { id: "jabalpur", labelKey: "ui.city_jabalpur", supported: false, state: "MP" },
  { id: "jaipur", labelKey: "ui.city_jaipur", supported: false, state: "OTHER" },
  { id: "lucknow", labelKey: "ui.city_lucknow", supported: false, state: "OTHER" },
  { id: "nagpur", labelKey: "ui.city_nagpur", supported: false, state: "OTHER" },
  { id: "other", labelKey: "ui.city_other", supported: false, state: "OTHER" },
];

// Regional-script & Hinglish aliases mapped to canonical catalogue terms (client-side only)
export const SEARCH_ALIASES = {
  // Hindi / Devanagari family (hi, mr, ne, mai, doi, kok, sa, brx)
  "सीबीसी": "cbc",
  "ईसीजी": "ecg",
  "एचबीए1सी": "hba1c",
  "शुगर": "glucose",
  "शर्करा": "glucose",
  "मधुमेह": "hba1c",
  "अल्ट्रासाउंड": "ultrasound",
  "सोनोग्राफी": "ultrasound",
  "सीटी स्कैन": "ct",
  "सीटी": "ct",
  "इको": "echo",
  "एक्स-रे": "x-ray",
  "एक्स रे": "x-ray",
  "छाती": "chest",
  "आँख": "ophthalmology",
  "आंख": "ophthalmology",
  "नेत्र": "ophthalmology",
  "डोळे": "ophthalmology",
  "हृदय": "cardiology",
  "दिल": "cardiology",
  "हड्डी": "orthopaedics",
  "हाडे": "orthopaedics",
  "बच्चे": "paediatrics",
  "बाल": "paediatrics",
  "महिला": "gynaecology",
  "स्त्री": "gynaecology",
  "त्वचा": "dermatology",
  "अपेंडिक्स": "appendectomy",
  "हर्निया": "hernia",
  "पित्ताशय": "gallbladder",
  "मोतियाबिंद": "cataract",
  "मोतीबिंदू": "cataract",
  "प्रसव": "delivery",
  "कमरा": "room",
  "बेड": "room",
  "आईसीयू": "icu",
  "ओपीडी": "opd",
  "आयुष्मान": "pm-jay",
  "भोपाल": "bhopal",
  "रुग्णालय": "hospital",
  "अस्पताल": "hospital",
  "चिकित्सालय": "hospital",
  "इंदौर": "indore",
  "इन्द्रपुरी": "indrapuri",
  // Bengali / Assamese / Manipuri
  "হাসপাতাল": "hospital",
  "চিকিৎসালয়": "hospital",
  "এক্স-রে": "x-ray",
  "চোখ": "ophthalmology",
  "চকু": "ophthalmology",
  "হৃদযন্ত্র": "cardiology",
  "আল্ট্রাসাউন্ড": "ultrasound",
  "আয়ুষ্মান": "pm-jay",
  "হোস্পিতাল": "hospital",
  "মীত": "ophthalmology",
  // Gujarati
  "હોસ્પિટલ": "hospital",
  "આંખ": "ophthalmology",
  "એક્સ-રે": "x-ray",
  "હૃદય": "cardiology",
  "આયુષ્માન": "pm-jay",
  // Gurmukhi / Punjabi
  "ਹਸਪਤਾਲ": "hospital",
  "ਅੱਖ": "ophthalmology",
  "ਐਕਸ-ਰੇ": "x-ray",
  "ਦਿਲ": "cardiology",
  "ਆਯੁਸ਼ਮਾਨ": "pm-jay",
  // Odia
  "ଡାକ୍ତରଖାନା": "hospital",
  "ଆଖି": "ophthalmology",
  "ଏକ୍ସ-ରେ": "x-ray",
  "ହୃଦୟ": "cardiology",
  // Tamil
  "மருத்துவமனை": "hospital",
  "கண்": "ophthalmology",
  "எக்ஸ்-ரே": "x-ray",
  "இதயம்": "cardiology",
  "ஆயுஷ்மான்": "pm-jay",
  // Telugu
  "ఆసుపత్రి": "hospital",
  "కన్ను": "ophthalmology",
  "ఎక్స్-రే": "x-ray",
  "గుండె": "cardiology",
  "ఆయుష్మాన్": "pm-jay",
  // Kannada
  "ಆಸ್ಪತ್ರೆ": "hospital",
  "ಕಣ್ಣು": "ophthalmology",
  "ಎಕ್ಸ್-ರೇ": "x-ray",
  "ಹೃದಯ": "cardiology",
  // Malayalam
  "ആശുപത്രി": "hospital",
  "കണ്ണ്": "ophthalmology",
  "എക്സ്-റേ": "x-ray",
  "ഹൃദയം": "cardiology",
  // Santali (Ol Chiki)
  "ᱦᱟᱥᱯᱟᱛᱟᱞ": "hospital",
  "ᱢᱮᱫ": "ophthalmology",
  "ᱮᱠᱥ-ᱨᱮ": "x-ray",
  // Urdu / Sindhi / Kashmiri (RTL)
  "ہسپتال": "hospital",
  "اسپتال": "hospital",
  "آنکھ": "ophthalmology",
  "اکھ": "ophthalmology",
  "ایکس رے": "x-ray",
  "سی بی سی": "cbc",
  "ای سی جی": "ecg",
  "الٹراساؤنڈ": "ultrasound",
  "دل": "cardiology",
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

const _cache = new Map();
let _currentCode = "en";
let _enDict = null;

function isValidLocale(code) {
  return LANGUAGES.some((l) => l.code === code);
}

export function getLocaleMeta(code) {
  return LANGUAGES.find((l) => l.code === code) || LANGUAGES[0];
}

export function getSavedLocale() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && isValidLocale(saved)) return saved;
  } catch {
    // ignore storage errors (e.g., restricted browser context)
  }
  return "en";
}

function saveLocale(code) {
  try {
    localStorage.setItem(STORAGE_KEY, code);
  } catch {
    // ignore storage errors
  }
}

export async function loadLocale(code) {
  const safeCode = isValidLocale(code) ? code : "en";
  if (!_enDict) {
    const modEn = await import("./locales/en.js");
    _enDict = modEn.default;
    _cache.set("en", _enDict);
  }
  if (!_cache.has(safeCode)) {
    const mod = await import(`./locales/${safeCode}.js`);
    _cache.set(safeCode, mod.default);
  }
  _currentCode = safeCode;
  saveLocale(safeCode);
  return { code: safeCode, meta: getLocaleMeta(safeCode), dict: _cache.get(safeCode) };
}

function lookup(obj, path) {
  if (!obj) return undefined;
  const dot = path.indexOf(".");
  if (dot === -1) return obj[path];
  const head = path.slice(0, dot);
  const rest = path.slice(dot + 1);
  if (obj[head] && typeof obj[head] === "object") {
    if (Object.prototype.hasOwnProperty.call(obj[head], rest)) {
      return obj[head][rest];
    }
    return lookup(obj[head], rest);
  }
  return undefined;
}

function formatVars(str, vars) {
  if (!vars || typeof str !== "string") return str;
  return str.replace(/\{(\w+)\}/g, (_, k) => (vars[k] !== undefined ? String(vars[k]) : `{${k}}`));
}

export function t(path, vars) {
  const dict = _cache.get(_currentCode) || _enDict;
  const fullPath = path.includes(".") ? path : `ui.${path}`;
  let val = lookup(dict, fullPath);
  if (val === undefined) val = lookup(_enDict, fullPath);
  if (val === undefined) return path;
  return formatVars(String(val), vars);
}

export function tCat(key, fallback) {
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.cats?.[key] ?? _enDict?.cats?.[key] ?? fallback ?? key;
}

export function tUnit(key, fallback) {
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.units?.[key] ?? _enDict?.units?.[key] ?? fallback ?? key;
}

export function tService(serviceKey, fallback) {
  if (!serviceKey) return fallback ?? "";
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.services?.[serviceKey] ?? _enDict?.services?.[serviceKey] ?? fallback ?? serviceKey;
}

export function tSpecialty(name) {
  if (!name) return "";
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.specialties?.[name] ?? _enDict?.specialties?.[name] ?? name;
}

export function tFacility(name) {
  if (!name) return "";
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.facilities?.[name] ?? _enDict?.facilities?.[name] ?? name;
}

export function tBadge(badgeKey, fallback) {
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.badges?.[badgeKey] ?? _enDict?.badges?.[badgeKey] ?? fallback ?? badgeKey;
}

export function tReason(reasonCode, fallback) {
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.reasons?.[reasonCode] ?? _enDict?.reasons?.[reasonCode] ?? fallback ?? reasonCode;
}

export function tScheme(schemeId, field, fallback) {
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.schemes?.[schemeId]?.[field] ?? _enDict?.schemes?.[schemeId]?.[field] ?? fallback ?? "";
}

export function tGuide(key, fallback) {
  const dict = _cache.get(_currentCode) || _enDict;
  return dict?.guide?.[key] ?? _enDict?.guide?.[key] ?? fallback ?? "";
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
