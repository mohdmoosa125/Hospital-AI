"""MVP routes: specialist assistant, hospital finder, geocoding and the hospital admin dashboard API."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.admin_store import DOCTOR_STATUSES, FACILITY_STATUSES, STANDARD_FACILITIES, AdminStore, PermissionDenied
from app.care_assistant import FACILITIES, SPECIALTIES, CareAssistant, HospitalDirectory, search_hospitals

BASE_DIR = Path(__file__).resolve().parent.parent
router = APIRouter()

# Wired by app.main.init_care_api()
_state: dict[str, Any] = {"store": None, "directory": None, "assistant": None, "job": None, "rag": None, "index": None}


def init_care_api(repo, *, rag_getter, llm, on_index, vector_store_getter) -> None:
    store = AdminStore()
    store.ensure_bootstrap_admin()
    store.seed_doctors_from_catalog(repo.get_facilities())
    directory = HospitalDirectory(repo, store)
    from app.scraper_job import ScraperJob

    _state.update(
        store=store, directory=directory, repo=repo,
        assistant=CareAssistant(directory, rag_getter=rag_getter, llm=llm),
        job=ScraperJob(BASE_DIR, on_index=on_index), rag=rag_getter, index=on_index, vs=vector_store_getter,
    )


def _store() -> AdminStore:
    if _state["store"] is None:
        raise HTTPException(503, "Service is starting. Retry shortly.")
    return _state["store"]


# ----------------------------------------------------------------------------- public
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    district: str | None = Field(default=None, max_length=64)
    previous_specialty: str | None = Field(default=None, max_length=64)
    previous_facility: str | None = Field(default=None, max_length=64)


@router.post("/api/assistant/chat")
def assistant_chat(req: ChatRequest) -> dict[str, Any]:
    _store()
    return _state["assistant"].chat(
        req.message, lat=req.lat, lng=req.lng, district=req.district,
        previous_specialty=req.previous_specialty, previous_facility=req.previous_facility,
    )


@router.get("/api/finder/options")
def finder_options() -> dict[str, Any]:
    from app.mp_districts import MP_DISTRICTS

    return {"specialties": sorted(SPECIALTIES), "facilities": list(FACILITIES), "districts": [d["name"] for d in MP_DISTRICTS]}


@router.get("/api/finder/hospitals")
def finder_hospitals(
    specialty: str | None = Query(default=None, max_length=64),
    facility: str | None = Query(default=None, max_length=64),
    district: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=100),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=12, ge=1, le=60),
) -> dict[str, Any]:
    _store()
    hs = search_hospitals(_state["directory"], specialty=specialty or None, facility=facility or None,
                          district=None if lat is not None and lng is not None else (district or None),
                          lat=lat, lng=lng, limit=limit, query=q or None)
    return {"hospitals": hs}


@router.get("/api/finder/hospital/{hospital_id}")
def finder_hospital(hospital_id: str) -> dict[str, Any]:
    _store()
    h = _state["directory"].get(hospital_id)
    if not h:
        raise HTTPException(404, "Hospital not found.")
    return h


def _tls_verify():
    """Verify TLS against the OS trust store when available (handles corporate/AV HTTPS inspection)."""
    try:
        import ssl

        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return True


_geo_cache: dict[str, list[dict[str, Any]]] = {}
_geo_lock = threading.Lock()
_geo_last = [0.0]


@router.get("/api/geocode")
def geocode(q: str = Query(..., min_length=2, max_length=120)) -> dict[str, Any]:
    """Manual location search via OSM Nominatim (India only, cached, max 1 request/second)."""
    key = q.strip().lower()
    if key in _geo_cache:
        return {"results": _geo_cache[key], "cached": True}
    with _geo_lock:
        wait = 1.0 - (time.monotonic() - _geo_last[0])
        if wait > 0:
            time.sleep(wait)
        _geo_last[0] = time.monotonic()
        try:
            r = httpx.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": q, "format": "jsonv2", "countrycodes": "in", "limit": 5},
                headers={"User-Agent": "AarogyamCareFinder/0.1 (healthcare discovery MVP)"},
                timeout=8,
                verify=_tls_verify(),
            )
            r.raise_for_status()
            rows = r.json()
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, "Location search is unavailable. Choose your district instead.") from None
    results = [{"name": x.get("display_name"), "lat": float(x["lat"]), "lng": float(x["lon"])} for x in rows if x.get("lat")]
    if len(_geo_cache) > 500:
        _geo_cache.clear()
    _geo_cache[key] = results
    return {"results": results, "cached": False}


# ----------------------------------------------------------------------------- admin auth
def current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    token = (authorization or "").removeprefix("Bearer ").strip()
    user = _store().user_for_token(token) if token else None
    if not user:
        raise HTTPException(401, "Please sign in.")
    user["_token"] = token
    return user


def super_admin(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    if user["role"] != "super_admin":
        raise HTTPException(403, "Platform administrator only.")
    return user


def _guard(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except PermissionDenied as e:
        raise HTTPException(403, str(e)) from None
    except KeyError:
        raise HTTPException(404, "Not found.") from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


def _can_view(user: dict[str, Any], hospital_id: str) -> None:
    if user["role"] != "super_admin" and user.get("hospital_id") != hospital_id:
        raise HTTPException(403, "You can only manage your own hospital.")
    if not _state["directory"].get(hospital_id):
        raise HTTPException(404, "Hospital not found.")


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=200)


@router.post("/api/hadmin/login")
def hadmin_login(req: LoginRequest) -> dict[str, Any]:
    res = _store().login(req.username.strip(), req.password)
    if not res:
        time.sleep(0.5)
        raise HTTPException(401, "Invalid username or password.")
    return res


@router.post("/api/hadmin/logout")
def hadmin_logout(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _store().logout(user["_token"])
    return {"ok": True}


@router.get("/api/hadmin/me")
def hadmin_me(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    return {k: user[k] for k in ("username", "role", "hospital_id")}


@router.get("/api/hadmin/hospitals")
def hadmin_hospitals(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    rows = [{"hospital_id": h["hospital_id"], "hospital_name": h["hospital_name"], "district": h["district"]}
            for h in _state["directory"].all()]
    if user["role"] != "super_admin":
        rows = [r for r in rows if r["hospital_id"] == user.get("hospital_id")]
    return {"hospitals": rows}


@router.get("/api/hadmin/hospital/{hospital_id}")
def hadmin_hospital(hospital_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _can_view(user, hospital_id)
    return {**_state["directory"].get(hospital_id), "override": _store().get_override(hospital_id)}


class HospitalUpdate(BaseModel):
    hospital_name: str | None = Field(default=None, min_length=2, max_length=160)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    departments: list[str] | None = Field(default=None, max_length=80)
    facilities: list[str] | None = Field(default=None, max_length=80)


@router.put("/api/hadmin/hospital/{hospital_id}")
def hadmin_update_hospital(hospital_id: str, req: HospitalUpdate, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _can_view(user, hospital_id)
    fields = req.model_dump(exclude_unset=True)
    for k in ("departments", "facilities"):
        if fields.get(k) is not None:
            fields[k] = [s.strip()[:80] for s in fields[k] if s and s.strip()]
    _guard(_store().update_hospital, user, hospital_id, fields)
    return {**_state["directory"].get(hospital_id), "override": _store().get_override(hospital_id)}


class DoctorCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    specialization: str = Field(..., min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    consultation_hours: str | None = Field(default=None, max_length=200)
    status: Literal["available", "unavailable", "busy", "on_leave", "not_confirmed"] | None = None


class DoctorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    specialization: str | None = Field(default=None, min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    consultation_hours: str | None = Field(default=None, max_length=200)
    active: bool | None = None


class DoctorStatus(BaseModel):
    status: Literal["available", "unavailable", "busy", "on_leave"]


@router.get("/api/hadmin/hospital/{hospital_id}/doctors")
def hadmin_doctors(hospital_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _can_view(user, hospital_id)
    return {"doctors": _store().list_doctors(hospital_id), "statuses": list(DOCTOR_STATUSES)}


@router.post("/api/hadmin/hospital/{hospital_id}/doctors")
def hadmin_add_doctor(hospital_id: str, req: DoctorCreate, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _can_view(user, hospital_id)
    return _guard(_store().add_doctor, user, hospital_id, req.model_dump())


@router.put("/api/hadmin/doctors/{doctor_id}")
def hadmin_update_doctor(doctor_id: str, req: DoctorUpdate, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    return _guard(_store().update_doctor, user, doctor_id, req.model_dump(exclude_unset=True))


@router.post("/api/hadmin/doctors/{doctor_id}/status")
def hadmin_doctor_status(doctor_id: str, req: DoctorStatus, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    return _guard(_store().set_doctor_status, user, doctor_id, req.status)


class FacilityStatus(BaseModel):
    facility: str = Field(..., min_length=1, max_length=60)
    status: Literal["available", "limited", "unavailable"]
    note: str | None = Field(default="", max_length=200)


@router.get("/api/hadmin/hospital/{hospital_id}/facilities")
def hadmin_facilities(hospital_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _can_view(user, hospital_id)
    return {"facilities": _state["directory"].get(hospital_id)["facilities"], "standard": list(STANDARD_FACILITIES),
            "statuses": list(FACILITY_STATUSES)}


@router.post("/api/hadmin/hospital/{hospital_id}/facilities")
def hadmin_set_facility(hospital_id: str, req: FacilityStatus, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _can_view(user, hospital_id)
    return _guard(_store().set_facility_status, user, hospital_id, req.facility, req.status, req.note or "")


@router.delete("/api/hadmin/hospital/{hospital_id}/facilities/{facility}")
def hadmin_delete_facility(hospital_id: str, facility: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _can_view(user, hospital_id)
    _guard(_store().delete_facility_status, user, hospital_id, facility)
    return {"ok": True}


@router.get("/api/hadmin/stats")
def hadmin_stats(hospital_id: str | None = None, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    if user["role"] != "super_admin":
        hospital_id = user.get("hospital_id")
    store = _store()
    if hospital_id:
        _can_view(user, hospital_id)
        hs = [_state["directory"].get(hospital_id)]
    else:
        hs = _state["directory"].all()
    docs = [d for h in hs for d in h["doctors"]]
    facs = [f for h in hs for f in h["facilities"]]
    count = lambda st: sum(1 for d in docs if d["status"] == st)  # noqa: E731
    fcount = lambda st: sum(1 for f in facs if f["status"] == st)  # noqa: E731
    return {
        "scope": hospital_id or "all",
        "total_doctors": len(docs), "available_doctors": count("available"), "unavailable_doctors": count("unavailable"),
        "busy_doctors": count("busy"), "on_leave_doctors": count("on_leave"), "not_confirmed_doctors": count("not_confirmed"),
        "total_departments": sum(len(h["departments"]) for h in hs), "total_facilities": len(facs),
        "facilities_available": fcount("available"), "facilities_limited": fcount("limited"),
        "facilities_unavailable": fcount("unavailable"),
        "recent_updates": store.recent_updates(hospital_id),
    }


# ----------------------------------------------------------------------------- super admin
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=8, max_length=200)
    role: Literal["super_admin", "hospital_admin"]
    hospital_id: str | None = Field(default=None, max_length=32)


@router.get("/api/hadmin/users")
def hadmin_users(user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    return {"users": _store().list_users()}


@router.post("/api/hadmin/users")
def hadmin_create_user(req: UserCreate, user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    if req.role == "hospital_admin" and (not req.hospital_id or not _state["directory"].get(req.hospital_id)):
        raise HTTPException(422, "Choose a valid hospital for a hospital admin.")
    return _guard(_store().create_user, req.username, req.password, req.role, req.hospital_id, actor=user)


@router.delete("/api/hadmin/users/{username}")
def hadmin_delete_user(username: str, user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    _guard(_store().delete_user, username, user)
    return {"ok": True}


class ScraperStart(BaseModel):
    categories: list[str] | None = Field(default=None, max_length=10)
    max_sources: int = Field(default=11, ge=1, le=50)
    max_pages_per_source: int = Field(default=25, ge=1, le=200)
    discover_links: bool = True
    force: bool = False
    run_validation: bool = True
    run_index: bool = True


@router.post("/api/hadmin/scraper/start")
def scraper_start(req: ScraperStart, user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    try:
        return _state["job"].start(req.model_dump())
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None


@router.post("/api/hadmin/scraper/{action}")
def scraper_control(action: Literal["pause", "resume", "stop"], user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    getattr(_state["job"], action)()
    return _state["job"].status()


@router.get("/api/hadmin/scraper/status")
def scraper_status(user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    return _state["job"].status()


@router.get("/api/hadmin/validation/report")
def validation_report(user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    from app.scraper_job import build_validation_pipeline

    return build_validation_pipeline(BASE_DIR).summarize_ledger()


@router.post("/api/hadmin/validation/run")
def validation_run(user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    try:
        return _state["job"].start_validation_only()
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None


@router.post("/api/hadmin/rag/index")
def rag_index(user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    res = _state["index"]()
    if res.get("error"):
        raise HTTPException(503, res["error"])
    return res


@router.get("/api/hadmin/rag/health")
def rag_health_admin(user: dict[str, Any] = Depends(super_admin)) -> dict[str, Any]:
    vs = _state["vs"]()
    return {"rag_ready": _state["rag"]() is not None and vs is not None, "vector_store": vs.stats() if vs is not None else None}


# ---------------------------------------------------------------- government reference rates
from app import reference_rates  # noqa: E402


@router.get("/api/reference/rates")
def api_reference_rates(q: str = Query(..., min_length=2, max_length=120),
                        district: str = Query("Bhopal", max_length=60),
                        limit: int = Query(10, ge=1, le=50)) -> dict:
    """CGHS 2025 ceilings (tier from district) + AIIMS Bhopal published charges."""
    if not reference_rates.available():
        raise HTTPException(status_code=503, detail="Reference rates not ingested. Run: python -m Scraper.ingest_user_pdfs <folder>")
    return reference_rates.search(q, district=district, limit=limit)


@router.get("/api/reference/summary")
def api_reference_summary() -> dict:
    return reference_rates.summary()


@router.get("/api/reference/bhopal-supplement")
def api_bhopal_supplement() -> dict:
    """User-supplied Bhopal hospital facts and disease records — unverified, never ranked."""
    return reference_rates.bhopal_supplement()
