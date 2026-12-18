"""Connection check — run this after setting TURSO_* to confirm the database works.
Usage: python check_db.py        (never prints your token)"""
from sqlalchemy import text, inspect
from app import app
from models import db

with app.app_context():
    backend = db.engine.dialect.name + "+" + db.engine.dialect.driver
    with db.engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    tables = inspect(db.engine).get_table_names()
    print(f"OK — connected via {backend}. Tables: {', '.join(tables) or '(none yet)'}")
