/* Aarogyam — English & Hindi Locale Registry & Dynamic Loader
   Supports English (en) and Hindi (hi) with Hinglish search aliases.
   Only the UI locale code is stored in localStorage ('aarogyam_lang'). */

const STORAGE_KEY = "aarogyam_lang";

export const LANGUAGES = [
  { code: "en", name: "English" },
  { code: "hi", name: "हिन्दी" },
];

// Client-side Hindi & Hinglish aliases mapped to canonical catalogue search terms
export const SEARCH_ALIASES = {
  // Hindi (Devanagari)
  "सीबीसी": "cbc",
  "खून जांच": "cbc",
  "खून की जांच": "cbc",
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
  "हृदय": "cardiology",
  "दिल": "cardiology",
  "हड्डी": "orthopaedics",
  "बच्चे": "paediatrics",
  "शिशु": "paediatrics",
  "महिला": "gynaecology",
  "स्त्री": "gynaecology",
  "त्वचा": "dermatology",
  "अपेंडिक्स": "appendectomy",
  "हर्निया": "hernia",
  "पित्ताशय": "gallbladder",
  "मोतियाबिंद": "cataract",
  "प्रसव": "delivery",
  "कमरा": "room",
  "बेड": "room",
  "आईसीयू": "icu",
  "ओपीडी": "opd",
  "आयुष्मान": "pm-jay",
  "अस्पताल": "hospital",
  "भोपाल": "bhopal",
  "इंदौर": "indore",
  "इन्दौर": "indore",
  "जबलपुर": "jabalpur",
  "ग्वालियर": "gwalior",
  "उज्जैन": "ujjain",
  "सागर": "sagar",
  "रीवा": "rewa",
  "सतना": "satna",
  "रतलाम": "ratlam",
  "देवास": "dewas",
  "शहडोल": "shahdol",
  "इन्द्रपुरी": "indrapuri",
  // Hinglish / common misspellings
  "aankh": "ophthalmology",
  "ankh": "ophthalmology",
  "haddi": "orthopaedics",
  "dil": "cardiology",
  "hart": "cardiology",
  "hert": "cardiology",
  "bukhar": "medicine",
  "jaanch": "test",
  "janch": "test",
  "tst": "test",
  "dawai": "medicine",
  "sarkari": "government",
  "hosptl": "hospital",
  "hsptl": "hospital",
  "hospitl": "hospital",
  "bhopl": "bhopal",
  "indor": "indore",
  "gwalyor": "gwalior",
  "jblpur": "jabalpur",
  "ujjn": "ujjain",
  "ayusman": "pm-jay",
  "motiabind": "cataract",
  "motiabnd": "cataract",
  "suger": "glucose",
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
    // ignore restricted storage
  }
  return "en";
}

function saveLocale(code) {
  try {
    localStorage.setItem(STORAGE_KEY, code);
  } catch {
    // ignore restricted storage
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

let synthetic = false;
export function setSyntheticMode(enabled) {
  synthetic = Boolean(enabled);
}

export function t(path, vars) {
  const dict = _cache.get(_currentCode) || _enDict;
  const fullPath = path.includes(".") ? path : `ui.${path}`;
  let val = (synthetic ? lookup(dict, "demo." + path) : undefined) ?? lookup(dict, fullPath);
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
