"""Fill missing hospital coordinates from OpenStreetMap Nominatim (approximate).

    python scripts/geocode_hospitals.py            # geocode address_only hospitals
    python scripts/geocode_hospitals.py --dry-run  # report only

Rules:
  * Never touches hospitals with coordinate_status "verified".
  * Accepts a result only if it lies inside Madhya Pradesh AND its display name
    contains the hospital's district (or city). Otherwise the hospital stays
    "address_only" — never a city-centre guess, never 0,0.
  * Accepted points are labelled coordinate_status="osm_geocoded_approx" with
    coordinate_source attribution (© OpenStreetMap contributors, ODbL).
  * Nominatim usage policy: max 1 request/second, identifying User-Agent, results cached.
"""
from __future__ import annotations

import argparse
import json
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOSP = ROOT / "data" / "HOSPITALS.json"
CACHE = ROOT / "data" / "processed" / "geocode_cache.json"
UA = "Aarogyam-hospital-geocoder/1.0 (open-source healthcare directory prototype)"
MP_BBOX = (21.0, 27.2, 74.0, 82.9)  # lat_min, lat_max, lon_min, lon_max


def _ctx():
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


CTX = _ctx()
_last = [0.0]


def nominatim(q: str) -> list[dict]:
    wait = 1.1 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "jsonv2", "limit": 5, "countrycodes": "in", "addressdetails": 0})
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=CTX) as r:
            return json.loads(r.read().decode("utf-8"))
    finally:
        _last[0] = time.time()


def accept(res: dict, h: dict) -> bool:
    lat, lon = float(res["lat"]), float(res["lon"])
    if not (MP_BBOX[0] <= lat <= MP_BBOX[1] and MP_BBOX[2] <= lon <= MP_BBOX[3]):
        return False
    dn = (res.get("display_name") or "").lower()
    names = {(h.get("district") or "").lower(), (h.get("city") or "").lower()} - {""}
    if not (any(n in dn for n in names) and "madhya pradesh" in dn):
        return False
    # The distinctive part of the hospital name must appear in the matched place's own name.
    head = dn.split(",")[0]
    hname = (h.get("hospital_name") or "").lower()
    for w in ("ayush", "veterinary", "dental", "dr.", "homoeopath", "unani", "ayurved"):
        if w in head and w not in hname:
            return False
    key = _distinct(h.get("hospital_name") or "") - _distinct(" ".join(names))
    if not key:  # e.g. "District Hospital, Damoh": generic name + district must match the place name
        return any(n in head for n in names) and "hospital" in head
    return len(key & _distinct(head)) >= max(1, (len(key) + 1) // 2)


_GENERIC = {"hospital", "hospitals", "district", "civil", "government", "govt", "chc", "phc", "community", "health",
            "centre", "center", "primary", "medical", "college", "and", "the", "of", "multispeciality",
            "multi", "speciality", "specialty", "super", "pvt", "ltd", "private", "research", "institute", "care", "mp"}


def _distinct(s: str) -> set[str]:
    import re
    return {w for w in re.findall(r"[a-z]+", s.lower()) if len(w) > 2 and w not in _GENERIC}


def queries(h: dict) -> list[str]:
    name, city, dist = h.get("hospital_name") or "", h.get("city") or "", h.get("district") or ""
    loc = h.get("locality") or ""
    qs = [f"{name}, {city or dist}, Madhya Pradesh"]
    short = name.split("(")[0].strip()
    if short != name:
        qs.append(f"{short}, {city or dist}, Madhya Pradesh")
    if loc:
        qs.append(f"{short}, {loc}, {city or dist}, Madhya Pradesh")
    return qs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    hospitals = json.loads(HOSP.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.is_file() else {}
    found = missed = 0
    for h in hospitals:
        if h.get("coordinate_status") == "verified" or (h.get("latitude") is not None and h.get("coordinate_status") != "address_only"):
            continue
        hit = None
        for q in queries(h):
            if q not in cache:
                try:
                    cache[q] = nominatim(q)
                except Exception as e:  # network hiccup: skip, retry on next run
                    print("error", h["hospital_id"], type(e).__name__)
                    cache.pop(q, None)
                    continue
            hit = next((r for r in cache[q] if accept(r, h)), None)
            if hit:
                break
        if hit:
            found += 1
            if not args.dry_run:
                h["latitude"], h["longitude"] = round(float(hit["lat"]), 6), round(float(hit["lon"]), 6)
                h["coordinate_status"] = "osm_geocoded_approx"
                h["coordinate_source"] = "OpenStreetMap Nominatim (© OpenStreetMap contributors, ODbL); approximate, confirm on arrival"
                h["coordinate_match"] = (hit.get("display_name") or "")[:160]
        else:
            missed += 1
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    if not args.dry_run:
        HOSP.write_text(json.dumps(hospitals, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"geocoded": found, "not_found": missed,
                      "verified_untouched": sum(1 for h in hospitals if h.get("coordinate_status") == "verified")}))


if __name__ == "__main__":
    main()
