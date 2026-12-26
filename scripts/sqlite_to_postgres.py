"""One-time copy of an old SQLite database (beyond_hire.db) into Postgres.

    python -m scripts.sqlite_to_postgres                      copies data/beyond_hire.db
    python -m scripts.sqlite_to_postgres path/to/other.db

Stop the app first, and run `alembic upgrade head` so the tables exist. The SQLite file is only read, never
changed. Postgres must be empty. Everything is copied in one go: if any part fails, nothing is saved.
Resume files are not touched; they stay in DATA_DIR/resumes.
"""
import argparse
import json
import sqlite3
from pathlib import Path

from sqlalchemy import func, insert, select, text
from sqlalchemy.dialects.postgresql import JSONB

from app.core import config
from app.core.database import check_ready, session_scope
from app.core.models import Base, strip_nul

BATCH = 500


def convert(table, row):
    """SQLite stored JSON as text; Postgres stores it as real JSON."""
    out = strip_nul(dict(row))
    for col in table.columns:
        if isinstance(col.type, JSONB) and out.get(col.name) is not None:
            out[col.name] = strip_nul(json.loads(out[col.name])) if out[col.name] else None
    return out


def copy(source: Path):
    if not source.is_file():
        raise SystemExit(f"No SQLite database at {source}")
    check_ready()
    tables = Base.metadata.sorted_tables  # parents before children, so links between tables are always valid
    old = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    old.row_factory = sqlite3.Row
    # The old database stopped changing when the app moved to Postgres, so it doesn't have the newer tables
    in_old = {r["name"] for r in old.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    try:
        with session_scope() as s:
            filled = [t.name for t in tables if s.scalar(select(func.count()).select_from(t))]
            if filled:
                raise SystemExit(f"Postgres already has data in: {', '.join(filled)}. Nothing was copied.")
            last_ids = {r["name"]: r["seq"] for r in old.execute("SELECT name, seq FROM sqlite_sequence")}
            for t in (t for t in tables if t.name in in_old):
                cur, n = old.execute(f'SELECT * FROM "{t.name}"'), 0
                while rows := cur.fetchmany(BATCH):
                    s.execute(insert(t), [convert(t, r) for r in rows])
                    n += len(rows)
                saved = s.scalar(select(func.count()).select_from(t))
                if saved != n:
                    raise RuntimeError(f"{t.name}: read {n} rows but saved {saved}")
                # new rows must continue after the old ids, not start again from 1
                if last_ids.get(t.name):
                    s.execute(text("SELECT setval(pg_get_serial_sequence(:t, 'id'), :n)"), {"t": t.name, "n": last_ids[t.name]})
                print(f"  {t.name:<17} {n} rows")
    finally:
        old.close()
    print("Done. The SQLite file was not changed; keep it as a backup.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Copy an old SQLite database into Postgres (one time).")
    ap.add_argument("source", nargs="?", type=Path, default=config.DB_PATH)
    copy(ap.parse_args().source)
