import json
from dataclasses import asdict
from sg_cats.domains.security.authority import require_reviewer
from sg_cats.shared.records import Conflict, Decision, Lease


def encode(record):
    return json.dumps(asdict(record), sort_keys=True)


class Catalogue:
    def __init__(self, db, ttl=60):
        self.db, self.ttl = db, ttl

    def enqueue(self, work):
        with self.db.transaction() as q:
            q("INSERT INTO jobs(id,inputs,state) VALUES (?,?,'ready') ON CONFLICT DO NOTHING",
              work.key, encode(work))

    def _lock(self, q, key):
        suffix = " FOR UPDATE" if self.db.pg else ""
        row = q("SELECT * FROM jobs WHERE id=?" + suffix, key).fetchone()
        if not row:
            raise Conflict("Unknown job")
        return row

    def _active(self, q, lease):
        row = self._lock(q, lease.job)
        if (row["state"] != "claimed" or row["privacy"] or row["security"]
                or row["owner"] != lease.owner or row["generation"] != lease.generation
                or row["until_at"] <= self.db.now(q)):
            raise Conflict("Invalid lease")

    def _expire_attempt(self, q, key, generation):
        attempt = q("SELECT * FROM attempts WHERE job=? AND generation=?", key, generation).fetchone()
        if not attempt:
            return False
        if attempt["state"] == "reserved":
            q("UPDATE quota SET used=used-1 WHERE bucket=? AND window_start=?",
              attempt["bucket"], attempt["window_start"])
            q("UPDATE attempts SET state='released' WHERE job=? AND generation=?", key, generation)
        elif attempt["state"] in ("sent", "unknown"):
            q("UPDATE attempts SET state='unknown' WHERE job=? AND generation=?", key, generation)
            return True
        return False

    def claim(self, key, owner):
        with self.db.transaction() as q:
            row = self._lock(q, key)
            now = self.db.now(q)
            if row["privacy"] or row["security"]:
                return None
            if row["state"] == "claimed" and row["until_at"] <= now:
                if self._expire_attempt(q, key, row["generation"]):
                    q("UPDATE jobs SET state='unknown' WHERE id=?", key)
                    return None
            elif row["state"] != "ready":
                return None
            generation = row["generation"] + 1
            q("UPDATE jobs SET state='claimed',generation=?,owner=?,until_at=? WHERE id=?",
              generation, owner, now+self.ttl, key)
            return Lease(key, owner, generation)

    def heartbeat(self, lease):
        with self.db.transaction() as q:
            self._active(q, lease)
            q("UPDATE jobs SET until_at=? WHERE id=?", self.db.now(q)+self.ttl, lease.job)

    def reserve(self, lease, bucket, window_seconds, limit):
        if window_seconds <= 0 or limit <= 0:
            raise ValueError("Invalid budget")
        with self.db.transaction() as q:
            self._active(q, lease)
            window = int(self.db.now(q) // window_seconds) * window_seconds
            result = q("""INSERT INTO quota VALUES (?,?,1)
                ON CONFLICT(bucket,window_start) DO UPDATE SET used=quota.used+1
                WHERE quota.used < ?""", bucket, window, limit)
            if result.rowcount == 0:
                return False
            q("INSERT INTO attempts VALUES (?,?,?,?,'reserved')",
              lease.job, lease.generation, bucket, window)
            return True

    def dispatch_intent(self, lease):
        with self.db.transaction() as q:
            self._active(q, lease)
            if not q("""UPDATE attempts SET state='sent'
                        WHERE job=? AND generation=? AND state='reserved'""",
                     lease.job, lease.generation).rowcount:
                raise Conflict("Missing reservation")

    def _propose(self, q, key, rev, proposal):
        q("INSERT INTO proposals VALUES (?,?,?)", key, rev, encode(proposal))
        q("UPDATE jobs SET state='review',revision=?,owner=NULL,until_at=NULL WHERE id=?", rev, key)

    def finish(self, lease, proposal):
        with self.db.transaction() as q:
            self._active(q, lease)
            q("UPDATE attempts SET state='complete' WHERE job=? AND generation=?",
              lease.job, lease.generation)
            self._propose(q, lease.job, 1, proposal)

    def _current(self, q, key, revision):
        row = self._lock(q, key)
        if row["revision"] != revision or not revision or row["security"] or row["privacy"]:
            raise Conflict("Held or superseded")
        return row

    def revise(self, actor, key, revision, proposal):
        require_reviewer(actor)
        with self.db.transaction() as q:
            self._current(q, key, revision)
            self._propose(q, key, revision+1, proposal)

    def decide(self, actor, key, revision, outcome, *, grouped=False):
        require_reviewer(actor)
        if outcome not in {"approved", "rejected"}:
            raise ValueError("Invalid decision")
        with self.db.transaction() as q:
            if self._current(q, key, revision)["state"] != "review":
                raise Conflict("Already decided")
            if grouped:
                body = q("SELECT body FROM proposals WHERE job=? AND revision=?", key, revision).fetchone()
                if json.loads(body["body"])["person_id"]:
                    raise Conflict("Individual decision required")
            decision = Decision(key, revision, outcome, actor.value, self.db.now(q))
            q("INSERT INTO decisions VALUES (?,?,?,?,?)", key, revision, outcome, actor.value, decision.at)
            q("UPDATE jobs SET state=? WHERE id=?", outcome, key)
            return decision

    def hold(self, key, kind):
        if kind not in {"privacy", "security"}:
            raise ValueError("Invalid hold")
        with self.db.transaction() as q:
            row = self._lock(q, key)
            self._expire_attempt(q, key, row["generation"])
            q(f"UPDATE jobs SET {kind}=1,state='held',generation=generation+1 WHERE id=?", key)

    def snapshot(self, key):
        with self.db.transaction() as q:
            row = dict(self._lock(q, key))
            row["inputs"] = json.loads(row["inputs"])
            rows = q("""SELECT p.revision,p.body,d.outcome,d.operator,d.at
                FROM proposals p LEFT JOIN decisions d USING(job,revision)
                WHERE p.job=? ORDER BY p.revision""", key)
            row["history"] = [dict(r) for r in rows]
            for item in row["history"]:
                item["body"] = json.loads(item["body"])
            return row

    def register(self, artifact, lifecycle):
        with self.db.transaction() as q:
            q("INSERT INTO deletions VALUES (?,?,?,NULL)", artifact, lifecycle.value,
              lifecycle.deadline(self.db.now(q)))

    def sweep(self, delete):
        with self.db.transaction() as q:
            due = q("SELECT artifact FROM deletions WHERE due<=? AND deleted_at IS NULL",
                    self.db.now(q)).fetchall()
        for item in due:
            delete(item["artifact"])
            with self.db.transaction() as q:
                q("UPDATE deletions SET deleted_at=? WHERE artifact=?", self.db.now(q), item["artifact"])
