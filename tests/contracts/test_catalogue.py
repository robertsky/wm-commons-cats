import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import uuid4
import pytest

from sg_cats.bootstrap import build, Settings
from sg_cats.adapters.inbound.scheduler import tick
from sg_cats.adapters.outbound.fixture import SAMPLE
from sg_cats.domains.privacy.policies import Lifecycle
from sg_cats.domains.security.authority import Actor
from sg_cats.shared.records import Conflict, Evidence, Observation, Proposal


@pytest.fixture(params=["sqlite", "postgresql"])
def settings(request, tmp_path, monkeypatch):
    if request.param == "sqlite":
        yield Settings(location=str(tmp_path / "test.db"))
        return
    dsn = os.getenv("SG_CATS_TEST_DSN")
    if not dsn:
        pytest.skip("Set SG_CATS_TEST_DSN for real PostGIS tests")
    import psycopg
    schema = "test_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as con:
        con.execute("SELECT postgis_version()")
        con.execute(f"CREATE SCHEMA {schema}")
        try:
            monkeypatch.setenv("PGOPTIONS", f"-c search_path={schema},public")
            yield Settings("postgresql", dsn)
        finally:
            con.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def clock():
    return [1000.0]


@pytest.fixture
def app(settings, clock):
    return build(settings, lambda: clock[0])


key = SAMPLE.key
reviewer = Actor.REVIEWER
new = Proposal(Evidence("updated", Observation("Tower")), "Category:Towers")


def test_restart_and_decision_history(settings, clock, app):
    app.jobs.enqueue(SAMPLE)
    stale = app.jobs.claim(key, "lost")
    clock[0] += 61
    restarted = build(settings, lambda: clock[0])
    assert tick(restarted)
    jobs = restarted.jobs
    with pytest.raises(Conflict):
        app.jobs.finish(stale, new)
    assert not tick(app)
    jobs.decide(reviewer, key, 1, "rejected")
    jobs.revise(reviewer, key, 1, new)
    with pytest.raises(Conflict):
        jobs.decide(reviewer, key, 1, "approved")
    jobs.decide(reviewer, key, 2, "approved")
    final = build(settings).jobs.snapshot(key)
    assert final["state"] == "approved"
    assert [i["outcome"] for i in final["history"]] == ["rejected", "approved"]
    assert final["history"][1]["operator"] == "local-operator"
    assert final["history"][0]["body"]["evidence"]["source_version"] == SAMPLE.file.image_hash
    assert final["inputs"]["prompt"] == SAMPLE.prompt


def race(fn):
    barrier = Barrier(2)
    def compete(i):
        barrier.wait(timeout=10)
        return fn(i)
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(compete, range(2)))


def test_claim_and_last_slot(app, clock):
    jobs = app.jobs
    jobs.enqueue(SAMPLE)
    leases = race(lambda i: jobs.claim(key, str(i)))
    assert sum(map(bool, leases)) == 1
    first = next(filter(bool, leases))
    other = replace(SAMPLE, prompt="v2")
    jobs.enqueue(other)
    both = [first, jobs.claim(other.key, "another")]
    results = race(lambda i: jobs.reserve(both[i], "daily", 86400, 1))
    assert sorted(results) == [False, True]
    winner, loser = both[results.index(True)], both[results.index(False)]
    jobs.dispatch_intent(winner)
    clock[0] += 61
    assert jobs.claim(winner.job, "retry") is None
    assert jobs.snapshot(winner.job)["state"] == "unknown"
    reclaimed = jobs.claim(loser.job, "retry")
    assert not jobs.reserve(reclaimed, "daily", 86400, 1)


def test_heartbeat_unsent_and_hold(app, clock):
    jobs = app.jobs
    jobs.enqueue(SAMPLE)
    old = jobs.claim(key, "a")
    assert jobs.reserve(old, "test", 86400, 1)
    clock[0] += 15
    jobs.heartbeat(old)
    clock[0] += 46
    assert jobs.claim(key, "b") is None
    clock[0] += 15
    fresh = jobs.claim(key, "b")
    assert jobs.reserve(fresh, "test", 86400, 1)
    jobs.hold(key, "privacy")
    with pytest.raises(Conflict):
        jobs.dispatch_intent(fresh)
    assert not tick(app)
    assert not jobs.snapshot(key)["security"]
    jobs.hold(key, "security")
    assert jobs.snapshot(key)["privacy"] and jobs.snapshot(key)["security"]


def test_authority_and_individual_decisions(app):
    tick(app)
    for actor in (Actor.CLI, Actor.WORKER, Actor.IMPORTER):
        with pytest.raises(PermissionError):
            app.jobs.decide(actor, key, 1, "approved")
    app.jobs.revise(reviewer, key, 1, replace(new, person_id="Q123", role="sitter"))
    with pytest.raises(Conflict):
        app.jobs.decide(reviewer, key, 2, "approved", grouped=True)
    app.jobs.decide(reviewer, key, 2, "approved")
    app.jobs.hold(key, "security")
    with pytest.raises(Conflict):
        app.jobs.decide(reviewer, key, 2, "approved")
    assert app.jobs.snapshot(key)["state"] == "held"


def test_cleanup(app, settings, clock):
    removed = []
    app.jobs.register("temp", Lifecycle.TRANSIENT)
    app.jobs.register("stage", Lifecycle.EXPORT)
    app.jobs.sweep(removed.append)
    assert removed == ["temp"]
    clock[0] += 86401
    build(settings, lambda: clock[0]).jobs.sweep(removed.append)
    app.jobs.sweep(removed.append)
    assert removed == ["temp", "stage"]


def test_hold_during_processing(app):
    jobs = app.jobs
    jobs.enqueue(SAMPLE)
    lease = jobs.claim(key, "worker")
    jobs.hold(key, "security")
    with pytest.raises(Conflict):
        jobs.finish(lease, new)
    assert jobs.snapshot(key)["history"] == []


def test_evidence_change_while_tab_open(app):
    tick(app)
    jobs = app.jobs
    jobs.revise(reviewer, key, 1, new)
    with pytest.raises(Conflict):
        jobs.decide(reviewer, key, 1, "approved")
    jobs.decide(reviewer, key, 2, "approved")
    assert [d["outcome"] for d in jobs.snapshot(key)["history"]] == [None, "approved"]


def test_graph_import_rollback_and_history(app, tmp_path, monkeypatch):
    import categories
    from sg_cats.application.refresh_categories import pin_work

    store = app.graphs
    path = tmp_path / "incoming.sqlite"
    tick(app)
    app.jobs.decide(reviewer, key, 1, "approved")
    original = app.jobs.snapshot(key)
    categories.build(path, lambda _: [], seed=True)
    with pytest.raises(ValueError):
        store.promote(path, categories.SCOPE)
    categories.ensure(path, fetch=lambda _: [("Category:Bedok", True)])
    first = store.promote(path, categories.SCOPE)
    assert store.pin() == first
    pinned = pin_work(store, SAMPLE)
    app.jobs.enqueue(pinned)
    categories.ensure(path, True, lambda _: [("Category:Jurong", True)])
    stage = store._stage

    def interrupt(q, graph):
        stage(q, graph)
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(store, "_stage", interrupt)
        with pytest.raises(InterruptedError):
            store.promote(path, categories.SCOPE)
    assert store.pin() == first
    with pytest.raises(ValueError):
        store.promote(path, "wrong-scope")
    second = store.promote(path, categories.SCOPE)
    assert store.pin() == second != first
    assert pin_work(store, pinned).graph_generation == first
    assert app.jobs.snapshot(pinned.key)["inputs"]["graph_generation"] == first
    assert pin_work(store, SAMPLE).key != pinned.key
    assert store.children(first, categories.ROOT) == ["Category:Bedok"]
    assert store.children(second, categories.ROOT) == ["Category:Jurong"]
    assert app.jobs.snapshot(key) == original


def test_existing_phase_zero_catalogue(tmp_path):
    from pathlib import Path
    import sqlite3
    from sg_cats.adapters.outbound import database

    migrations = Path(database.__file__).parent / "migrations"
    path = tmp_path / "existing.sqlite"
    con = sqlite3.connect(path)
    try:
        con.executescript((migrations / "common/001.sql").read_text())
        con.executescript("CREATE TABLE sg_schema(version INTEGER PRIMARY KEY); INSERT INTO sg_schema VALUES(1);")
        con.execute("INSERT INTO jobs(id,inputs,state,revision) VALUES (?, '{}','approved',1)", (key,))
        con.execute("INSERT INTO proposals VALUES (?,1,'{}')", (key,))
        con.execute("INSERT INTO decisions VALUES (?,1,'approved','local-operator',1234)", (key,))
        con.commit()
    finally:
        con.close()
    upgraded = build(Settings(location=str(path)))
    assert upgraded.jobs.snapshot(key)["history"][0]["outcome"] == "approved"
    with pytest.raises(LookupError):
        upgraded.graphs.pin()
