from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "lyrica.db"

_initialized_paths: set[str] = set()


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    target = Path(db_path or DB_PATH)
    conn = sqlite3.connect(target, timeout=5.0)
    key = str(target.resolve())
    if key not in _initialized_paths:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS lyrics (
                cache_key TEXT PRIMARY KEY,
                data TEXT NOT NULL
            )
        """)
        conn.commit()
        _initialized_paths.add(key)
    return conn


def get_cached(key: str, db_path: Path | None = None) -> dict | None:
    with _connect(db_path) as db:
        row = db.execute(
            "SELECT data FROM lyrics WHERE cache_key = ?",
            (key,),
        ).fetchone()

    if not row:
        return None

    data = json.loads(row[0])
    if not isinstance(data, dict):
        return None

    ttl = data.get("ttlSeconds")
    cached_at = data.get("cachedAt")
    if (
        isinstance(ttl, (int, float))
        and isinstance(cached_at, (int, float))
        and time.time() - cached_at > ttl
    ):
        return None

    return data


def save_cached(
    key: str,
    data: dict,
    ttl_seconds: float | None = None,
    db_path: Path | None = None,
) -> None:
    payload = dict(data)
    payload["cachedAt"] = time.time()
    if ttl_seconds is not None:
        payload["ttlSeconds"] = ttl_seconds
    else:
        payload.pop("ttlSeconds", None)

    with _connect(db_path) as db:
        db.execute(
            "INSERT OR REPLACE INTO lyrics (cache_key, data) VALUES (?, ?)",
            (key, json.dumps(payload, ensure_ascii=False)),
        )
        db.commit()
