"""Explicit SQL migration runner: PYTHONPATH=backend python -m app.db.migrate."""
from pathlib import Path
import os, re, sys
import psycopg

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
PATTERN = re.compile(r"^(\d{3}[a-z]?)_[a-z0-9_]+\.sql$")

def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    files, seen = [], set()
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        match = PATTERN.match(path.name)
        if not match:
            continue
        version = match.group(1)
        if version in seen:
            raise RuntimeError(f"Duplicate migration version: {version}")
        seen.add(version)
        files.append((version, path))
    with psycopg.connect(url) as conn:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtext('aquaconta_schema_migrations'))")
            exists = conn.execute("SELECT to_regclass('public.schema_migrations') IS NOT NULL").fetchone()[0]
            if not exists:
                raise RuntimeError("schema_migrations is missing; bootstrap migrations first")
            for version, path in files:
                applied = conn.execute("SELECT name FROM schema_migrations WHERE version=%s", (version,)).fetchone()
                if applied:
                    print(f"SKIP {version}: already recorded as {applied[0]}")
                    continue
                name = path.stem[len(version) + 1:]
                print(f"APPLY {version}: {name}")
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute(
                    "INSERT INTO schema_migrations(version,name) VALUES (%s,%s) ON CONFLICT (version) DO NOTHING",
                    (version, name),
                )
                recorded = conn.execute(
                    "SELECT name FROM schema_migrations WHERE version=%s", (version,)
                ).fetchone()
                if recorded is None or recorded[0] != name:
                    raise RuntimeError(
                        f"Migration {version} was recorded with an unexpected name: "
                        f"{recorded[0] if recorded else 'missing'}"
                    )
    print("Migration check complete.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
