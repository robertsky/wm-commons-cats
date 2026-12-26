from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from sg_cats.domains.categories.model import Category, ROOT, Status, category


@contextmanager
def writer_lock(path):
    with path.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def validate(con):
    if con.execute("PRAGMA quick_check").fetchone() != ("ok",):
        raise ValueError("Corrupt graph")
    if not con.execute("SELECT 1 FROM nodes WHERE title=? AND depth=0", (ROOT,)).fetchone():
        raise ValueError("Missing root")
    if con.execute("SELECT 1 FROM nodes WHERE done IS NOT 1 LIMIT 1").fetchone():
        raise ValueError("Incomplete graph")
    if con.execute("""SELECT 1 FROM nodes n WHERE n.title<>? AND NOT EXISTS
                      (SELECT 1 FROM edges e JOIN nodes p ON p.title=e.parent
                       WHERE e.child=n.title AND n.depth=p.depth+1) LIMIT 1""", (ROOT,)).fetchone():
        raise ValueError("Unreachable node or inconsistent depth")
    if con.execute("""SELECT 1 FROM edges e LEFT JOIN nodes p ON p.title=e.parent
                      LEFT JOIN nodes c ON c.title=e.child
                      WHERE p.title IS NULL OR c.title IS NULL LIMIT 1""").fetchone():
        raise ValueError("Broken edge")


class SQLiteIndex:
    def __init__(self, path, accepts, scope_version):
        self.path = Path(path).resolve()
        if self.path.suffix in {".partial", ".lock"}:
            raise ValueError("Choose a snapshot path, not a staging or lock file")
        self.accepts = accepts
        self.scope_version = scope_version

    def writer(self):
        return writer_lock(self.path.with_suffix(".sqlite.lock"))

    def completed(self):
        if not self.path.exists():
            return None
        with closing(readonly(self.path)) as con:
            if con.execute("PRAGMA user_version").fetchone()[0] != 3:
                return None
            row = con.execute("SELECT completed FROM metadata WHERE scope=?",
                              (self.scope_version,)).fetchone()
            return row[0] if row else None

    def rebuild(self, fetch, seed):
        stage = self.path.with_suffix(".seed.partial" if seed else ".partial")
        if seed and (self.path.exists() or self.path.with_suffix(".partial").exists()):
            raise FileExistsError("Refusing to overwrite a snapshot or pending crawl")
        if self.path.exists():
            with Graph(self.path) as current:
                if current.con.execute("SELECT 1 FROM nodes WHERE title=?", (ROOT,)).fetchone() is None:
                    raise ValueError("Refusing to replace an unrelated database")
        with closing(sqlite3.connect(stage)) as con:
            self._prepare(con, seed)
            while row := con.execute("SELECT title,depth FROM nodes WHERE done=0 ORDER BY depth LIMIT 1").fetchone():
                title, depth = row
                items = list(fetch(title))
                with con:
                    for child, leaf in items:
                        detail = Category(child) if isinstance(child, str) else child
                        name = detail.title
                        if not self.accepts(name):
                            con.execute("INSERT OR IGNORE INTO skipped VALUES (?,?)", (title, name))
                            continue
                        con.execute("INSERT OR IGNORE INTO nodes VALUES (?,?,?)", (name, depth+1, leaf))
                        con.execute("INSERT OR IGNORE INTO edges VALUES (?,?)", (title, name))
                        con.execute("INSERT OR REPLACE INTO details VALUES (?,?,?,?,?)",
                                    (name, detail.status.value, detail.description, detail.wikidata, detail.target))
                    con.execute("UPDATE nodes SET done=1 WHERE title=?", (title,))
            validate(con)
            with con:
                if con.execute("SELECT sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0] and sqlite3.sqlite_version_info >= (3, 34):
                    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS titles USING fts5(name, tokenize='trigram')")
                    con.execute("DELETE FROM titles")
                    con.executemany("INSERT INTO titles(rowid,name) VALUES (?,?)",
                                    ((key, title[9:].casefold()) for key, title in
                                     con.execute("SELECT rowid,title FROM nodes")))
                con.execute("UPDATE metadata SET completed=coalesce(completed,?)",
                            (None if seed else time.time(),))
        os.replace(stage, self.path)

    def _prepare(self, con, seed):
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version == 3:
            if con.execute("SELECT scope,seed FROM metadata").fetchone() == (self.scope_version, seed):
                return
        elif version not in (0, 2):
            raise ValueError("Unknown staging version")
        elif version == 0 and con.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
            raise ValueError("Unrecognised staging database")
        con.executescript("""
            BEGIN;
            CREATE TABLE IF NOT EXISTS nodes(title TEXT PRIMARY KEY, depth INTEGER, done INTEGER);
            CREATE INDEX IF NOT EXISTS queue ON nodes(done, depth);
            CREATE TABLE IF NOT EXISTS edges(parent TEXT, child TEXT, PRIMARY KEY(parent, child));
            CREATE INDEX IF NOT EXISTS reverse_edges ON edges(child);
            CREATE TABLE IF NOT EXISTS skipped(parent TEXT, child TEXT, PRIMARY KEY(parent,child));
            CREATE TABLE IF NOT EXISTS details(title TEXT PRIMARY KEY, status TEXT, description TEXT,
                                               wikidata TEXT, target TEXT);
            DROP TABLE IF EXISTS metadata;
            CREATE TABLE metadata(completed REAL, generation TEXT, scope TEXT, seed INTEGER);
            DELETE FROM nodes;
            DELETE FROM edges;
            DELETE FROM skipped;
            DELETE FROM details;
            PRAGMA user_version=3;
        """)
        with con:
            con.execute("INSERT INTO metadata VALUES (NULL,?,?,?)", (uuid4().hex, self.scope_version, seed))
            con.execute("INSERT INTO nodes VALUES (?,0,0)", (ROOT,))


class Graph:
    """One read-only SQLite handle pins a generation until the context exits."""

    def __init__(self, path):
        self.path = Path(path)

    def __enter__(self):
        self.con = readonly(self.path)
        try:
            self.con.execute("BEGIN")
            self.version = self.con.execute("PRAGMA user_version").fetchone()[0]
            if self.version == 3:
                self.completed, self.generation, self.scope, self.seed = self.con.execute(
                    "SELECT completed,generation,scope,seed FROM metadata").fetchone()
            elif self.version == 2:
                self.completed, = self.con.execute("SELECT completed FROM metadata").fetchone()
                self.seed = self.completed is None
                self.generation = f"legacy-{self.completed}"
            else:
                raise ValueError("Unsupported graph")
            return self
        except BaseException:
            self.con.close()
            raise

    def __exit__(self, *args):
        self.con.close()

    def lookup(self, title):
        name = category(title)
        if self.version == 3:
            row = self.con.execute("SELECT status,description,wikidata,target FROM details WHERE title=?",
                                   (name,)).fetchone()
            if row:
                return Category(name, Status(row[0]), *row[1:])
        found = self.con.execute("SELECT 1 FROM nodes WHERE title=?", (name,)).fetchone()
        return Category(name, Status.EXISTS if found else Status.LOCAL_MISS)

    def related(self, title, direction="children"):
        name = category(title)
        if direction == "children":
            rows = self.con.execute("SELECT child FROM edges WHERE parent=? ORDER BY child", (name,))
        else:
            source, dest = {"ancestors": ("child", "parent"),
                            "descendants": ("parent", "child")}[direction]
            rows = self.con.execute(f"""WITH RECURSIVE reachable(t) AS (
                SELECT ? UNION SELECT e.{dest} FROM edges e JOIN reachable r ON e.{source}=r.t
                ) SELECT t FROM reachable WHERE t<>? ORDER BY t""", (name, name))
        return [row[0] for row in rows]

    def search(self, text, limit=50):
        term = text.replace("_", " ").casefold().removeprefix("category:").strip()
        self.con.create_function("fold", 1, str.casefold)
        source = "nodes"
        args = []
        if (len(term) >= 3 and sqlite3.sqlite_version_info >= (3, 34)
                and self.con.execute("SELECT sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0]
                and self.con.execute("SELECT 1 FROM sqlite_master WHERE name='titles'").fetchone()):
            source = "nodes JOIN titles ON nodes.rowid=titles.rowid AND titles MATCH ?"
            args.append('"' + term.replace('"', '""') + '"')
        rows = self.con.execute(f"""SELECT title FROM {source} WHERE instr(fold(substr(title,10)), ?) > 0
            ORDER BY instr(fold(substr(title,10)), ?),length(title),title LIMIT ?""",
                                (*args, term, term, max(1, min(limit, 500))))
        return [r[0] for r in rows]

    def skipped(self, limit=100):
        return self.con.execute("SELECT parent,child FROM skipped ORDER BY parent,child LIMIT ?",
                                (limit,)).fetchall()
