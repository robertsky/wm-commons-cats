import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from sg_cats.adapters.inbound.api import create_api
from sg_cats.adapters.outbound.benchmark_store import _example_from_dict
from sg_cats.bootstrap import Settings, build
from sg_cats.domains.evaluation.splits import assign_grouped_splits

ROOT = Path(__file__).parents[2] / "benchmarks" / "v1"
URL = "http://127.0.0.1:8765"
HEADERS = {"Origin": URL, "X-SG-Cats": "review"}


def test_cluster_review(tmp_path):
    bm = tmp_path / "bm"
    bm.mkdir()
    for name in ("sample_examples", "blind_sources", "adjudication_queue", "cluster_proposals"):
        shutil.copy(ROOT / (name + ".json"), bm)
    for batch in ROOT.glob("comparison_batch_*"):
        folder = bm / batch.name
        folder.mkdir()
        shutil.copy(batch / "discrepancies.json", folder)
    # Isolate this test from further reviewer decisions.
    crop = "cl_mbs_evening_crop"
    data = json.loads((ROOT / "cluster_decisions.json").read_bytes())
    data["decisions"] = {crop: data["decisions"][crop]}
    (bm / "cluster_decisions.json").write_text(json.dumps(data), encoding="utf8")
    app = build(Settings(location=str(tmp_path / "cat.sqlite"), var_dir=str(tmp_path / "var")))
    client = TestClient(create_api(app, benchmarks_dir=bm), base_url=URL, client=("127.0.0.1", 50000))
    endpoint = "/benchmark/clusters"
    assert 'data-tab="clusters"' in client.get("/benchmark").text
    assert client.get("/benchmark/cluster-review.js").status_code == 200
    groups = client.get(endpoint).json()["groups"]
    assert len(groups) == 59
    assert sum(g["decision"] is None for g in groups) == 58

    def by_position():
        result = client.get("/benchmark/adjudication").json()
        return {r["position"]: r for r in result["items"] + result["remaining"]}

    rows = by_position()
    for positions, cluster in [([152, 417], crop), ([105, 216, 427], "cl_beach_road_parkroyal_bridge")]:
        assert sorted(p for p, r in rows.items() if r["cluster_id"] == cluster) == positions
        examples = [_example_from_dict(dict(rows[p], subject_type=rows[p]["sampling_class"]))
                    for p in positions]
        for seed in ("split-v1", "test-2", "test-3"):
            assert len({x.split for x in assign_grouped_splits(examples, seed=seed)}) == 1

    key = "cl_bugis_exit_c"
    chosen = [rows[p]["example_id"] for p in (25, 137)]
    payload = dict(proposal_id=key, cluster_id="cl_edited", members=chosen, status="draft",
                   revision=0, note="Review the third photo separately")

    def post(**changes):
        return client.post(endpoint, json=payload | changes, headers=HEADERS)

    assert client.post(endpoint, json=payload).status_code == 403
    assert post(members=chosen[:1]).status_code == 422
    assert post(members=chosen * 2).status_code == 422
    assert post(members=chosen + ["unknown"]).status_code == 422
    assert post(proposal_id="unknown").status_code == 404
    assert post().status_code == 200
    assert by_position()[25]["cluster_id"] is None
    assert post().status_code == 409
    payload.update(revision=1, status="approved")
    assert post(cluster_id=crop).status_code == 409
    for pos in (152, 105):
        assert post(members=chosen + [rows[pos]["example_id"]]).status_code == 409
    assert post(cluster_id="cl_plaque_01").status_code == 409
    assert post().status_code == 200
    changed = by_position()
    assert changed[25]["cluster_id"] == changed[137]["cluster_id"] == "cl_edited"
    assert changed[408]["cluster_id"] is None
    assert post(revision=2, status="draft").status_code == 409
    assert post(revision=2, status="rejected").status_code == 200
    assert by_position() == rows
    reloaded = client.get(endpoint).json()["groups"]
    saved = next(g["decision"] for g in reloaded if g["proposal_id"] == key)
    assert saved["status"] == "rejected" and saved["members"] == chosen
    assert post(proposal_id="cl_plaque_01", cluster_id="cl_plaque_01", revision=0,
                members=["ex_sign_01", rows[481]["example_id"]]).status_code == 200
    assert by_position()[481]["cluster_id"] == "cl_plaque_01"
    assert not (bm / "adjudications.json").exists()


def test_create_and_extend_clusters_from_photo_review(tmp_path):
    bm = tmp_path / "bm"
    bm.mkdir()
    for name in ("sample_examples", "blind_sources", "adjudication_queue", "cluster_proposals"):
        shutil.copy(ROOT / (name + ".json"), bm)
    for batch in ROOT.glob("comparison_batch_*"):
        folder = bm / batch.name
        folder.mkdir()
        shutil.copy(batch / "discrepancies.json", folder)
    app = build(Settings(location=str(tmp_path / "cat.sqlite"), var_dir=str(tmp_path / "var")))
    client = TestClient(create_api(app, benchmarks_dir=bm), base_url=URL, client=("127.0.0.1", 50000))
    endpoint = "/benchmark/clusters"
    page = client.get("/benchmark").text
    assert 'id="createPhotoCluster"' in page and 'id="addPhotoCluster"' in page

    def rows():
        data = client.get("/benchmark/adjudication").json()
        return {x["position"]: x for x in data["items"] + data["remaining"]}

    before = rows()
    main, extra = before[3]["example_id"], before[1]["example_id"]
    assert before[3]["priority"] != "remaining" and before[1]["priority"] == "remaining"
    cid = "cl_test_manual"

    def submit(add, existing=(), key=cid, **changes):
        body = dict(cluster_id=key, members=list(add), existing_members=list(existing),
                    title="Test photos")
        return client.post(endpoint + "/assign", json=body | changes, headers=HEADERS)

    assert client.post(endpoint + "/assign", json={}).status_code == 403
    assert submit([main]).status_code == 422
    assert submit([main, main]).status_code == 422
    assert submit([main, "missing"]).status_code == 422
    assert submit([main, before[105]["example_id"]]).status_code == 409
    assert submit([main, extra]).status_code == 200
    assert rows()[3]["cluster_id"] == rows()[1]["cluster_id"] == cid
    third = before[2]["example_id"]
    assert submit([third]).status_code == 409
    assert submit([third], [main, extra]).json()["members"] == [main, extra, third]
    assert submit([before[4]["example_id"]], [main, extra]).status_code == 409
    groups = client.get(endpoint).json()
    assert groups["active"][cid] == [main, extra, third]
    group = next(g for g in groups["groups"] if g["tier"] == "Manual")
    assert group["title"] == "Test photos"
    assert group["decision"]["revision"] == 2
    bridge = "cl_beach_road_parkroyal_bridge"
    original = groups["active"][bridge]
    assert set(original) == {before[p]["example_id"] for p in (105, 216, 427)}
    assert submit([third], original, bridge).status_code == 409
    assert submit([before[4]["example_id"]], original, bridge).status_code == 200
    assert all(rows()[i]["cluster_id"] == bridge for i in (105, 216, 427, 4))
    reject = dict(group["decision"], status="rejected", proposal_id=group["proposal_id"])
    assert client.post(endpoint, json=reject, headers=HEADERS).status_code == 200
    after = rows()
    assert all(after[i]["cluster_id"] is None for i in (1, 2, 3))
    assert not (bm / "adjudications.json").exists()
    assert (bm / "adjudication_queue.json").read_bytes() == (ROOT / "adjudication_queue.json").read_bytes()
