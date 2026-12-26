import asyncio
from hashlib import sha256
import logging
import json
import httpx
import pytest
from sg_cats.bootstrap import build, Settings
from sg_cats.adapters.inbound.api import create_api
from sg_cats.adapters.inbound.scheduler import tick
from sg_cats.adapters.outbound.fixture import SAMPLE
from sg_cats.domains.privacy.policies import Clearance, Route, eligible


def test_local(tmp_path):
    api = create_api(build(Settings(location=str(tmp_path / "api.db"))))
    origin = "http://127.0.0.1:8765"
    headers = {"origin": origin, "x-sg-cats": "review"}

    async def exercise():
        remote = httpx.ASGITransport(app=api, client=("192.0.2.1", 1234))
        async with httpx.AsyncClient(transport=remote, base_url=origin) as client:
            assert (await client.get("/")).status_code == 403
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api), base_url=origin) as c:
            assert "Run fixture" in (await c.get("/")).text
            assert (await c.get("/", headers={"host":"unexpected"})).status_code == 403
            assert (await c.post("/fixture", headers=headers)).status_code == 200
            data = {"revision":1, "outcome":"approved"}
            url = "/fixture/decision"
            for bad in [{}, {"origin": origin}, {**headers, "origin":"https://other.invalid"}]:
                assert (await c.post(url, json=data, headers=bad)).status_code == 403
            assert (await c.get("/fixture")).json()["state"] == "review"
            assert (await c.post(url, json=data, headers=headers)).status_code == 200
            assert (await c.post(url, json=data, headers=headers)).status_code == 409
    asyncio.run(exercise())


def test_clearance():
    permit = Clearance(SAMPLE.key, "provider", "observe", sha256(b"image").hexdigest(), 20)
    def allowed(c=permit, payload=b"image", route=Route.STANDARD, now=10, security=True):
        return eligible(SAMPLE, route, c, "provider", "observe", payload, now,
                        security_clear=security, privacy_clear=True)
    assert allowed()
    assert not allowed(None)
    assert not allowed(payload=b"crop")
    assert not allowed(route=Route.BIOGRAPHY)
    assert not allowed(now=20)
    assert not allowed(security=False)


def test_config_and_secrets(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("SG_CATS_PROFILE","postgresql")
    monkeypatch.delenv("SG_CATS_DSN", raising=False)
    with pytest.raises(ValueError):
        build()
    with pytest.raises(ValueError):
        build(Settings("production"))
    monkeypatch.setenv("GEMINI_API_KEY","synthetic-secret")
    app = build(Settings(location=str(tmp_path / "offline.db")))
    requests = []
    observe = app.workflow.analyser.observe
    def capture(work):
        requests.append(work)
        return observe(work)
    app.workflow.analyser.observe = capture
    with caplog.at_level(logging.INFO, logger="sg_cats"):
        tick(app)
    assert requests == [SAMPLE]
    assert "synthetic-secret" not in caplog.text + repr(requests)
    assert json.loads(caplog.records[-1].message)["event"] == "proposal_saved"
