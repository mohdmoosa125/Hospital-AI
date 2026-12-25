"""Create an admin account for the hospital dashboard.

    python scripts/create_admin.py <username> <password> super_admin
    python scripts/create_admin.py <username> <password> hospital_admin <HOSPITAL_ID>

Passwords are stored as PBKDF2 hashes in data/admin.sqlite3 (gitignored).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.admin_store import AdminStore  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__)
        raise SystemExit(2)
    user, pwd, role = sys.argv[1:4]
    hid = sys.argv[4] if len(sys.argv) > 4 else None
    print(AdminStore().create_user(user, pwd, role, hid))
