"""Writable hospital-admin store layered over the read-only catalogue.

The catalogue (app/db.py) is rebuilt from data/*.json and opened read-only. Everything a
hospital administrator edits lives here instead, in data/admin.sqlite3 (gitignored), so a
reseed never loses admin edits:

- users / sessions        PBKDF2 passwords, bearer tokens, roles (super_admin | hospital_admin)
- hospital_overrides      name, address, phone, GPS, departments set by the hospital
- doctors                 seeded once from the published catalogue lists (status not_confirmed)
                          plus doctors added by admins
- facility_status         ICU / MRI / CT / Lab / Emergency / Pharmacy / other: available|limited|unavailable
- audit                   who changed what, when (no patient data is ever stored)

Nothing here is invented: availability is "not_confirmed" until an admin sets it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

DOCTOR_STATUSES = ("available", "unavailable", "busy", "on_leave", "not_confirmed")
FACILITY_STATUSES = ("available", "limited", "unavailable")
STANDARD_FACILITIES = ("ICU", "MRI", "CT Scan", "Laboratory", "Emergency", "Pharmacy", "X-Ray", "Ultrasound", "Blood Bank", "Dialysis")
ROLES = ("super_admin", "hospital_admin")
SESSION_HOURS = 8
PBKDF2_ROUNDS = 200_000

_lock = threading.RLock()


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def resolve_admin_db_path() -> Path:
    env = os.environ.get("ADMIN_DB_PATH")
    if env:
        return Path(env)
    return DATA_DIR / "admin.sqlite3"


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(rounds)).hex()
        return secrets.compare_digest(calc, digest)
    except (ValueError, TypeError):
        return False


class PermissionDenied(Exception):
    pass


class AdminStore:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or resolve_admin_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    # ------------------------------------------------------------------ infra
    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with _lock, self._conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('super_admin','hospital_admin')),
                    hospital_id TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hospital_overrides (
                    hospital_id TEXT PRIMARY KEY,
                    hospital_name TEXT,
                    address TEXT,
                    phone TEXT,
                    latitude REAL,
                    longitude REAL,
                    departments TEXT,
                    facilities TEXT,
                    updated_at TEXT NOT NULL,
                    updated_by TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS doctors (
                    doctor_id TEXT PRIMARY KEY,
                    hospital_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    specialization TEXT NOT NULL,
                    department TEXT,
                    consultation_hours TEXT,
                    status TEXT NOT NULL DEFAULT 'not_confirmed',
                    status_updated_at TEXT,
                    status_updated_by TEXT,
                    origin TEXT NOT NULL DEFAULT 'admin',
                    source_url TEXT,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_doctors_hospital ON doctors(hospital_id);
                CREATE TABLE IF NOT EXISTS facility_status (
                    hospital_id TEXT NOT NULL,
                    facility TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('available','limited','unavailable')),
                    note TEXT,
                    updated_at TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    PRIMARY KEY (hospital_id, facility)
                );
                CREATE TABLE IF NOT EXISTS audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    username TEXT NOT NULL,
                    hospital_id TEXT,
                    action TEXT NOT NULL,
                    detail TEXT
                );
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                """
            )

    def _audit(self, c: sqlite3.Connection, user: dict[str, Any], hospital_id: str | None, action: str, detail: str) -> None:
        c.execute(
            "INSERT INTO audit (ts, username, hospital_id, action, detail) VALUES (?,?,?,?,?)",
            (utcnow(), user["username"], hospital_id, action, detail[:400]),
        )

    # ------------------------------------------------------------------ seeding
    def seed_doctors_from_catalog(self, facilities: list[dict[str, Any]]) -> int:
        """Copy published doctor lists into the admin store once. Status stays not_confirmed."""
        with _lock, self._conn() as c:
            if c.execute("SELECT value FROM meta WHERE key='doctors_seeded'").fetchone():
                return 0
            added = 0
            now = utcnow()
            for f in facilities:
                for i, d in enumerate(f.get("doctors") or []):
                    name = str(d.get("name") or "").strip()
                    if not name:
                        continue
                    did = f"{f['hospital_id']}-D{i + 1:02d}"
                    c.execute(
                        """INSERT OR IGNORE INTO doctors (doctor_id, hospital_id, name, specialization, department,
                           consultation_hours, status, origin, source_url, created_at, updated_at)
                           VALUES (?,?,?,?,?,?,'not_confirmed','catalog',?,?,?)""",
                        (did, f["hospital_id"], name, str(d.get("specialty") or "General"),
                         str(d.get("specialty") or ""), str(d.get("timings") or ""), d.get("source_url"), now, now),
                    )
                    added += 1
            c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('doctors_seeded', ?)", (now,))
            return added

    def ensure_bootstrap_admin(self) -> str | None:
        """Create/refresh the super admin from ADMIN_USERNAME / ADMIN_PASSWORD if set."""
        user = os.environ.get("ADMIN_USERNAME")
        pwd = os.environ.get("ADMIN_PASSWORD")
        if not user or not pwd:
            return None
        with _lock, self._conn() as c:
            row = c.execute("SELECT password_hash FROM users WHERE username=?", (user,)).fetchone()
            if row and verify_password(pwd, row["password_hash"]):
                return user
            c.execute(
                "INSERT OR REPLACE INTO users (username, password_hash, role, hospital_id, created_at) VALUES (?,?, 'super_admin', NULL, ?)",
                (user, hash_password(pwd), utcnow()),
            )
        return user

    # ------------------------------------------------------------------ users & auth
    def create_user(self, username: str, password: str, role: str, hospital_id: str | None, *, actor: dict[str, Any] | None = None) -> dict[str, Any]:
        username = username.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.@-]{3,64}", username):
            raise ValueError("Username must be 3–64 letters, digits or _ . @ -")
        if len(password) < 8:
            raise ValueError("Password must be at least 8 characters.")
        if role not in ROLES:
            raise ValueError("Unknown role.")
        if role == "hospital_admin" and not hospital_id:
            raise ValueError("A hospital admin needs a hospital.")
        with _lock, self._conn() as c:
            if c.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                raise ValueError("Username already exists.")
            c.execute(
                "INSERT INTO users (username, password_hash, role, hospital_id, created_at) VALUES (?,?,?,?,?)",
                (username, hash_password(password), role, hospital_id if role == "hospital_admin" else None, utcnow()),
            )
            if actor:
                self._audit(c, actor, hospital_id, "create_user", f"{username} ({role})")
        return {"username": username, "role": role, "hospital_id": hospital_id if role == "hospital_admin" else None}

    def list_users(self) -> list[dict[str, Any]]:
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT username, role, hospital_id, created_at FROM users ORDER BY role, username")]

    def delete_user(self, username: str, actor: dict[str, Any]) -> None:
        if username == actor["username"]:
            raise ValueError("You cannot delete your own account.")
        with _lock, self._conn() as c:
            c.execute("DELETE FROM users WHERE username=?", (username,))
            self._audit(c, actor, None, "delete_user", username)

    def login(self, username: str, password: str) -> dict[str, Any] | None:
        with _lock, self._conn() as c:
            row = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                return None
            token = secrets.token_urlsafe(32)
            expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).replace(microsecond=0).isoformat()
            c.execute("DELETE FROM sessions WHERE expires_at < ?", (utcnow(),))
            c.execute(
                "INSERT INTO sessions (token_hash, username, expires_at) VALUES (?,?,?)",
                (hashlib.sha256(token.encode()).hexdigest(), username, expires),
            )
            return {"token": token, "expires_at": expires, "username": username, "role": row["role"], "hospital_id": row["hospital_id"]}

    def user_for_token(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        with self._conn() as c:
            row = c.execute(
                """SELECT u.username, u.role, u.hospital_id, s.expires_at FROM sessions s
                   JOIN users u ON u.username = s.username WHERE s.token_hash=?""",
                (hashlib.sha256(token.encode()).hexdigest(),),
            ).fetchone()
        if not row or row["expires_at"] < utcnow():
            return None
        return {"username": row["username"], "role": row["role"], "hospital_id": row["hospital_id"]}

    def logout(self, token: str) -> None:
        with _lock, self._conn() as c:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))

    @staticmethod
    def assert_can_edit(user: dict[str, Any], hospital_id: str) -> None:
        if user["role"] == "super_admin":
            return
        if user["role"] == "hospital_admin" and user.get("hospital_id") == hospital_id:
            return
        raise PermissionDenied("You can only edit your own hospital's records.")

    # ------------------------------------------------------------------ hospitals
    def get_override(self, hospital_id: str) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM hospital_overrides WHERE hospital_id=?", (hospital_id,)).fetchone()
        if not row:
            return None
        out = dict(row)
        out["departments"] = json.loads(out["departments"]) if out.get("departments") else None
        out["facilities"] = json.loads(out["facilities"]) if out.get("facilities") else None
        return out

    def all_overrides(self) -> dict[str, dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM hospital_overrides").fetchall()
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            d = dict(r)
            d["departments"] = json.loads(d["departments"]) if d.get("departments") else None
            d["facilities"] = json.loads(d["facilities"]) if d.get("facilities") else None
            out[d["hospital_id"]] = d
        return out

    def update_hospital(self, user: dict[str, Any], hospital_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        self.assert_can_edit(user, hospital_id)
        lat, lng = fields.get("latitude"), fields.get("longitude")
        if (lat is None) != (lng is None):
            raise ValueError("Provide both latitude and longitude, or neither.")
        if lat is not None and not (-90 <= float(lat) <= 90 and -180 <= float(lng) <= 180):
            raise ValueError("Coordinates out of range.")
        cur = self.get_override(hospital_id) or {}
        merged = {
            "hospital_name": fields.get("hospital_name", cur.get("hospital_name")),
            "address": fields.get("address", cur.get("address")),
            "phone": fields.get("phone", cur.get("phone")),
            "latitude": lat if "latitude" in fields else cur.get("latitude"),
            "longitude": lng if "longitude" in fields else cur.get("longitude"),
            "departments": fields.get("departments", cur.get("departments")),
            "facilities": fields.get("facilities", cur.get("facilities")),
        }
        with _lock, self._conn() as c:
            c.execute(
                """INSERT OR REPLACE INTO hospital_overrides
                   (hospital_id, hospital_name, address, phone, latitude, longitude, departments, facilities, updated_at, updated_by)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    hospital_id, merged["hospital_name"], merged["address"], merged["phone"],
                    merged["latitude"], merged["longitude"],
                    json.dumps(merged["departments"], ensure_ascii=False) if merged["departments"] is not None else None,
                    json.dumps(merged["facilities"], ensure_ascii=False) if merged["facilities"] is not None else None,
                    utcnow(), user["username"],
                ),
            )
            changed = ", ".join(sorted(k for k in fields))
            self._audit(c, user, hospital_id, "update_hospital", changed)
        return self.get_override(hospital_id) or {}

    # ------------------------------------------------------------------ doctors
    def list_doctors(self, hospital_id: str | None = None, include_inactive: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM doctors WHERE 1=1"
        args: list[Any] = []
        if hospital_id:
            q += " AND hospital_id=?"
            args.append(hospital_id)
        if not include_inactive:
            q += " AND active=1"
        q += " ORDER BY hospital_id, name"
        with self._conn() as c:
            return [dict(r) for r in c.execute(q, args)]

    def get_doctor(self, doctor_id: str) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM doctors WHERE doctor_id=?", (doctor_id,)).fetchone()
        return dict(row) if row else None

    def add_doctor(self, user: dict[str, Any], hospital_id: str, data: dict[str, Any]) -> dict[str, Any]:
        self.assert_can_edit(user, hospital_id)
        name = str(data.get("name") or "").strip()
        spec = str(data.get("specialization") or "").strip()
        if not name or not spec:
            raise ValueError("Doctor name and specialization are required.")
        did = f"{hospital_id}-A{secrets.token_hex(3).upper()}"
        now = utcnow()
        status = data.get("status") or "not_confirmed"
        if status not in DOCTOR_STATUSES:
            raise ValueError("Unknown status.")
        with _lock, self._conn() as c:
            c.execute(
                """INSERT INTO doctors (doctor_id, hospital_id, name, specialization, department, consultation_hours,
                   status, status_updated_at, status_updated_by, origin, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?, 'admin', ?, ?)""",
                (did, hospital_id, name[:120], spec[:120], str(data.get("department") or spec)[:120],
                 str(data.get("consultation_hours") or "")[:200], status,
                 now if status != "not_confirmed" else None, user["username"] if status != "not_confirmed" else None, now, now),
            )
            self._audit(c, user, hospital_id, "add_doctor", f"{name} · {spec}")
        return self.get_doctor(did) or {}

    def update_doctor(self, user: dict[str, Any], doctor_id: str, data: dict[str, Any]) -> dict[str, Any]:
        doc = self.get_doctor(doctor_id)
        if not doc:
            raise KeyError(doctor_id)
        self.assert_can_edit(user, doc["hospital_id"])
        sets, args = [], []
        for k in ("name", "specialization", "department", "consultation_hours"):
            if k in data and data[k] is not None:
                sets.append(f"{k}=?")
                args.append(str(data[k]).strip()[:200])
        if "active" in data and data["active"] is not None:
            sets.append("active=?")
            args.append(1 if data["active"] else 0)
        if not sets:
            return doc
        sets.append("updated_at=?")
        args.append(utcnow())
        with _lock, self._conn() as c:
            c.execute(f"UPDATE doctors SET {', '.join(sets)} WHERE doctor_id=?", (*args, doctor_id))
            self._audit(c, user, doc["hospital_id"], "update_doctor", f"{doc['name']}: {', '.join(k for k in data)}")
        return self.get_doctor(doctor_id) or {}

    def set_doctor_status(self, user: dict[str, Any], doctor_id: str, status: str) -> dict[str, Any]:
        if status not in DOCTOR_STATUSES or status == "not_confirmed":
            raise ValueError("Status must be available, unavailable, busy or on_leave.")
        doc = self.get_doctor(doctor_id)
        if not doc:
            raise KeyError(doctor_id)
        self.assert_can_edit(user, doc["hospital_id"])
        now = utcnow()
        with _lock, self._conn() as c:
            c.execute(
                "UPDATE doctors SET status=?, status_updated_at=?, status_updated_by=?, updated_at=? WHERE doctor_id=?",
                (status, now, user["username"], now, doctor_id),
            )
            self._audit(c, user, doc["hospital_id"], "doctor_status", f"{doc['name']} → {status}")
        return self.get_doctor(doctor_id) or {}

    # ------------------------------------------------------------------ facilities
    def facility_statuses(self, hospital_id: str | None = None) -> list[dict[str, Any]]:
        with self._conn() as c:
            if hospital_id:
                rows = c.execute("SELECT * FROM facility_status WHERE hospital_id=? ORDER BY facility", (hospital_id,))
            else:
                rows = c.execute("SELECT * FROM facility_status ORDER BY hospital_id, facility")
            return [dict(r) for r in rows]

    def set_facility_status(self, user: dict[str, Any], hospital_id: str, facility: str, status: str, note: str = "") -> dict[str, Any]:
        self.assert_can_edit(user, hospital_id)
        facility = facility.strip()[:60]
        if not facility:
            raise ValueError("Facility name is required.")
        if status not in FACILITY_STATUSES:
            raise ValueError("Status must be available, limited or unavailable.")
        now = utcnow()
        with _lock, self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO facility_status (hospital_id, facility, status, note, updated_at, updated_by) VALUES (?,?,?,?,?,?)",
                (hospital_id, facility, status, note[:200], now, user["username"]),
            )
            self._audit(c, user, hospital_id, "facility_status", f"{facility} → {status}")
        return {"hospital_id": hospital_id, "facility": facility, "status": status, "note": note, "updated_at": now}

    def delete_facility_status(self, user: dict[str, Any], hospital_id: str, facility: str) -> None:
        self.assert_can_edit(user, hospital_id)
        with _lock, self._conn() as c:
            c.execute("DELETE FROM facility_status WHERE hospital_id=? AND facility=?", (hospital_id, facility))
            self._audit(c, user, hospital_id, "facility_removed", facility)

    # ------------------------------------------------------------------ stats
    def recent_updates(self, hospital_id: str | None = None, limit: int = 15) -> list[dict[str, Any]]:
        with self._conn() as c:
            if hospital_id:
                rows = c.execute("SELECT * FROM audit WHERE hospital_id=? ORDER BY id DESC LIMIT ?", (hospital_id, limit))
            else:
                rows = c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(r) for r in rows]
