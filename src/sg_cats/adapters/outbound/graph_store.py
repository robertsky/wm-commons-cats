from sg_cats.domains.categories.model import category
from .category_index import Graph, validate


class GraphStore:
    """Import complete immutable generations. Only the active pointer changes."""

    def __init__(self, db):
        self.db = db

    def promote(self, path, scope):
        with Graph(path) as graph:
            if graph.version != 3 or graph.seed or not graph.completed or graph.scope != scope:
                raise ValueError("Expected a complete snapshot of the current scope")
            validate(graph.con)
            version = graph.generation
            with self.db.transaction() as q:
                if self.db.pg:
                    q("SELECT pg_advisory_xact_lock(48120472)")
                current = q("""SELECT generation,completed FROM active_graph
                               JOIN graph_versions USING(generation)""").fetchone()
                if current and current["generation"] == version:
                    return version
                if current and current["completed"] > graph.completed:
                    raise ValueError("Snapshot older than current generation")
                q("INSERT INTO graph_versions VALUES (?,?,?)", version, scope, graph.completed)
                self._stage(q, graph)
                q("""INSERT INTO active_graph VALUES (1,?) ON CONFLICT(singleton)
                     DO UPDATE SET generation=excluded.generation""", version)
            return version

    def _stage(self, q, graph):
        for table, select, width in [
            ("nodes", """SELECT title,depth,coalesce(status,'exists'),coalesce(description,''),
                         wikidata,target FROM nodes LEFT JOIN details USING(title)""", 7),
            ("edges", "SELECT parent,child FROM edges", 3),
            ("skipped", "SELECT parent,child FROM skipped", 3),
        ]:
            rows = graph.con.execute(select)
            fields = ",".join(["?"] * width)
            while batch := rows.fetchmany(250):
                sql = ",".join([f"({fields})"] * len(batch))
                values = [value for row in batch for value in (graph.generation, *row)]
                q(f"INSERT INTO graph_{table} VALUES {sql}", *values)
            actual = q(f"SELECT count(*) AS n FROM graph_{table} WHERE generation=?",
                       graph.generation).fetchone()["n"]
            if actual != graph.con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]:
                raise ValueError("Graph staging count mismatch")

    def pin(self):
        with self.db.transaction() as q:
            row = q("SELECT generation FROM active_graph").fetchone()
            if not row:
                raise LookupError("No full graph has been imported")
            return row["generation"]

    def children(self, generation, title):
        with self.db.transaction() as q:
            return [r["child"] for r in q("""SELECT child FROM graph_edges
                WHERE generation=? AND parent=? ORDER BY child""", generation, category(title))]
