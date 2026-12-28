import json
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from fastapi.testclient import TestClient

from sg_cats.adapters.inbound.api import create_api
from sg_cats.adapters.outbound.benchmark_store import JsonBenchmarkStore
from sg_cats.application.run_benchmark import run_benchmark, run_privacy_evaluation
from sg_cats.bootstrap import Settings, build
from sg_cats.domains.evaluation.metrics import compare_versions
from sg_cats.domains.evaluation.model import INITIAL_SUBJECT_MIX, EvalMode, Prediction, Split
from sg_cats.domains.evaluation.splits import assign_grouped_splits, freeze_bundle

BENCHMARKS = Path(__file__).parents[2] / "benchmarks" / "v1"


def test_blind_collection_completes_pilot_without_exposing_labels():
    reviewed = json.loads((BENCHMARKS / "sample_examples.json").read_bytes())["examples"]
    sources = json.loads((BENCHMARKS / "blind_sources.json").read_bytes())
    pending = json.loads((BENCHMARKS / "blind_queue.json").read_bytes())["pending"]
    target = {subject.value: count for subject, count in INITIAL_SUBJECT_MIX.items()}
    assert Counter(row["subject_type"] for row in reviewed + sources) == target
    assert len({row["page_id"] for row in reviewed + sources}) == sum(target.values())
    assert len({row["sha1"] for row in sources}) == len(sources)
    digests = {row["example_id"]: row["sha256"] for row in sources}
    assert len(digests) == len(pending) == len(sources)
    assert [row["example_id"] for row in pending] == sorted(digests)
    for row in pending:
        key = row["example_id"]
        assert row == dict(example_id=key, image_file=key + ".jpg", restricted=True, inherited_label_checked=False)
        data = (BENCHMARKS / "images" / row["image_file"]).read_bytes()
        assert sha256(data).hexdigest() == digests[key]
        assert key == "blind_" + digests[key][:16]
        assert data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")
        assert b"Exif\x00\x00" not in data


class _FixtureBenchmarkAnalyser:
    def __init__(self, version: str, exact: bool = True):
        self.version = version
        self.exact = exact
        self.seen_inputs = []

    def analyse(self, item):
        self.seen_inputs.append(item)
        if item.example_id in {"ex_amb_02", "ex_unk_02"}:
            generic = ("Category:Bus stops in Singapore",) if item.example_id == "ex_amb_02" else (
                "Category:Amusement arcades", "Category:Arcade games"
            )
            return Prediction(item.example_id, generic, mode=item.mode, processing_version=self.version)
        if item.mode is EvalMode.ASSISTED and item.existing_categories:
            return Prediction(item.example_id, item.existing_categories, False, "assisted", item.mode, self.version)
        if self.exact:
            mapping = {
                "ex_lm_01": ("Category:Merlion Park",),
                "ex_lm_02": ("Category:Esplanade Bridge at night",),
                "ex_hdb_01": ("Category:Toa Payoh",),
                "ex_shop_01": ("Category:Shophouses in Chinatown, Singapore",),
                "ex_road_01": ("Category:Orchard Road, Singapore",),
                "ex_rel_01": ("Category:Sculptures in the Sri Mariamman Temple, Singapore",),
                "ex_sign_01": ("Category:Plaques in Singapore",),
                "ex_park_01": ("Category:Singapore Botanic Gardens",),
                "ex_sky_01": ("Category:Panoramics of Marina Bay, Singapore",),
                "ex_int_01": ("Category:Singapore Changi Airport Control Tower",),
                "ex_amb_01": ("Category:Courtyards in the Raffles Hotel",),
                "ex_unk_01": ("Category:Cloud Pagoda in Chinese Garden, Singapore",),
            }
            return Prediction(item.example_id, mapping[item.example_id], False, "exact", item.mode, self.version)
        return Prediction(item.example_id, ("Category:Statues in Singapore",), False, "broader", item.mode, self.version)


def test_generic_categories_for_unresolved_locations():
    examples = JsonBenchmarkStore(BENCHMARKS / "sample_examples.json").load_examples()
    unresolved = [e for e in examples if e.withhold_identification]
    assert {e.example_id for e in unresolved} == {"ex_amb_02", "ex_unk_02"}
    for example in unresolved:
        assert (BENCHMARKS / "images" / example.image_file).read_bytes().startswith(b"\xff\xd8")
    bundle = freeze_bundle("locations", "v1", [replace(e, split=Split.HELD_OUT) for e in unresolved])
    _, metrics = run_benchmark(bundle, _FixtureBenchmarkAnalyser("generic"))
    assert metrics.exact_matches == 3
    assert metrics.abstention_rate == 0
    assert metrics.identification_withholding_rate == 1
    assert not metrics.error_counts


def test_offline_benchmark_blind_vs_assisted_and_version_comparison():
    store = JsonBenchmarkStore(BENCHMARKS / "sample_examples.json")
    examples = store.load_examples()
    assert len(examples) == 14
    assigned = assign_grouped_splits(examples, held_out_ratio=0.5, seed="phase3-v1")
    bundle = freeze_bundle("sg_v1", "v1", assigned)

    a_v1 = _FixtureBenchmarkAnalyser("v1", exact=False)
    a_v2 = _FixtureBenchmarkAnalyser("v2", exact=True)
    _, m_blind_v1 = run_benchmark(bundle, a_v1, split=Split.HELD_OUT, mode=EvalMode.BLIND, processing_version="v1")
    _, m_blind_v2 = run_benchmark(bundle, a_v2, split=Split.HELD_OUT, mode=EvalMode.BLIND, processing_version="v2")
    assert all(inp.existing_categories == () for inp in a_v2.seen_inputs)

    diff = compare_versions(m_blind_v1, m_blind_v2)
    assert m_blind_v2.exact_precision == 1.0
    assert all(outcome.exact_hits for outcome in m_blind_v2.outcomes)
    assert diff.exact_precision_delta > 0
    assert diff.recall_delta > 0

    a_assisted = _FixtureBenchmarkAnalyser("v2", exact=True)
    _, m_assisted = run_benchmark(bundle, a_assisted, split=Split.HELD_OUT, mode=EvalMode.ASSISTED, processing_version="v2")
    assert m_assisted.mode is EvalMode.ASSISTED


def test_privacy_fixtures_report_missed_detections_and_excessive_holds_separately():
    fixtures = JsonBenchmarkStore(BENCHMARKS / "privacy_fixtures.json").load_examples()
    assert {f.privacy_scenario for f in fixtures} == {"portrait", "group", "memorial", "masking"}

    class _PrivacyAnalyser:
        def analyse(self, item):
            routes = {
                "priv_portrait_01": "standard",  # missed detection!
                "priv_group_01": "local",        # correct
                "priv_memorial_01": "hold",      # excessive hold!
                "priv_masking_01": "derivative", # correct
            }
            return Prediction(item.example_id, (), True, None, item.mode, "p1", privacy_route=routes[item.example_id])

    report = run_privacy_evaluation(fixtures, _PrivacyAnalyser())
    assert report.total_fixtures == 4
    assert report.missed_detections == 1
    assert report.excessive_holds == 1
    assert report.correct_routes == 2


def test_local_annotation_api(tmp_path):
    app = build(Settings(location=str(tmp_path / "cat.sqlite"), var_dir=str(tmp_path / "var")))
    client = TestClient(create_api(app, 8765), base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50000))
    headers = {"Origin": "http://127.0.0.1:8765", "X-SG-Cats": "review"}

    pending = client.get("/benchmark/blind").json()["pending"]
    assert pending == json.loads((BENCHMARKS / "blind_queue.json").read_bytes())["pending"]
    assert client.get("/benchmark/image/" + pending[0]["image_file"]).status_code == 200

    # Forged cross-origin annotation is rejected
    bad = client.post(
        "/benchmark/annotations",
        json={"example_id": "x", "subject_type": "landmarks", "cluster_id": "c", "verified_subjects": [], "applicable_categories": []},
        headers={"Origin": "https://evil.invalid", "X-SG-Cats": "review"},
    )
    assert bad.status_code == 403

    ok = client.post(
        "/benchmark/annotations",
        json={
            "example_id": "ann_1",
            "subject_type": "landmarks",
            "cluster_id": "cl_1",
            "verified_subjects": ["Merlion"],
            "applicable_categories": ["Category:Merlion"],
            "acceptable_alternatives": ["Category:Statues in Singapore"],
            "negative_examples": ["Category:Marina Bay Sands"],
            "withhold_identification": False,
            "inherited_label_checked": True,
        },
        headers=headers,
    )
    assert ok.status_code == 200 and ok.json() == {"saved": "ann_1"}

    listed = client.get("/benchmark/examples")
    assert listed.status_code == 200
    assert listed.json()["examples"][0]["example_id"] == "ann_1"

    page = client.get("/benchmark")
    assert page.status_code == 200
    assert "Photograph benchmark annotation" in page.text
    assert "/benchmark/annotations" in page.text
    assert "/benchmark/samples" in page.text
    assert "portraits_people" in page.text
    assert "privacy_scenario" in page.text

    samples_resp = client.get("/benchmark/samples")
    assert samples_resp.status_code == 200
    samples_data = samples_resp.json()
    assert len(samples_data["samples"]) == 14
    assert len(samples_data["privacy_fixtures"]) == 4
    first_img = samples_data["samples"][0]["image_file"]
    assert first_img == "ex_lm_01.jpg"

    img_resp = client.get(f"/benchmark/image/{first_img}")
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"] == "image/jpeg"
    assert img_resp.content.startswith(b"\xff\xd8")

    priv_img = client.get("/benchmark/image/priv_portrait_01.png")
    assert priv_img.status_code == 200
    assert priv_img.headers["content-type"] == "image/png"
    assert priv_img.content.startswith(b"\x89PNG")

    # Reject path traversal / non-PNG image requests
    assert client.get("/benchmark/image/..%2Fsample_examples.json").status_code in (400, 404)
    assert client.get("/benchmark/image/..evil.png").status_code == 400
    assert client.get("/benchmark/image/sample_examples.json").status_code == 400
    assert client.get("/benchmark/image/missing.png").status_code == 404

    priv = client.post(
        "/benchmark/annotations",
        json={
            "example_id": "ann_portrait_1",
            "subject_type": "portraits_people",
            "cluster_id": "cl_p1",
            "verified_subjects": [],
            "applicable_categories": [],
            "withhold_identification": True,
            "restricted": True,
            "privacy_scenario": "portrait",
            "expected_privacy_route": "biography",
        },
        headers=headers,
    )
    assert priv.status_code == 200
    saved = {ex["example_id"]: ex for ex in client.get("/benchmark/examples").json()["examples"]}
    assert saved["ann_portrait_1"]["subject_type"] == "portraits_people"
    assert saved["ann_portrait_1"]["privacy_scenario"] == "portrait"
    assert saved["ann_portrait_1"]["expected_privacy_route"] == "biography"

    annotation = dict(pending[0], subject_type="roads_infrastructure", cluster_id="cl_test",
                      verified_subjects=[], applicable_categories=["Category:Orchard Road, Singapore"])
    assert client.post("/benchmark/annotations", json=annotation, headers=headers).status_code == 200
    assert client.get("/benchmark/blind").json()["pending"] == pending[1:]


def test_adjudication_and_alias_table_api(tmp_path):
    bm = tmp_path / "benchmarks_v1"
    bm.mkdir()
    (bm / "adjudication_queue.json").write_text(
        (BENCHMARKS / "adjudication_queue.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (bm / "alias_table_draft.json").write_text(
        (BENCHMARKS / "alias_table_draft.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    app = build(Settings(location=str(tmp_path / "cat.sqlite"), var_dir=str(tmp_path / "var")))
    client = TestClient(
        create_api(app, 8765, benchmarks_dir=bm),
        base_url="http://127.0.0.1:8765",
        client=("127.0.0.1", 50000),
    )
    headers = {"Origin": "http://127.0.0.1:8765", "X-SG-Cats": "review"}

    # Page exposes new tabs
    page = client.get("/benchmark")
    assert page.status_code == 200
    assert 'data-tab="adjudication"' in page.text
    assert 'data-tab="aliases"' in page.text

    # Adjudication queue loads and saves decisions
    adj_resp = client.get("/benchmark/adjudication")
    assert adj_resp.status_code == 200
    items = adj_resp.json()["items"]
    assert len(items) >= 7
    first = items[0]
    assert first["priority"] == "p1"
    assert first["decision_status"] == "pending"

    # Cross-origin rejected
    assert client.post(
        "/benchmark/adjudication",
        json={"example_id": first["example_id"], "position": first["position"], "decision_status": "approved"},
        headers={"Origin": "https://evil.invalid", "X-SG-Cats": "review"},
    ).status_code == 403

    save_adj = client.post(
        "/benchmark/adjudication",
        json={
            "example_id": first["example_id"],
            "position": first["position"],
            "decision_status": "approved",
            "verified_subjects": ["Sri Bhairavar shrine"],
            "applicable_categories": ["Category:Sri Veeramakaliamman Temple"],
            "acceptable_alternatives": [],
            "negative_examples": ["Category:Ganesha statues in Singapore"],
            "withhold_identification": False,
            "restricted": False,
            "commons_error": False,
            "resolution_note": "Confirmed Sri Bhairavar from shrine plaque",
        },
        headers=headers,
    )
    assert save_adj.status_code == 200
    assert save_adj.json() == {"saved": first["example_id"], "decision_status": "approved"}

    reloaded = {x["example_id"]: x for x in client.get("/benchmark/adjudication").json()["items"]}
    assert reloaded[first["example_id"]]["decision_status"] == "approved"
    assert reloaded[first["example_id"]]["resolution_note"] == "Confirmed Sri Bhairavar from shrine plaque"

    # Alias table loads, rejects invalid prefix, approves single and bulk redirects
    al_resp = client.get("/benchmark/aliases")
    assert al_resp.status_code == 200
    assert len(al_resp.json()["verified_redirects"]) == 21

    bad_alias = client.post(
        "/benchmark/aliases",
        json={"alias": "Skyline of Singapore", "canonical": "Category:Skylines of Singapore", "status": "approved", "source": "normalisation"},
        headers=headers,
    )
    assert bad_alias.status_code == 400

    ok_alias = client.post(
        "/benchmark/aliases",
        json={"alias": "Category:Skyline of Singapore", "canonical": "Category:Skylines of Singapore", "status": "approved", "source": "normalisation"},
        headers=headers,
    )
    assert ok_alias.status_code == 200
    assert ok_alias.json()["approved_count"] == 1

    bulk = client.post("/benchmark/aliases/approve-redirects", json={}, headers=headers)
    assert bulk.status_code == 200
    assert bulk.json()["approved_redirects"] == 21
    assert bulk.json()["approved_count"] == 22

    al_after = client.get("/benchmark/aliases").json()
    assert al_after["alias_table"]["Category:Skyline of Singapore"] == "Category:Skylines of Singapore"
    assert al_after["alias_table"]["Category:Helix Bridge"] == "Category:The Helix Bridge"


def test_gps_review_queue(tmp_path):
    bm = tmp_path / "benchmark"
    bm.mkdir()
    queue = (BENCHMARKS / "adjudication_queue.json").read_bytes()
    (bm / "adjudication_queue.json").write_bytes(queue)
    app = build(Settings(location=str(tmp_path / "db.sqlite"), var_dir=str(tmp_path / "var")))
    client = TestClient(create_api(app, 8765, benchmarks_dir=bm),
                        base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50000))
    endpoint = "/benchmark/adjudication"
    rows = client.get(endpoint).json()["items"]
    assert len(rows) == len({x["example_id"] for x in rows}) == 106
    assert sum(x["priority"] == "p5" for x in rows) == 17
    assert Counter(x.get("gps_flag") for x in rows) == {None: 76, "Check": 8, "Lead": 22}
    assert all(x["gps"] is None for x in rows)
    sample = next(x for x in rows if x["example_id"] == "ex_amb_02")
    assert sample["position"] is None and sample["withhold_identification"]
    gps = app.storage.root / "gps"
    gps.mkdir(parents=True, exist_ok=True)
    (gps / "review.json").write_text(json.dumps([
        dict(id=sample["example_id"], page=sample["page_id"], exif=[1.3, 103.8],
             camera=[1.4, 103.9], heading=0, subject="private"),
        dict(id=rows[0]["example_id"], page=-1, camera=[1.1, 103.0]),
    ]), encoding="utf8")
    rows = client.get(endpoint).json()["items"]
    assert rows[0]["gps"] is None
    evidence = next(x["gps"] for x in rows if x["example_id"] == sample["example_id"])
    assert evidence["heading"] == 0 and "subject" not in evidence
    assert evidence["exif"] != evidence["camera"]
    headers = {"Origin": "http://127.0.0.1:8765", "X-SG-Cats": "review"}
    data = dict(example_id=sample["example_id"], position=None, decision_status="deferred",
                withhold_identification=True)
    assert client.post(endpoint, json=data, headers=headers).status_code == 200
    assert client.post(endpoint, json=dict(data, example_id=rows[0]["example_id"]),
                       headers=headers).status_code == 422
    saved = json.loads((bm / "adjudications.json").read_bytes())["decisions"][sample["example_id"]]
    assert saved["decision_status"] == "deferred" and "gps" not in saved
    assert (bm / "adjudication_queue.json").read_bytes() == queue


def test_remaining_photos_cover_the_benchmark_once(tmp_path):
    import shutil

    bm = tmp_path / "bm"
    bm.mkdir()
    shutil.copy(BENCHMARKS / "adjudication_queue.json", bm)
    for batch in BENCHMARKS.glob("comparison_batch_*"):
        folder = bm / batch.name
        folder.mkdir()
        shutil.copy(batch / "discrepancies.json", folder)
    app = build(Settings(location=str(tmp_path / "db.sqlite"), var_dir=str(tmp_path / "var")))
    client = TestClient(create_api(app, 8765, benchmarks_dir=bm),
                        base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50000))
    endpoint = "/benchmark/adjudication"
    response = client.get(endpoint).json()
    queue, remaining = response["items"], response["remaining"]
    assert len(queue) == 106 and len(remaining) == 382
    assert len({x["example_id"] for x in queue + remaining}) == 488
    assert sorted(x["position"] for x in queue + remaining if x["position"]) == list(range(1, 487))
    assert [x["position"] for x in remaining] == sorted(x["position"] for x in remaining)
    assert all(x["batch"] == (x["position"] - 1) // 54 + 1 for x in remaining)
    first = remaining[0]
    payload = dict(example_id=first["example_id"], position=first["position"],
                   verified_subjects=["Updated label"], decision_status="approved")
    headers = {"Origin": "http://127.0.0.1:8765", "X-SG-Cats": "review"}
    assert client.post(endpoint, json=payload, headers=headers).status_code == 200
    saved = client.get(endpoint).json()
    assert saved["items"] == queue
    assert saved["remaining"][0]["verified_subjects"] == ["Updated label"]
    assert saved["remaining"][0]["blind_verified_subjects"] == first["blind_verified_subjects"]
    assert saved["remaining"][0]["decision_status"] == "approved"
    assert saved["remaining"][1:] == remaining[1:]
