"""Create an account, or reset its password.

    python manage_users.py <username> "<full name>"

Asks for the password, or reads it from the NEW_PASSWORD environment variable.
"""
import getpass
import os
import sys

from auth import save_user
from db import engine, init_db

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    password = os.environ.get("NEW_PASSWORD") or getpass.getpass("Password: ")
    init_db()
    try:
        with engine.begin() as conn:
            save_user(conn, sys.argv[1], sys.argv[2], password)
    except ValueError as exc:
        sys.exit(str(exc))
    print(f"Account {sys.argv[1].strip().lower()} is ready.")
