from contextlib import contextmanager
from pathlib import Path
import sqlite3


class Database:
    def __init__(self, profile, location, clock=None):
        if profile not in {"sqlite", "postgresql"} or not location:
            raise ValueError("Choose a configured database profile")
        self.profile, self.location, self.clock = profile, location, clock
        self.pg = profile == "postgresql"
        if self.pg and not str(location).startswith(("postgresql://", "postgres://")):
            raise ValueError("PostgreSQL requires a trial DSN")
        if not self.pg:
            Path(location).parent.mkdir(parents=True, exist_ok=True)
        self.migrate()

    @contextmanager
    def transaction(self):
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            con = psycopg.connect(self.location, row_factory=dict_row, connect_timeout=5)
        else:
            con = sqlite3.connect(self.location, timeout=10)
            con.row_factory = sqlite3.Row
        try:
            if not self.pg:
                con.execute("PRAGMA foreign_keys=ON")
                con.execute("BEGIN IMMEDIATE")

            def query(sql, *params):
                return con.execute(sql.replace("?", "%s") if self.pg else sql, params)

            yield query
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    def now(self, q):
        if self.clock:
            return self.clock()
        expr = "extract(epoch from clock_timestamp())" if self.pg else "(julianday('now')-2440587.5)*86400"
        return float(q(f"SELECT {expr} AS stamp").fetchone()["stamp"])

    def migrate(self):
        root = Path(__file__).parent / "migrations"
        with self.transaction() as q:
            if self.pg:
                q("SELECT pg_advisory_xact_lock(48120471)")
                q("SELECT postgis_version()")
            elif q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone():
                if not q("SELECT name FROM sqlite_master WHERE name='sg_schema'").fetchone():
                    raise ValueError("Refusing to modify a non-catalogue SQLite database")
            q("CREATE TABLE IF NOT EXISTS sg_schema (version INTEGER PRIMARY KEY)")
            version = q("SELECT version FROM sg_schema").fetchone()
            current = version["version"] if version else 0
            if current not in (0, 1, 2, 3):
                raise ValueError("Unknown catalogue version")
            for number in range(current + 1, 4):
                folders = ("common", self.profile) if number == 1 else ("common",)
                for folder in folders:
                    for sql in (root / folder / f"{number:03}.sql").read_text("utf8").split(";"):
                        if sql.strip():
                            q(sql)
                q("DELETE FROM sg_schema")
                q("INSERT INTO sg_schema VALUES (?)", number)
