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
    assert upgraded.discovery.collection_files("col_missing") == []


def test_discovery_store_contract(app):
    from sg_cats.domains.discovery.model import (
        CategoryExpectationStatus,
        ChangeKind,
        DiscoveredFile,
        GeoPoint,
        ImageVersion,
        MediaInfoVersion,
        SearchShard,
        WikidataVersion,
        canonical_digest,
        evaluate_category_expectation,
    )

    store = app.discovery
    store.create_collection("col_1", "Chinatown", {"category": "Category:Chinatown"})
    shard = SearchShard("cat:1", "category", {"category": "Category:Chinatown"})
    store.save_checkpoint("col_1", shard, {"gcmcontinue": "tok"}, "running")
    pending = store.pending_checkpoints("col_1")
    assert len(pending) == 1 and pending[0][1] == {"gcmcontinue": "tok"}
    store.save_checkpoint("col_1", shard, None, "complete")
    assert store.pending_checkpoints("col_1") == []

    f1 = DiscoveredFile(
        page_id=901,
        title="File:Example.png",
        page_rev_id=10,
        image=ImageVersion("sha-v1", 50, 4, 4, "image/png", "https://upload.wikimedia.org/a.png"),
        wikitext="original",
        categories=("Category:Singapore",),
        coordinates=GeoPoint(1.28, 103.84),
        mediainfo=MediaInfoVersion("M901", 1, canonical_digest({"P180": ["Q1"]}), {"P180": ["Q1"]}),
        wikidata=WikidataVersion("Q1", 1, canonical_digest({"a": 1})),
    )
    c1 = store.upsert_file("col_1", f1, None, "standard", "clear")
    assert [c.kind for c in c1] == [ChangeKind.INITIAL]
    # Re-upserting same file deduplicates within collection
    assert store.upsert_file("col_1", f1, None, "standard", "clear") == []
    assert len(store.collection_files("col_1")) == 1

    # Independent MediaInfo statement update
    f2 = replace(f1, mediainfo=MediaInfoVersion("M901", 2, canonical_digest({"P180": ["Q1", "Q2"]}), {"P180": ["Q1", "Q2"]}))
    c2 = store.upsert_file("col_1", f2, None, "standard", "clear")
    assert [c.kind for c in c2] == [ChangeKind.MEDIAINFO_EDITED]

    exp = evaluate_category_expectation("Category:Future_SG", "exists", page_id=42)
    store.record_category_expectation(exp)
    assert store.category_expectation("Category:Future_SG").observed is CategoryExpectationStatus.CONCURRENTLY_CREATED
