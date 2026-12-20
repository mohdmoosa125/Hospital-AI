/* Aarogyam (आरोग्यम) — Live Application Controller
   Connects strictly to the existing FastAPI backend (/api/catalog, /api/schemes,
   /api/estimate, /api/compare, /api/guide). No mock data or prototype logic. */

import { CITIES, LANGUAGES, expandSearchTerm, getLocaleMeta, tr } from "./i18n.js";

const HOME_COST_IDS = ["BPL-CBC", "BPL-ECG", "BPL-HBA1C", "BPL-LFT"];
const HOME_SCHEME_IDS = ["PMJAY", "PMJAY_70", "JSSK"];
const MP_SCHEME_IDS = new Set(["MP_NIRAMAYAM", "MP_RBSK"]);

const CATEGORY_LABELS = {
  government_hospital: "Government Hospital",
  hospital: "Hospital",
  eye_hospital: "Eye Hospital",
  clinic: "Clinic",
  diagnostic_centre: "Diagnostic Centre",
};

const PRIORITY_WEIGHTS = {
  balanced: { features: 4, locality: 3, budget: 2, distance: 1 },
  services: { features: 8, locality: 2, budget: 2, distance: 1 },
  area: { features: 2, locality: 8, budget: 2, distance: 1 },
  budget: { features: 2, locality: 2, budget: 8, distance: 1 },
  distance: { features: 2, locality: 2, budget: 2, distance: 8 },
};

const FRIENDLY_SERVICES = {
  XR_CHEST_PA: "Chest X-ray (PA view)",
  XR_CHEST_AP_LAT: "Chest X-ray (AP and lateral)",
  OPD: "Standard outpatient consultation",
  OPD_INTERNAL: "Internal Medicine consultation",
  OPD_FAMILY: "Family Medicine consultation",
  OPD_NEURO: "Neurology consultation",
  CBC: "Complete blood count (CBC)",
  ECG: "Electrocardiogram (ECG)",
  USG: "Ultrasound",
};

const HINDI_PROC_NAMES = {
  "BPL-XR_CHEST_PA": "छाती एक्स-रे PA व्यू",
  "BPL-XR_CHEST_AP_LAT": "छाती एक्स-रे AP व लेटरल",
  "BPL-XR_KUB_ADULT": "वयस्क KUB एक्स-रे",
  "BPL-XR_ABDOMEN_3": "पेट का एक्स-रे (3 व्यू)",
  "BPL-CBC": "पूर्ण रक्त गणना (CBC)",
  "BPL-ECG": "ईसीजी (ECG)",
  "BPL-HBA1C": "एचबीए1सी (HbA1c)",
  "BPL-GLUCOSE": "रक्त शर्करा",
  "BPL-LIPIDS": "लिपिड प्रोफाइल",
  "BPL-LFT": "लिवर फंक्शन पैनल",
  "BPL-USG": "अल्ट्रासाउंड",
  "BPL-CT": "सीटी स्कैन",
  "BPL-ECHO": "इकोकार्डियोग्राम",
  "BPL-APP": "अपेंडिक्स सर्जरी",
  "BPL-HERNIA": "हर्निया सर्जरी",
  "BPL-CHOLE": "पित्ताशय की सर्जरी",
  "BPL-CATARACT": "मोतियाबिंद ऑपरेशन",
  "BPL-DEL_V": "सामान्य प्रसव",
  "BPL-DEL_C": "सिजेरियन प्रसव",
  "BPL-PHYSIO": "फिजियोथेरेपी",
  "BPL-ER": "आपातकालीन विभाग मूल शुल्क",
  "BPL-ROOM": "अस्पताल का बेड (मिश्रित श्रेणियाँ)",
  "BPL-PRIVATE": "निजी वार्ड",
  "BPL-ICU": "आईसीयू (ICU)",
  "RK-OPD": "सामान्य ओपीडी परामर्श (आर.के. हॉस्पिटल)",
  "RK-XR_CHEST_PA": "छाती एक्स-रे PA व्यू (आर.के. हॉस्पिटल)",
};

const HINDI_SCHEME_TITLES = {
  PMJAY: "आयुष्मान भारत PM-JAY",
  MP_NIRAMAYAM: "आयुष्मान भारत निरामयम · मध्य प्रदेश",
  PMJAY_70: "आयुष्मान वय वंदना (70+)",
  JSSK: "जननी शिशु सुरक्षा कार्यक्रम (JSSK)",
  MP_RBSK: "राष्ट्रीय बाल स्वास्थ्य कार्यक्रम · मध्य प्रदेश",
};

const state = {
  locale: "en",
  cityId: "bhopal",
  activeTab: "home",
  catalog: null,
  schemesData: null,
  selectedCompareIds: [],
  estimatorLines: [],
  lastEstimate: null,
  lastIntent: null,
  distancesKm: {},
  consentGranted: false,
  planItems: [],
};

// --- Utilities ---

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeUrl(url) {
  if (!url) return "#";
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : "#";
  } catch {
    return "#";
  }
}

function fmtINR(num) {
  if (num === null || num === undefined || Number.isNaN(Number(num))) return "Unknown";
  return "₹" + Math.round(Number(num)).toLocaleString("en-IN");
}

function fmtRange(p) {
  if (p.typical_cost !== null && p.typical_cost !== undefined) return fmtINR(p.typical_cost);
  if (p.minimum_cost !== null && p.maximum_cost !== null) {
    return p.minimum_cost === p.maximum_cost
      ? fmtINR(p.minimum_cost)
      : `${fmtINR(p.minimum_cost)} – ${fmtINR(p.maximum_cost)}`;
  }
  return "Unknown";
}

function procLabel(p) {
  if (state.locale === "hi" && HINDI_PROC_NAMES[p.procedure_id]) return HINDI_PROC_NAMES[p.procedure_id];
  return p.procedure_name;
}

function schemeLabel(s) {
  if (state.locale === "hi" && HINDI_SCHEME_TITLES[s.scheme_id]) return HINDI_SCHEME_TITLES[s.scheme_id];
  if (s.scheme_id === "PMJAY") return "Ayushman Bharat PM-JAY";
  if (s.scheme_id === "PMJAY_70") return "Ayushman Vay Vandana (70+)";
  if (s.scheme_id === "MP_NIRAMAYAM") return "Ayushman Bharat Niramayam · MP";
  if (s.scheme_id === "JSSK") return "Janani Shishu Suraksha Karyakram";
  if (s.scheme_id === "MP_RBSK") return "Child Health Programme (RBSK) · MP";
  return s.scheme_name;
}

function stripInternalIds(text) {
  return String(text || "")
    .replace(/\s*\(H\d{2}\)/g, "")
    .replace(/\s*\((?:RK|BPL|PMJAY|CGHS|DEL|H\d{2})-[A-Za-z0-9_-]+\)/g, "")
    .replace(/\b(?:CARD|ERSS)-[A-Za-z0-9_-]+\b/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

function cleanExcludeMessage(ex) {
  const isHi = state.locale === "hi";
  const en = {
    location_mismatch: "This rate is from a different city and cannot be included in a Bhopal estimate.",
    conflicting_snapshot: "Conflicting source figures were detected for this offer, so it is excluded until re-verified.",
    listing_only: "This is a diagnostic network listing without a verified branch fee and stays separate from totals.",
    reference_only: "Government reimbursement rates are shown for dated reference only and are never added to or deducted from your estimate.",
    scenario_mismatch: "City-wide ranges and named provider tariffs cannot be mixed in one subtotal. Estimate them separately.",
    provider_mismatch: "This tariff belongs to another hospital. Build separate estimates per provider.",
    alternative_service_conflict: "Only one option for the same consultation or service can be counted. Select one clinician.",
    package_room_overlap: "A standalone room charge cannot be added on top of a bundled or surgical package without itemized confirmation.",
    overlapping_room: "Only one room class can be selected per stay.",
    duplicate_line: "This line is already included. Adjust quantity instead of adding twice.",
    room_category_mismatch: "This room rate does not match the selected room category.",
  };
  if (!isHi && en[ex.reason_code]) return en[ex.reason_code];
  return stripInternalIds(isHi ? ex.reason_hi : ex.reason_en);
}

function kolkataTodayISO() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  return `${parts.find((p) => p.type === "year").value}-${parts.find((p) => p.type === "month").value}-${parts.find((p) => p.type === "day").value}`;
}

function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const rad = (d) => (d * Math.PI) / 180;
  const dLat = rad(lat2 - lat1);
  const dLon = rad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(dLon / 2) ** 2;
  return Math.round(R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)) * 10) / 10;
}

function currentCity() {
  return CITIES.find((c) => c.id === state.cityId) || CITIES[0];
}

function allPrices() {
  if (!state.catalog) return [];
  const pr = state.catalog.prices;
  return [
    ...(pr.provider_scenario || []),
    ...(pr.city_scenario || []),
    ...(pr.listing_only || []),
    ...(pr.reference_only || []),
    ...(pr.out_of_city_reference || []),
  ];
}

function priceById(pid) {
  return allPrices().find((p) => p.procedure_id === pid) || null;
}

async function apiFetch(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    let msg = "Request could not be completed. Please try again.";
    try {
      const body = await resp.json();
      if (body.detail && typeof body.detail === "string") msg = body.detail;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(msg);
  }
  return resp.json();
}

// --- Locale, Direction (RTL for ur, ks, sd), Font Size & City Scope ---

function applyFontSize(cls) {
  const root = document.documentElement;
  root.classList.remove("fs-sm", "fs-md", "fs-lg");
  root.classList.add(cls);
  document.getElementById("fs-dec").classList.toggle("active", cls === "fs-sm");
  document.getElementById("fs-reset").classList.toggle("active", cls === "fs-md");
  document.getElementById("fs-inc").classList.toggle("active", cls === "fs-lg");
}

function applyLocale(code) {
  state.locale = code;
  const meta = getLocaleMeta(code);
  const L = meta.labels;
  document.documentElement.lang = code;
  document.documentElement.dir = meta.rtl ? "rtl" : "ltr";

  // Update nav tabs & primary cards with selected Eighth Schedule language
  document.getElementById("nav-home").textContent = L.home;
  document.getElementById("nav-schemes").textContent = L.schemes;
  document.getElementById("nav-estimator").textContent = L.estimator;
  document.getElementById("nav-compare").textContent = L.compare;
  document.getElementById("nav-hospitals").textContent = L.hospitals;
  document.getElementById("nav-assistant").textContent = tr(code, "nav_assistant");
  document.getElementById("nav-plan").textContent = L.plan;
  document.getElementById("header-plan-label").textContent = L.plan;
  document.getElementById("hero-search-btn").textContent = L.search;

  document.getElementById("svc-schemes-title").textContent = L.schemes;
  document.getElementById("svc-estimator-title").textContent = L.estimator;
  document.getElementById("svc-compare-title").textContent = L.compare;
  document.getElementById("svc-hospitals-title").textContent = L.hospitals;

  // Update all translated data-t nodes (falls back cleanly to English)
  document.querySelectorAll("[data-t]").forEach((el) => {
    const key = el.dataset.t;
    el.textContent = tr(code, key);
  });
  document.getElementById("hero-search-input").placeholder = tr(code, "search_placeholder");

  // Visible English fallback banner for non-English locales
  const fb = document.getElementById("fallback-banner");
  if (code === "en") {
    fb.classList.add("hidden");
    fb.textContent = "";
  } else if (code === "hi") {
    fb.textContent = tr("hi", "fallback_hi");
    fb.classList.remove("hidden");
  } else {
    fb.textContent = tr("en", "fallback_other", meta.name);
    fb.classList.remove("hidden");
  }

  applyCityScope();
  renderHome();
  renderSchemes();
  populateEstimatorSelect();
  renderEstimate();
  renderHospitals();
  renderPlan();
}

function buildCoverageNoticeHtml(city) {
  return `
    <div class="notice notice-warn mb-2">
      <strong>${esc(tr(state.locale, "unsupported_title", city.label))}</strong>
      <p class="mt-1 mb-0">${esc(tr(state.locale, "unsupported_body"))}</p>
      <div class="wrap-row mt-2">
        <a class="btn-outline btn-sm" href="https://beneficiary.nha.gov.in/" target="_blank" rel="noopener noreferrer">NHA Beneficiary Portal ↗</a>
        <a class="btn-outline btn-sm" href="https://facility.abdm.gov.in/" target="_blank" rel="noopener noreferrer">ABDM Facility Registry ↗</a>
        <button type="button" class="btn-primary btn-sm" data-switch-bhopal>${esc(tr(state.locale, "unsupported_switch"))}</button>
      </div>
    </div>
  `;
}

function applyCityScope() {
  const city = currentCity();
  const unsupported = !city.supported;

  const banner = document.getElementById("coverage-banner");
  banner.classList.toggle("hidden", !unsupported);
  if (unsupported) {
    document.getElementById("coverage-title").textContent = tr(state.locale, "unsupported_title", city.label);
  }

  // Gate Bhopal-only interactive sections honestly — never fabricate data for other cities
  const map = [
    ["est-unsupported-slot", "est-main-area"],
    ["cmp-unsupported-slot", "cmp-main-area"],
    ["hosp-unsupported-slot", "hosp-main-area"],
  ];
  for (const [slotId, mainId] of map) {
    const slot = document.getElementById(slotId);
    const main = document.getElementById(mainId);
    if (unsupported) {
      slot.innerHTML = buildCoverageNoticeHtml(city);
      main.classList.add("hidden");
      slot.querySelectorAll("[data-switch-bhopal]").forEach((b) =>
        b.addEventListener("click", () => {
          state.cityId = "bhopal";
          document.getElementById("city-select").value = "bhopal";
          applyCityScope();
          renderHome();
        })
      );
    } else {
      slot.innerHTML = "";
      main.classList.remove("hidden");
    }
  }

  // Default Yojana region filter to National when non-MP city is chosen
  if (state.schemesData && city.state !== "MP") {
    document.getElementById("sch-region").value = "national";
  }
}

function switchTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll("nav.nav-list button").forEach((btn) => {
    const active = btn.dataset.tab === tab;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll("main .view").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `view-${tab}`);
  });
  if (tab === "compare" && currentCity().supported) runCompare();
  if (tab === "plan") renderPlan();
  if (tab === "home") renderHome();
  window.scrollTo({ top: 0 });
}

function updatePlanBadge() {
  const today = kolkataTodayISO();
  const openCount = state.planItems.filter((x) => !x.done).length;
  const dueCount = state.planItems.filter((x) => !x.done && x.dueISO <= today).length;
  const pill = document.getElementById("header-plan-count");
  pill.textContent = String(openCount);
  pill.classList.toggle("hidden", openCount === 0);

  const summaryEl = document.getElementById("home-plan-summary");
  if (!state.consentGranted) {
    summaryEl.textContent = tr(state.locale, "plan_entry_sub");
  } else if (!state.planItems.length) {
    summaryEl.textContent = state.locale === "hi"
      ? "आपकी योजना सक्रिय है। खर्च अनुमान से सेवा जोड़ें या नया रिमाइंडर बनाएं।"
      : "Your session plan is active. Save an estimate or add a reminder date.";
  } else {
    summaryEl.textContent = state.locale === "hi"
      ? `${openCount} सक्रिय कार्य (${dueCount} आज या देय)`
      : `${openCount} open item${openCount === 1 ? "" : "s"}${dueCount ? ` · ${dueCount} due` : ""}`;
  }
}

// --- 1. Home / Dashboard ---

function renderHome() {
  if (!state.catalog || !state.schemesData) return;
  updatePlanBadge();

  // Health schemes panel (3 highlighted national routes matching Aarogyam.html)
  const subsEn = {
    PMJAY: "Hospital care for eligible families",
    PMJAY_70: "Hospital cover for senior citizens aged 70+",
    JSSK: "Maternity and infant care at public facilities",
  };
  const subsHi = {
    PMJAY: "पात्र परिवारों के लिए अस्पताल में उपचार",
    PMJAY_70: "70 वर्ष या अधिक आयु के वरिष्ठ नागरिक",
    JSSK: "सरकारी संस्थानों में मातृ और शिशु सेवाएँ",
  };
  const homeIcons = [
    '<path d="M12 22C2 18 4 10 4 5l8-3 8 3c0 5 2 13-8 17M8 12l3 3 5-6"/>',
    '<path d="M8 5H4v16h16V5h-4M8 3h8v4H8zM8 13l3 3 5-5"/>',
    '<path d="M3 21h18M5 21V4h14v17M10 21v-5h4v5M10 9h4m-2-2v4"/>',
  ];

  const featured = HOME_SCHEME_IDS.map((id) => state.schemesData.schemes.find((s) => s.scheme_id === id)).filter(Boolean);
  document.getElementById("home-schemes-list").innerHTML = featured
    .map(
      (s, i) => `
      <button type="button" class="entry-row" data-open-scheme="${esc(s.scheme_id)}">
        <span class="flex">
          <span class="entry-icon" aria-hidden="true"><svg class="ico" viewBox="0 0 24 24">${homeIcons[i]}</svg></span>
          <span>
            <span class="entry-title">${esc(schemeLabel(s))}</span>
            <span class="entry-sub">${esc(state.locale === "hi" ? subsHi[s.scheme_id] : subsEn[s.scheme_id])}</span>
          </span>
        </span>
        <span aria-hidden="true">→</span>
      </button>
    `
    )
    .join("");

  document.querySelectorAll("[data-open-scheme]").forEach((b) =>
    b.addEventListener("click", () => {
      switchTab("schemes");
      document.getElementById(`scheme-card-${b.dataset.openScheme}`)?.scrollIntoView({ behavior: "auto" });
    })
  );

  // Test costs in Bhopal panel (live data; honest notice if unsupported city selected)
  const costsEl = document.getElementById("home-costs-list");
  if (!currentCity().supported) {
    costsEl.innerHTML = `<div class="notice notice-warn mt-1">${esc(tr(state.locale, "unsupported_title", currentCity().label))}. Switch back to Bhopal to view published local ranges.</div>`;
    return;
  }

  const rows = HOME_COST_IDS.map((id) => priceById(id)).filter(Boolean);
  costsEl.innerHTML = rows
    .map(
      (p) => `
      <button type="button" class="entry-row" data-home-est="${esc(p.procedure_id)}">
        <span class="entry-title">${esc(procLabel(p))}</span>
        <strong class="tabular">${fmtRange(p)}</strong>
      </button>
    `
    )
    .join("");

  document.querySelectorAll("[data-home-est]").forEach((b) =>
    b.addEventListener("click", () => {
      state.estimatorLines = [{ procedure_id: b.dataset.homeEst, qty: 1 }];
      runEstimate();
      switchTab("estimator");
    })
  );
}

// --- 2. Yojana Portal (Live /api/schemes) ---

function evalTriple(triple, profile) {
  const [field, op, expected] = triple;
  const val = profile[field];
  if (val === null || val === undefined || val === "") return "unknown";
  if (op === "eq") return val === expected ? "match" : "no_match";
  if (op === "gte") return Number(val) >= Number(expected) ? "match" : "no_match";
  if (op === "lte") return Number(val) <= Number(expected) ? "match" : "no_match";
  if (op === "in") return Array.isArray(expected) && expected.includes(val) ? "match" : "no_match";
  return "unknown";
}

function evalScheme(scheme, profile) {
  const rules = scheme.discover_all || [];
  if (!rules.length) return { status: "ask", note: "Check the official beneficiary list — income alone cannot confirm status." };
  const res = rules.map((t) => evalTriple(t, profile));
  if (res.includes("no_match")) return { status: "no_match", note: "Does not match the selected filters." };
  if (res.includes("unknown")) return { status: "ask", note: "Incomplete details — confirm officially on the portal." };
  return { status: "match", note: "Potentially relevant based on supplied filters. Not a benefit guarantee." };
}

function renderSchemeCard(s, profile, regionTag) {
  const ev = evalScheme(s, profile);
  const tagCls = ev.status === "match" ? "" : ev.status === "no_match" ? "tag-err" : "tag-warn";
  const tagTxt = ev.status === "match" ? "Potential match" : ev.status === "no_match" ? "Outside filter" : "Verify officially";
  return `
    <article class="panel" id="scheme-card-${esc(s.scheme_id)}">
      <div class="row mb-2">
        <span class="tag tag-info">${esc(regionTag)}</span>
        <span class="tag ${tagCls}">${esc(tagTxt)}</span>
      </div>
      <h3>${esc(schemeLabel(s))}</h3>
      <p class="note-sm mt-1">${esc(s.scheme_name)} · ${esc(ev.note)}</p>
      <p class="mt-2"><strong>Eligibility:</strong> ${esc(s.eligibility)}</p>
      <p class="mt-1"><strong>Benefits / Coverage:</strong> ${esc(s.coverage)}</p>
      <details class="disclosure mt-2">
        <summary>Exclusions, next steps &amp; sources</summary>
        <div class="disclosure-body stack-sm">
          <div><strong>Exclusions / check before applying:</strong>
            <ul class="mt-1 mb-0">${(s.exclusions || []).map((ex) => `<li>${esc(ex)}</li>`).join("")}</ul>
          </div>
          <div><strong>Next step:</strong> ${esc(s.next_step)}</div>
          <div class="note-sm">Source date: ${esc(s.source_date || "Unavailable")} · ${(s.source_urls || []).map((u, i) => `<a href="${safeUrl(u)}" target="_blank" rel="noopener noreferrer">Source ${i + 1} ↗</a>`).join(" · ")}</div>
        </div>
      </details>
      <div class="card-sep">
        <a class="btn-primary btn-sm" href="${safeUrl(s.verification_url)}" target="_blank" rel="noopener noreferrer">Official verification ↗</a>
      </div>
    </article>
  `;
}

function renderSchemes() {
  if (!state.schemesData) return;
  const region = document.getElementById("sch-region").value;
  const care = document.getElementById("sch-care").value || null;
  const ageStr = document.getElementById("sch-age").value;
  const cityState = currentCity().state === "MP" ? "MP" : region === "mp" ? "MP" : null;
  const profile = {
    state: cityState,
    age_years: ageStr === "" ? null : Number(ageStr),
    care,
  };

  const all = state.schemesData.schemes;
  const national = all.filter((s) => !MP_SCHEME_IDS.has(s.scheme_id));
  const mp = all.filter((s) => MP_SCHEME_IDS.has(s.scheme_id));

  const natBox = document.getElementById("schemes-national-section");
  const mpBox = document.getElementById("schemes-mp-section");

  if (region === "mp") {
    natBox.innerHTML = "";
  } else {
    natBox.innerHTML = `
      <div class="row mb-2">
        <h3>${esc(tr(state.locale, "national_schemes"))}</h3>
        <span class="tag tag-neutral">${esc(tr(state.locale, "pmjay_note"))}</span>
      </div>
      <div class="grid-3">${national.map((s) => renderSchemeCard(s, profile, "India · National")).join("")}</div>
    `;
  }

  if (region === "national") {
    mpBox.innerHTML = "";
  } else {
    mpBox.innerHTML = `
      <div class="row mb-2">
        <h3>${esc(tr(state.locale, "mp_schemes"))}</h3>
        <span class="tag tag-info">Madhya Pradesh</span>
      </div>
      <div class="grid-2">${mp.map((s) => renderSchemeCard(s, profile, "Madhya Pradesh")).join("")}</div>
    `;
  }
}

// --- 3. Kharch Anuman (Live /api/estimate) ---

function populateEstimatorSelect() {
  if (!state.catalog) return;
  const q = expandSearchTerm(document.getElementById("est-filter").value);
  const pr = state.catalog.prices;
  const match = (p) => {
    if (!q) return true;
    const hay = `${p.procedure_name} ${procLabel(p)} ${p.provider_name || ""} ${p.service_key} ${p.category}`.toLowerCase();
    return hay.includes(q);
  };

  const makeGroup = (label, list) => {
    const items = list.filter(match);
    if (!items.length) return "";
    return `<optgroup label="${esc(label)}">${items
      .map((p) => `<option value="${esc(p.procedure_id)}">${esc(procLabel(p))}${p.provider_name ? ` — ${esc(p.provider_name)}` : ""} (${fmtRange(p)} / ${esc(p.unit)})</option>`)
      .join("")}</optgroup>`;
  };

  const html =
    makeGroup("Named Hospital & Doctor Fees", pr.provider_scenario) +
    makeGroup("Bhopal City-Wide Estimated Ranges", pr.city_scenario) +
    makeGroup("Network Lab Listings (kept separate)", pr.listing_only) +
    makeGroup("Government Reimbursement Schedules (reference only)", pr.reference_only);

  document.getElementById("est-select").innerHTML = html || `<option value="">No matching service</option>`;

  // Separate CBC network panel
  document.getElementById("est-cbc-panel").innerHTML = pr.listing_only
    .map(
      (p) => `
      <div class="panel">
        <strong>${esc(p.provider_name)}</strong>
        <div class="total-amount tabular">${fmtRange(p)}</div>
        <p class="note-sm">${esc(p.scope_note)}</p>
        <div class="mt-2"><a href="${safeUrl(p.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a></div>
      </div>
    `
    )
    .join("");

  // Separate Govt reference table
  document.getElementById("est-ref-tbody").innerHTML = pr.reference_only
    .map(
      (p) => `
      <tr>
        <td class="mono">${esc(p.source_code || "—")}</td>
        <td>${esc(p.procedure_name)}</td>
        <td>${esc(p.provider_category)}${p.room_category ? ` · ${esc(p.room_category)}` : ""}</td>
        <td class="tabular"><strong>${fmtRange(p)}</strong> / ${esc(p.unit)}</td>
        <td>${esc(p.source_date || "Date unavailable")}</td>
        <td><a href="${safeUrl(p.source_url)}" target="_blank" rel="noopener noreferrer">PDF ↗</a></td>
      </tr>
    `
    )
    .join("");
}

async function runEstimate() {
  if (!state.estimatorLines.length) {
    state.lastEstimate = null;
    renderEstimate();
    return;
  }
  try {
    state.lastEstimate = await apiFetch("/api/estimate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        lines: state.estimatorLines,
        location: "Bhopal, Madhya Pradesh",
        scenario_type: "auto",
      }),
    });
    renderEstimate();
  } catch (err) {
    document.getElementById("est-results").innerHTML = `<div class="notice notice-err">${esc(err.message)}</div>`;
  }
}

function renderEstimate() {
  const valEl = document.getElementById("est-total-value");
  const lblEl = document.getElementById("est-basis-label");
  const noteEl = document.getElementById("est-total-note");
  const out = document.getElementById("est-results");
  const data = state.lastEstimate;

  if (!data || !state.estimatorLines.length) {
    valEl.textContent = "₹0";
    lblEl.textContent = "Estimated subtotal";
    noteEl.textContent = "Add a service to see source-backed pricing.";
    out.innerHTML = `<div class="panel"><p class="mb-0">No line items yet. Select a service above or open any test cost from the dashboard.</p></div>`;
    return;
  }

  valEl.textContent = data.subtotal ? data.subtotal.display : "Not totaled";
  lblEl.textContent =
    data.scenario_type === "provider_scenario"
      ? "Named provider estimate"
      : data.scenario_type === "city_scenario"
      ? "Bhopal city-wide estimate"
      : "Estimated subtotal";
  noteEl.textContent = data.is_partial
    ? "Partial subtotal — some items were kept out to avoid double-counting or mixing incompatible scopes."
    : "Indicative published amount. Confirm final inclusions directly before payment.";

  const warnHtml = (data.warnings || [])
    .map((w) => `<div class="notice notice-warn">${esc(state.locale === "hi" ? w.hi : w.en)}</div>`)
    .join("");

  const itemsHtml = data.items.length
    ? `
      <div class="panel">
        <h3 class="mb-2">Included line items</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Service</th><th>Qty / Days</th><th>Unit rate</th><th>Line total</th><th>Confidence &amp; source</th><th></th></tr></thead>
            <tbody>
              ${data.items
                .map(
                  (it) => `
                <tr>
                  <td>
                    <strong>${esc(procLabel(it))}</strong>
                    <div class="note-sm">${esc(it.scope_note || "")}</div>
                  </td>
                  <td>
                    <div class="qty-box">
                      <button type="button" data-est-dec="${esc(it.procedure_id)}" aria-label="Decrease quantity">−</button>
                      <span class="tabular">${esc(it.qty)}</span>
                      <button type="button" data-est-inc="${esc(it.procedure_id)}" aria-label="Increase quantity">+</button>
                    </div>
                  </td>
                  <td class="tabular">${esc(it.unit_display)} / ${esc(it.unit)}</td>
                  <td class="tabular"><strong>${esc(it.line_display)}</strong></td>
                  <td>
                    <span class="tag ${it.evidence.badge_key === "provider_tariff" ? "" : "tag-info"}">${esc(it.evidence.badge_label)}</span>
                    <div class="note-sm mt-1">${esc(it.evidence.source_date_display)} · <a href="${safeUrl(it.evidence.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a></div>
                  </td>
                  <td><button type="button" class="link-btn" data-est-rem="${esc(it.procedure_id)}">Remove</button></td>
                </tr>
              `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    `
    : "";

  const exclHtml = data.excluded_lines.length
    ? `
      <div class="panel">
        <h3 class="mb-2">Excluded / blocked items (not added to total)</h3>
        <div class="stack-sm">
          ${data.excluded_lines
            .map(
              (ex) => `
            <div class="notice ${ex.reason_code === "reference_only" ? "" : "notice-warn"} row">
              <div>
                <strong>${esc(ex.procedure_name)}</strong>
                <p class="mt-1 mb-0">${esc(cleanExcludeMessage(ex))}</p>
                <div class="note-sm mt-1">Published figure: ${esc(ex.unit_display)} · <a href="${safeUrl(ex.evidence.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a></div>
              </div>
              <button type="button" class="btn-outline btn-sm" data-est-rem="${esc(ex.procedure_id)}">Remove</button>
            </div>
          `
            )
            .join("")}
        </div>
      </div>
    `
    : "";

  const qHtml = (data.questions_to_ask || []).length
    ? `
      <details class="disclosure">
        <summary>Included &amp; unknown items — questions for the billing desk</summary>
        <div class="disclosure-body">
          <ul class="mt-0 mb-0">
            ${data.questions_to_ask.map((q) => `<li><strong>${esc(state.locale === "hi" ? q.hi : q.en)}</strong>${state.locale === "hi" ? "" : `<div class="note-sm">${esc(q.hi)}</div>`}</li>`).join("")}
          </ul>
        </div>
      </details>
    `
    : "";

  out.innerHTML = `${warnHtml}${itemsHtml}${exclHtml}${qHtml}`;

  document.querySelectorAll("[data-est-inc]").forEach((b) =>
    b.addEventListener("click", () => {
      const l = state.estimatorLines.find((x) => x.procedure_id === b.dataset.estInc);
      if (l && l.qty < 365) { l.qty++; runEstimate(); }
    })
  );
  document.querySelectorAll("[data-est-dec]").forEach((b) =>
    b.addEventListener("click", () => {
      const l = state.estimatorLines.find((x) => x.procedure_id === b.dataset.estDec);
      if (l && l.qty > 1) { l.qty--; runEstimate(); }
    })
  );
  document.querySelectorAll("[data-est-rem]").forEach((b) =>
    b.addEventListener("click", () => {
      state.estimatorLines = state.estimatorLines.filter((x) => x.procedure_id !== b.dataset.estRem);
      runEstimate();
    })
  );
}

// --- 4. Tulna (Live /api/compare with aligned comparison table) ---

async function runCompare() {
  const ids = [
    document.getElementById("cmp-h1").value,
    document.getElementById("cmp-h2").value,
    document.getElementById("cmp-h3").value,
  ].filter(Boolean);
  const uniq = [...new Set(ids)];
  const out = document.getElementById("cmp-output");

  if (uniq.length < 2) {
    out.innerHTML = `<div class="notice notice-warn">Select 2 or 3 distinct facilities to compare.</div>`;
    return;
  }

  const budgetRaw = document.getElementById("cmp-budget").value;
  const prio = document.getElementById("cmp-priority").value || "balanced";

  try {
    const res = await apiFetch("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        hospital_ids: uniq,
        service_key: document.getElementById("cmp-service").value || null,
        preferred_locality: document.getElementById("cmp-locality").value || null,
        budget_cap_inr: budgetRaw ? Number(budgetRaw) : null,
        weights: PRIORITY_WEIGHTS[prio] || PRIORITY_WEIGHTS.balanced,
        distances_km: state.distancesKm,
      }),
    });
    renderCompare(res);
  } catch (err) {
    out.innerHTML = `<div class="notice notice-err">${esc(err.message)}</div>`;
  }
}

function renderCompare(res) {
  const allCols = [...res.confirmed_evidence, ...res.ask_first];
  const cityStrip = (res.city_context || []).length
    ? `<div class="notice"><strong>Bhopal city-wide reference:</strong> ${res.city_context.map((c) => `<strong class="tabular">${esc(c.display_cost)}</strong> / ${esc(c.unit)} — shown separately, never assigned to a specific hospital. <a href="${safeUrl(c.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a>`).join("<br>")}</div>`
    : "";

  const headerCells = allCols
    .map((c) => `<th>${esc(c.hospital_name)}<div class="note-sm">${c.evidence_group === "confirmed" ? "Fee published" : "Confirm directly"}</div></th>`)
    .join("");

  const rows = [
    ["Published fee", allCols.map((c) =>
      c.price_options.length
        ? c.price_options.map((p) => `<div class="tabular"><strong>${esc(p.display_cost)}</strong> / ${esc(p.unit)}${c.price_options.length > 1 ? `<div class="note-sm">${esc(p.procedure_name)}</div>` : ""}</div>`).join("")
        : `<span class="tag tag-warn">Unknown — confirm fee</span>`
    )],
    ["Evidence status", allCols.map((c) =>
      c.evidence_group === "confirmed"
        ? `<span class="tag">Confirmed tariff / fee</span>`
        : `<span class="tag tag-warn">Confirm service &amp; price</span>`
    )],
    ["Specialties", allCols.map((c) => (c.specialties.length ? esc(c.specialties.join(", ")) : "Not listed"))],
    ["Listed facilities", allCols.map((c) => (c.facilities.length ? esc(c.facilities.join(", ")) : "Not listed"))],
    ["Verified distance", allCols.map((c) => (c.distance_km !== null ? `~${c.distance_km} km (approx.)` : c.has_coordinates ? "Enable location in Aspataal" : "Address only (no coords)"))],
    ["Appointments / slots", allCols.map(() => "Unknown — confirm directly")],
    ["Address & map", allCols.map((c) => `${esc(c.address)}<br><a href="${safeUrl(c.map_search)}" target="_blank" rel="noopener noreferrer">Open Map ↗</a>`)],
    ["Why ranked / notes", allCols.map((c) => {
      const bits = [...(c.contributions || []).map((x) => x.explanation), ...(c.multiple_clinicians_note ? [c.multiple_clinicians_note] : [])];
      return bits.length ? bits.map(esc).join("<br>") : "Listed alphabetically when comparable criteria are unavailable.";
    })],
    ["Source", allCols.map((c) => `<a href="${safeUrl(c.source_url)}" target="_blank" rel="noopener noreferrer">Listing source ↗</a>`)],
  ];

  // Collect plain-language explanations of skipped criteria
  const skipped = [];
  for (const grp of ["confirmed_evidence", "ask_first"]) {
    for (const [, info] of Object.entries(res.criteria_status[grp] || {})) {
      if (!info.active && /unknown|unavailable|not granted/i.test(info.reason)) {
        skipped.push(stripInternalIds(info.reason).replace(/^Disabled:\s*/i, ""));
      }
    }
  }
  const uniqSkipped = [...new Set(skipped)];

  document.getElementById("cmp-output").innerHTML = `
    ${cityStrip}
    <div class="panel">
      <div class="table-wrap">
        <table class="compare-table">
          <thead><tr><th>Comparison item</th>${headerCells}</tr></thead>
          <tbody>
            ${rows.map(([label, cells]) => `<tr><td>${esc(label)}</td>${cells.map((v) => `<td>${v}</td>`).join("")}</tr>`).join("")}
          </tbody>
        </table>
      </div>
    </div>
    ${uniqSkipped.length ? `<div class="notice"><strong>Plain-language note on ranking:</strong> Unknown costs never count as zero. Skipped factors: ${uniqSkipped.map(esc).join(" · ")}</div>` : ""}
    <p class="note-sm">Comparisons reflect published listings and your chosen preferences only — never clinical quality or ratings.</p>
  `;
}

// --- 5. Aspataal (Live /api/catalog) ---

function populateSelectors() {
  const c = state.catalog;
  const fill = (id, list, mapFn) => {
    const sel = document.getElementById(id);
    const first = sel.options[0].outerHTML;
    sel.innerHTML = first + list.map((v) => `<option value="${esc(v)}">${esc(mapFn ? mapFn(v) : v)}</option>`).join("");
  };
  fill("hosp-locality", c.localities);
  fill("hosp-specialty", c.specialties);
  fill("hosp-category", c.categories, (k) => CATEGORY_LABELS[k] || k);
  fill("cmp-locality", c.localities);

  for (const id of ["cmp-h1", "cmp-h2", "cmp-h3"]) {
    const sel = document.getElementById(id);
    const empty = id === "cmp-h3" ? `<option value="">None</option>` : "";
    sel.innerHTML = empty + c.facilities.map((f) => `<option value="${esc(f.hospital_id)}">${esc(f.hospital_name)}${f.locality ? ` (${esc(f.locality)})` : ""}</option>`).join("");
  }
  document.getElementById("cmp-h1").value = "H12";
  document.getElementById("cmp-h2").value = "H06";

  const svcSel = document.getElementById("cmp-service");
  svcSel.innerHTML =
    `<optgroup label="Services">${Object.entries(FRIENDLY_SERVICES).map(([k, l]) => `<option value="${esc(k)}">${esc(l)}</option>`).join("")}</optgroup>` +
    `<optgroup label="Specialties">${c.specialties.map((sp) => `<option value="${esc(sp)}">${esc(sp)}</option>`).join("")}</optgroup>`;
  svcSel.value = "XR_CHEST_PA";
}

function renderHospitals() {
  if (!state.catalog) return;
  const q = expandSearchTerm(document.getElementById("hosp-search").value);
  const loc = document.getElementById("hosp-locality").value;
  const spec = document.getElementById("hosp-specialty").value;
  const cat = document.getElementById("hosp-category").value;
  const provPrices = state.catalog.prices.provider_scenario;

  const filtered = state.catalog.facilities.filter((f) => {
    if (loc && f.locality !== loc) return false;
    if (cat && f.category !== cat) return false;
    if (spec && !(f.specialties || []).includes(spec)) return false;
    if (q) {
      const hay = [f.hospital_name, f.address, f.locality || "", ...(f.specialties || []), ...(f.facilities || []), ...(f.doctors || []).map((d) => d.name)].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  document.getElementById("hosp-cmp-count").textContent = String(state.selectedCompareIds.length);

  document.getElementById("hosp-list").innerHTML = filtered.length
    ? filtered
        .map((f) => {
          const linked = provPrices.filter((p) => p.hospital_id === f.hospital_id);
          const isSel = state.selectedCompareIds.includes(f.hospital_id);
          const d = state.distancesKm[f.hospital_id];
          return `
            <article class="panel">
              <div class="row mb-2">
                <span class="tag tag-info">${esc(CATEGORY_LABELS[f.category] || f.category)}</span>
                ${d !== undefined ? `<span class="tag">~${d.toFixed(1)} km (approx.)</span>` : f.latitude === null ? `<span class="tag tag-warn">Address only</span>` : ""}
              </div>
              <h3>${esc(f.hospital_name)}</h3>
              <p class="note-sm mt-1">${esc(f.address)}</p>
              ${f.coordinate_review ? `<div class="notice notice-warn mt-2">${esc(f.coordinate_review)}</div>` : ""}
              ${(f.specialties || []).length ? `<div class="tag-list">${f.specialties.slice(0, 5).map((s) => `<span class="tag tag-neutral">${esc(s)}</span>`).join("")}${f.specialties.length > 5 ? `<span class="tag tag-neutral">+${f.specialties.length - 5} more</span>` : ""}</div>` : ""}
              ${(f.doctors || []).length ? `<p class="note-sm mt-2"><strong>Doctors:</strong> ${f.doctors.map((doc) => `<a href="${safeUrl(doc.source_url)}" target="_blank" rel="noopener noreferrer">${esc(doc.name)}</a>`).join(", ")}</p>` : ""}
              <div class="mt-2">
                ${linked.length
                  ? linked.slice(0, 3).map((p) => `<div class="entry-row"><span class="note-sm">${esc(p.procedure_name)}</span><strong class="tabular">${fmtRange(p)}</strong></div>`).join("")
                  : `<p class="note-sm">No published fee linked. Confirm charges and slots directly.</p>`}
              </div>
              <div class="card-sep row">
                <div class="wrap-row">
                  <a class="btn-outline btn-sm" href="${safeUrl(f.map_search)}" target="_blank" rel="noopener noreferrer">Map ↗</a>
                  <a class="link-btn" href="${safeUrl(f.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a>
                </div>
                <button type="button" class="${isSel ? "btn-primary" : "btn-outline"} btn-sm" data-toggle-cmp="${esc(f.hospital_id)}">${isSel ? "Selected" : "Compare"}</button>
              </div>
            </article>
          `;
        })
        .join("")
    : `<div class="panel"><p class="mb-0">No matching facilities found. Try another keyword or clear filters.</p></div>`;

  document.querySelectorAll("[data-toggle-cmp]").forEach((b) =>
    b.addEventListener("click", () => {
      const hid = b.dataset.toggleCmp;
      if (state.selectedCompareIds.includes(hid)) state.selectedCompareIds = state.selectedCompareIds.filter((x) => x !== hid);
      else {
        if (state.selectedCompareIds.length >= 3) state.selectedCompareIds.shift();
        state.selectedCompareIds.push(hid);
      }
      renderHospitals();
    })
  );

  document.getElementById("hosp-doctors-tbody").innerHTML = state.catalog.doctors
    .map((doc) => {
      const fee = provPrices.find((p) => p.hospital_id === doc.hospital_id && p.procedure_name.includes(doc.display_name));
      return `<tr><td><strong>${esc(doc.display_name)}</strong></td><td>${esc(doc.specialty)}</td><td>${esc(doc.hospital_name)}</td><td class="tabular">${fee ? `${fmtRange(fee)} / ${esc(fee.unit)}` : "Confirm directly"}</td><td><a href="${safeUrl(doc.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a></td></tr>`;
    })
    .join("");
}

function requestGps() {
  const statusEl = document.getElementById("hosp-gps-status");
  if (!navigator.geolocation) {
    statusEl.textContent = "Location unavailable in this browser. Filter by locality instead.";
    return;
  }
  statusEl.textContent = "Checking location locally…";
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const { latitude, longitude } = pos.coords;
      const dists = {};
      for (const f of state.catalog.facilities) {
        if (f.latitude !== null && f.longitude !== null) {
          dists[f.hospital_id] = haversineKm(latitude, longitude, f.latitude, f.longitude);
        }
      }
      state.distancesKm = dists;
      statusEl.textContent = "Approximate distances computed locally for facilities with verified coordinates only.";
      renderHospitals();
    },
    () => {
      statusEl.textContent = "Location permission declined. Distances remain unknown.";
    },
    { timeout: 8000 }
  );
}

// --- 6. Bilingual Care Assistant (Live /api/guide) ---

async function submitGuide(raw) {
  const q = raw.trim();
  if (!q) return;
  document.getElementById("asst-input").value = q;
  const out = document.getElementById("asst-result");
  out.innerHTML = `<div class="panel"><p class="mb-0">Checking verified sources…</p></div>`;

  try {
    const res = await apiFetch("/api/guide", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: q,
        locale: state.locale === "hi" ? "hi" : "en",
        previous_intent: state.lastIntent,
      }),
    });
    if (res.intent && res.action === "navigate") state.lastIntent = res.intent;

    let cls = "notice-ok";
    let heading = "Guidance";
    if (res.action === "emergency") { cls = "notice-err"; heading = "Emergency — Call 112 immediately"; }
    else if (res.action === "block_pii") { cls = "notice-err"; heading = "Private ID blocked"; }
    else if (res.action === "refuse_clinical" || res.action === "urgent_clinical_advice") { cls = "notice-warn"; heading = "Please consult a qualified clinician"; }
    else if (res.action === "clarify" || res.action === "clarify_service") { cls = "notice-warn"; heading = "Please clarify"; }

    const evHtml = (res.evidence_cards || [])
      .map(
        (c) => `
        <div class="panel">
          <span class="tag ${c.type === "provider_scenario" ? "" : c.type === "ask_first" ? "tag-warn" : "tag-info"}">${esc(c.type === "provider_scenario" ? "Published fee" : c.type === "city_scenario" ? "City range" : c.type === "ask_first" ? "Confirm price" : "Reference")}</span>
          <h4 class="mt-2">${esc(stripInternalIds(c.title))}</h4>
          <div class="total-amount tabular">${esc(c.price_display)}</div>
          ${c.note ? `<p class="note-sm">${esc(c.note)}</p>` : ""}
          <div class="mt-2"><a href="${safeUrl(c.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a></div>
        </div>
      `
      )
      .join("");

    const altHtml = (res.alternatives || [])
      .map((a) => `<button type="button" class="btn-outline btn-sm" data-asst-alt="${esc(a.query || stripInternalIds(a.label))}">${esc(stripInternalIds(a.label))}</button>`)
      .join("");

    const jumpBtn = res.action === "navigate" && res.target_tab
      ? `<button type="button" class="btn-primary btn-sm" id="asst-jump-btn" data-tab="${esc(res.target_tab)}" data-svc="${esc(res.resolved_service || "")}" data-spec="${esc(res.resolved_specialty || "")}">Open ${esc(res.target_tab === "estimator" ? "Kharch Anuman" : res.target_tab === "compare" ? "Tulna" : res.target_tab === "hospitals" ? "Aspataal" : res.target_tab === "schemes" ? "Yojana Portal" : "My Plan")}</button>`
      : "";

    out.innerHTML = `
      <div class="panel">
        <div class="notice ${cls}">
          <strong>${esc(heading)}</strong>
          <p class="mt-1 mb-0">${esc(stripInternalIds(res.approved_text))}</p>
          ${res.action === "emergency" ? `<div class="mt-2"><a class="btn-danger btn-sm" href="tel:112">Call 112 Now</a></div>` : ""}
        </div>
        ${evHtml ? `<div class="grid-3 mt-3">${evHtml}</div>` : ""}
        ${altHtml ? `<div class="wrap-row mt-2">${altHtml}</div>` : ""}
        ${(res.source_urls || []).length || jumpBtn ? `<div class="card-sep row"><div class="note-sm">${(res.source_urls || []).map((u, i) => `<a href="${safeUrl(u)}" target="_blank" rel="noopener noreferrer">Source ${i + 1} ↗</a>`).join(" · ")}</div>${jumpBtn}</div>` : ""}
      </div>
    `;

    document.querySelectorAll("[data-asst-alt]").forEach((b) => b.addEventListener("click", () => submitGuide(b.dataset.asstAlt)));
    document.getElementById("asst-jump-btn")?.addEventListener("click", (e) => {
      const { tab, svc, spec } = e.currentTarget.dataset;
      if (tab === "estimator" && svc === "XR_CHEST_PA") {
        state.estimatorLines = [{ procedure_id: "RK-OPD", qty: 1 }, { procedure_id: "RK-XR_CHEST_PA", qty: 1 }];
        runEstimate();
      } else if (tab === "compare" && svc) {
        document.getElementById("cmp-service").value = svc;
      } else if (tab === "hospitals" && spec) {
        document.getElementById("hosp-specialty").value = spec;
        renderHospitals();
      }
      switchTab(tab);
    });
  } catch (err) {
    out.innerHTML = `<div class="notice notice-err">${esc(err.message)}</div>`;
  }
}

// --- 7. My Plan (RAM-only consent-gated Care Plan) ---

function renderPlan() {
  document.getElementById("plan-consent-panel").classList.toggle("hidden", state.consentGranted);
  document.getElementById("plan-workspace").classList.toggle("hidden", !state.consentGranted);
  document.getElementById("plan-ics-btn").classList.toggle("hidden", !state.consentGranted);
  document.getElementById("plan-reset-btn").classList.toggle("hidden", !state.consentGranted);
  updatePlanBadge();
  if (!state.consentGranted) return;

  const today = kolkataTodayISO();
  if (!document.getElementById("plan-due").value) document.getElementById("plan-due").value = today;

  const planned = state.planItems.reduce((s, x) => s + (Number(x.plannedINR) || 0), 0);
  const paid = state.planItems.reduce((s, x) => s + (Number(x.actualINR) || 0), 0);
  const due = state.planItems.filter((x) => !x.done && x.dueISO <= today).length;
  const pct = planned > 0 ? Math.min(100, Math.round((paid / planned) * 100)) : 0;
  const over = paid > planned && planned > 0;

  document.getElementById("plan-kpis").innerHTML = `
    <div class="panel"><small>Planned budget</small><div class="total-amount tabular">${fmtINR(planned)}</div></div>
    <div class="panel"><small>Paid so far</small><div class="total-amount tabular">${fmtINR(paid)}</div></div>
    <div class="panel"><small>Due today or overdue</small><div class="total-amount tabular">${due}</div></div>
  `;
  const tag = document.getElementById("plan-budget-tag");
  tag.className = `tag ${over ? "tag-err" : ""}`;
  tag.textContent = over ? `Over by ${fmtINR(paid - planned)}` : `Remaining ${fmtINR(Math.max(0, planned - paid))}`;
  document.getElementById("plan-budget-body").innerHTML = `
    <div class="row"><span class="note-sm">Paid ${fmtINR(paid)} of ${fmtINR(planned)}</span><strong class="tabular">${pct}%</strong></div>
    <progress class="budget-bar ${over ? "over" : ""}" max="100" value="${pct}">${pct}%</progress>
  `;

  const tbody = document.getElementById("plan-tbody");
  if (!state.planItems.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="note-sm">No saved items yet. Add a visit above or save an estimate from Kharch Anuman.</td></tr>`;
    return;
  }

  tbody.innerHTML = state.planItems
    .map((it) => {
      let cls = "tag-info";
      let status = "Upcoming";
      if (it.done) { cls = ""; status = "Done"; }
      else if (it.dueISO < today) { cls = "tag-err"; status = "Overdue"; }
      else if (it.dueISO === today) { cls = "tag-warn"; status = "Due today"; }
      return `
        <tr>
          <td><input type="checkbox" class="check-input" data-plan-done="${esc(it.id)}" ${it.done ? "checked" : ""} aria-label="Mark complete"></td>
          <td><strong>${esc(it.label)}</strong></td>
          <td>${esc(it.kind)}</td>
          <td class="tabular">${esc(it.dueISO)}</td>
          <td><span class="tag ${cls}">${esc(status)}</span></td>
          <td class="tabular">${fmtINR(it.plannedINR)}</td>
          <td class="tabular">${fmtINR(it.actualINR)}</td>
          <td><div class="wrap-row"><button type="button" class="link-btn" data-plan-edit="${esc(it.id)}">Edit</button><button type="button" class="link-btn" data-plan-del="${esc(it.id)}">Remove</button></div></td>
        </tr>
      `;
    })
    .join("");

  document.querySelectorAll("[data-plan-done]").forEach((cb) =>
    cb.addEventListener("change", () => {
      const it = state.planItems.find((x) => x.id === cb.dataset.planDone);
      if (it) { it.done = cb.checked; renderPlan(); }
    })
  );
  document.querySelectorAll("[data-plan-edit]").forEach((b) =>
    b.addEventListener("click", () => {
      const it = state.planItems.find((x) => x.id === b.dataset.planEdit);
      if (!it) return;
      document.getElementById("plan-edit-id").value = it.id;
      document.getElementById("plan-label").value = it.label;
      document.getElementById("plan-due").value = it.dueISO;
      document.getElementById("plan-planned").value = it.plannedINR;
      document.getElementById("plan-kind").value = it.kind;
      document.getElementById("plan-actual").value = it.actualINR;
      document.getElementById("plan-form-heading").textContent = "Update item";
      document.getElementById("plan-cancel-btn").classList.remove("hidden");
    })
  );
  document.querySelectorAll("[data-plan-del]").forEach((b) =>
    b.addEventListener("click", () => {
      state.planItems = state.planItems.filter((x) => x.id !== b.dataset.planDel);
      renderPlan();
    })
  );
}

function exportGenericIcs() {
  const open = state.planItems.filter((x) => !x.done && x.dueISO);
  if (!open.length) {
    alert("Add an upcoming item first.");
    return;
  }
  const stamp = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const events = open.map((it, i) =>
    ["BEGIN:VEVENT", `UID:aarogyam-${i}-${Date.now()}@local`, `DTSTAMP:${stamp}`, `DTSTART;VALUE=DATE:${it.dueISO.replace(/-/g, "")}`, "SUMMARY:Scheduled Health Visit (Reminder)", "DESCRIPTION:Generic private reminder from Aarogyam. Check My Plan for details.", "END:VEVENT"].join("\r\n")
  );
  const blob = new Blob([["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Aarogyam//Reminder//EN", ...events, "END:VCALENDAR"].join("\r\n")], { type: "text/calendar;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "aarogyam-reminder.ics";
  a.click();
  URL.revokeObjectURL(a.href);
}

// --- Boot & Event Binding ---

function bindEvents() {
  // Language & Accessibility controls
  document.getElementById("lang-select").innerHTML = LANGUAGES.map((l) => `<option value="${esc(l.code)}">${esc(l.name)}</option>`).join("");
  document.getElementById("lang-select").addEventListener("change", (e) => applyLocale(e.target.value));
  document.getElementById("fs-dec").addEventListener("click", () => applyFontSize("fs-sm"));
  document.getElementById("fs-reset").addEventListener("click", () => applyFontSize("fs-md"));
  document.getElementById("fs-inc").addEventListener("click", () => applyFontSize("fs-lg"));
  document.getElementById("hc-toggle").addEventListener("click", (e) => {
    const on = document.body.classList.toggle("hc");
    e.currentTarget.setAttribute("aria-pressed", on ? "true" : "false");
    e.currentTarget.classList.toggle("active", on);
  });

  // City selector
  document.getElementById("city-select").innerHTML = CITIES.map((c) => `<option value="${esc(c.id)}">${esc(c.label)}</option>`).join("");
  document.getElementById("city-select").addEventListener("change", (e) => {
    state.cityId = e.target.value;
    applyCityScope();
    renderHome();
    renderSchemes();
  });
  document.getElementById("switch-bhopal-btn").addEventListener("click", () => {
    state.cityId = "bhopal";
    document.getElementById("city-select").value = "bhopal";
    applyCityScope();
    renderHome();
  });

  // Navigation
  document.getElementById("brand-home-btn").addEventListener("click", () => switchTab("home"));
  document.getElementById("header-plan-btn").addEventListener("click", () => switchTab("plan"));
  document.querySelectorAll("nav.nav-list button").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
  document.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.go)));

  // Emergency 112
  document.getElementById("urgent-btn").addEventListener("click", (e) => {
    e.preventDefault();
    document.getElementById("emergency-banner").classList.remove("hidden");
    window.scrollTo({ top: 0 });
  });
  document.getElementById("close-emergency").addEventListener("click", () => {
    document.getElementById("emergency-banner").classList.add("hidden");
  });

  // Hero search routes cleanly to the live bilingual assistant
  document.getElementById("hero-search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = document.getElementById("hero-search-input").value.trim();
    if (!q) return;
    switchTab("assistant");
    submitGuide(q);
  });

  // Yojana Portal filters
  for (const id of ["sch-region", "sch-care", "sch-age"]) {
    document.getElementById(id).addEventListener(id === "sch-age" ? "input" : "change", renderSchemes);
  }
  document.getElementById("sch-reset").addEventListener("click", () => {
    document.getElementById("sch-region").value = "all";
    document.getElementById("sch-care").value = "";
    document.getElementById("sch-age").value = "";
    renderSchemes();
  });

  // Kharch Anuman
  document.getElementById("est-filter").addEventListener("input", populateEstimatorSelect);
  document.getElementById("est-add-btn").addEventListener("click", () => {
    const pid = document.getElementById("est-select").value;
    if (!pid) return;
    const qty = Math.max(1, Math.min(365, parseInt(document.getElementById("est-qty").value || "1", 10)));
    state.estimatorLines.push({ procedure_id: pid, qty });
    runEstimate();
  });
  document.getElementById("est-add-room-btn").addEventListener("click", () => {
    const rid = document.getElementById("est-room-type").value;
    if (!rid) return;
    const days = Math.max(1, Math.min(60, parseInt(document.getElementById("est-room-days").value || "1", 10)));
    state.estimatorLines.push({ procedure_id: rid, qty: days });
    runEstimate();
  });
  document.getElementById("est-clear-btn").addEventListener("click", () => {
    state.estimatorLines = [];
    runEstimate();
  });
  document.getElementById("est-save-plan-btn").addEventListener("click", () => {
    if (!state.lastEstimate || !state.lastEstimate.items.length) return;
    state.consentGranted = true;
    const today = kolkataTodayISO();
    for (const it of state.lastEstimate.items) {
      state.planItems.push({
        id: `est-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        kind: it.category === "diagnostic" ? "Test" : it.category === "consultation" ? "Visit" : "Procedure",
        label: `${procLabel(it)} (${it.qty} ${it.unit})`.slice(0, 80),
        dueISO: today,
        plannedINR: it.line_max ?? 0,
        actualINR: 0,
        done: false,
      });
    }
    switchTab("plan");
  });

  // Tulna
  document.getElementById("cmp-run-btn").addEventListener("click", runCompare);

  // Aspataal
  for (const id of ["hosp-search", "hosp-locality", "hosp-specialty", "hosp-category"]) {
    document.getElementById(id).addEventListener(id === "hosp-search" ? "input" : "change", renderHospitals);
  }
  document.getElementById("hosp-gps-btn").addEventListener("click", requestGps);
  document.getElementById("hosp-reset-btn").addEventListener("click", () => {
    document.getElementById("hosp-search").value = "";
    document.getElementById("hosp-locality").value = "";
    document.getElementById("hosp-specialty").value = "";
    document.getElementById("hosp-category").value = "";
    renderHospitals();
  });
  document.getElementById("hosp-compare-jump").addEventListener("click", () => {
    if (state.selectedCompareIds.length >= 2) {
      document.getElementById("cmp-h1").value = state.selectedCompareIds[0];
      document.getElementById("cmp-h2").value = state.selectedCompareIds[1];
      document.getElementById("cmp-h3").value = state.selectedCompareIds[2] || "";
    }
    switchTab("compare");
  });

  // Assistant
  document.getElementById("asst-form").addEventListener("submit", (e) => {
    e.preventDefault();
    submitGuide(document.getElementById("asst-input").value);
  });
  document.querySelectorAll("[data-asst-q]").forEach((b) => b.addEventListener("click", () => submitGuide(b.dataset.asstQ)));

  // My Plan
  document.getElementById("plan-consent-btn").addEventListener("click", () => {
    state.consentGranted = true;
    renderPlan();
  });
  document.getElementById("plan-ics-btn").addEventListener("click", exportGenericIcs);
  document.getElementById("plan-reset-btn").addEventListener("click", () => {
    state.consentGranted = false;
    state.planItems = [];
    document.getElementById("plan-edit-id").value = "";
    document.getElementById("plan-form").reset();
    document.getElementById("plan-form-heading").textContent = "Add a visit, test or expense";
    document.getElementById("plan-cancel-btn").classList.add("hidden");
    renderPlan();
    renderHome();
  });
  document.getElementById("plan-cancel-btn").addEventListener("click", () => {
    document.getElementById("plan-edit-id").value = "";
    document.getElementById("plan-form").reset();
    document.getElementById("plan-form-heading").textContent = "Add a visit, test or expense";
    document.getElementById("plan-cancel-btn").classList.add("hidden");
  });
  document.getElementById("plan-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const editId = document.getElementById("plan-edit-id").value;
    const entry = {
      id: editId || `p-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      kind: document.getElementById("plan-kind").value,
      label: document.getElementById("plan-label").value.trim(),
      dueISO: document.getElementById("plan-due").value,
      plannedINR: Number(document.getElementById("plan-planned").value || 0),
      actualINR: Number(document.getElementById("plan-actual").value || 0),
      done: false,
    };
    if (editId) {
      const i = state.planItems.findIndex((x) => x.id === editId);
      if (i >= 0) {
        entry.done = state.planItems[i].done;
        state.planItems[i] = entry;
      }
      document.getElementById("plan-edit-id").value = "";
      document.getElementById("plan-form-heading").textContent = "Add a visit, test or expense";
      document.getElementById("plan-cancel-btn").classList.add("hidden");
    } else {
      state.planItems.push(entry);
    }
    document.getElementById("plan-form").reset();
    renderPlan();
  });
}

async function init() {
  bindEvents();
  try {
    const [catalog, schemesData] = await Promise.all([
      apiFetch("/api/catalog"),
      apiFetch("/api/schemes"),
    ]);
    state.catalog = catalog;
    state.schemesData = schemesData;
    populateSelectors();
    populateEstimatorSelect();
    applyLocale("en");
    renderEstimate();
  } catch (err) {
    document.getElementById("home-costs-list").innerHTML = `<div class="notice notice-err">Unable to load catalogue: ${esc(err.message)}</div>`;
  }
}

init();
