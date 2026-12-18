"""One-time upgrade for an EXISTING database created by the old version.

* adds the new columns (existing users are marked email-verified so nobody is locked out)
* moves profile pictures from static/uploads/ into the database
Safe to run more than once. Back up first! Usage: python upgrade_db.py
"""
import os
from sqlalchemy import inspect, text
from app import app
from images import process_avatar
from models import db, User

NEW_COLUMNS = {
    "email_verified": "BOOLEAN NOT NULL DEFAULT 1",
    "verification_sent_at": "DATETIME",
    "is_admin": "BOOLEAN NOT NULL DEFAULT 0",
    "show_on_leaderboard": "BOOLEAN NOT NULL DEFAULT 1",
    "avatar_data": "BLOB",
}

with app.app_context():
    existing = {c["name"] for c in inspect(db.engine).get_columns("users")}
    with db.engine.begin() as conn:
        for name, ddl in NEW_COLUMNS.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))
                print(f"added users.{name}")

    moved = 0
    folder = os.path.join(app.root_path, "static", "uploads")
    for user in User.query.all():
        if user.avatar and user.avatar != "default.svg" and "." in user.avatar:  # old file-style name
            path = os.path.join(folder, os.path.basename(user.avatar))
            data = None
            if os.path.exists(path):
                with open(path, "rb") as fh:
                    import io
                    data = process_avatar(io.BytesIO(fh.read()))
            if data:
                import hashlib
                user.avatar_data = data
                user.avatar = hashlib.sha256(data).hexdigest()[:12]
                moved += 1
            else:
                user.avatar = "default.svg"
    db.session.commit()
    print(f"moved {moved} profile picture(s) into the database. Done.")
