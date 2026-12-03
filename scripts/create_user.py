"""Create or reset a user from the command line.
Usage (from project root):  PYTHONPATH=backend python scripts/create_user.py <username> <admin|employee> [full name]
The password is read from the prompt, never from argv/shell history."""
import getpass
import sys

from app.core.security import hash_password
from app.storage import users_repo
from app.storage.sqlite_db import init_db

if len(sys.argv) < 3 or sys.argv[2] not in ("admin", "employee"):
    sys.exit(__doc__)
init_db()
username, role, name = sys.argv[1], sys.argv[2], " ".join(sys.argv[3:])
pw = getpass.getpass("Password (min 8 chars): ")
if len(pw) < 8:
    sys.exit("Password too short")
existing = users_repo.get_by_username(username)
if existing:
    users_repo.update_user(existing["id"], role=role, password_hash=hash_password(pw), is_active=True)
    print(f"Updated {username}")
else:
    users_repo.create_user(username, pw, role, name)
    print(f"Created {username} ({role})")
