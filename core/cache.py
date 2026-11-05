import sqlite3
import json
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "lyrica.db"


def get_cached(key):
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS lyrics (
                cache_key TEXT PRIMARY KEY,
                data TEXT NOT NULL
            )
        """)

        row = db.execute(
            "SELECT data FROM lyrics WHERE cache_key = ?",
            (key,)
        ).fetchone()

    return json.loads(row[0]) if row else None


def save_cached(key, data):
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS lyrics (
                cache_key TEXT PRIMARY KEY,
                data TEXT NOT NULL
            )
        """)

        db.execute(
            "INSERT OR REPLACE INTO lyrics (cache_key, data) VALUES (?, ?)",
            (key, json.dumps(data, ensure_ascii=False))
        )