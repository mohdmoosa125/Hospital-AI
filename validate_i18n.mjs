import fs from "fs";
import path from "path";

const LOCALES_DIR = path.resolve("static/locales");
const CODES = [
  "en", "hi", "as", "bn", "brx", "doi", "gu", "kn", "ks", "kok",
  "mai", "ml", "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd",
  "ta", "te", "ur",
];

function flatten(obj, prefix = "", out = {}) {
  for (const [k, v] of Object.entries(obj)) {
    const key = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v)) flatten(v, key, out);
    else out[key] = v;
  }
  return out;
}

async function loadLocale(code) {
  const txt = fs.readFileSync(path.join(LOCALES_DIR, `${code}.js`), "utf8");
  const url = `data:text/javascript;base64,${Buffer.from(txt).toString("base64")}`;
  return (await import(url)).default;
}

const en = flatten(await loadLocale("en"));
const enKeys = Object.keys(en);
let hasError = false;
const report = [];

for (const code of CODES) {
  const filePath = path.join(LOCALES_DIR, `${code}.js`);
  if (!fs.existsSync(filePath)) {
    report.push({ code, status: "MISSING_FILE", missing: enKeys.length, empty: 0, sameAsEn: 0 });
    hasError = true;
    continue;
  }
  const dict = flatten(await loadLocale(code));
  const missing = enKeys.filter((k) => !(k in dict));
  const empty = enKeys.filter((k) => k in dict && String(dict[k] ?? "").trim() === "");
  const sameAsEn =
    code === "en"
      ? []
      : enKeys.filter(
          (k) =>
            k in dict &&
            dict[k] === en[k] &&
            !/^(Aarogyam|HbA1c|CBC|ECG|CT|ICU|OPD|PDF|ENT|IST)$/.test(String(en[k]).trim())
        );
  if (missing.length || empty.length) hasError = true;
  report.push({
    code,
    totalKeys: enKeys.length,
    missingCount: missing.length,
    emptyCount: empty.length,
    sameAsEnCount: sameAsEn.length,
    coveragePct: (((enKeys.length - missing.length - empty.length) / enKeys.length) * 100).toFixed(1),
    sampleMissing: missing.slice(0, 5),
    sampleSameAsEn: sameAsEn.slice(0, 5),
  });
}

console.log(JSON.stringify({ expectedLanguages: CODES.length, canonicalKeyCount: enKeys.length, report }, null, 2));
if (hasError) process.exit(1);
