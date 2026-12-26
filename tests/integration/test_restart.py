import json
import os
import socket
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep

import httpx


def test_loopback_process_restart(tmp_path):
    env = dict(os.environ, SG_CATS_PROFILE="sqlite", SG_CATS_DB=str(tmp_path / "process.db"),
               PYTHONPATH=str(Path(__file__).parents[2] / "src"))
    cmd = [sys.executable, "-m", "sg_cats"]
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    headers = {"Origin": base, "X-SG-Cats": "review"}
    process = subprocess.Popen(cmd + ["serve", "--port", str(port)], env=env, cwd=tmp_path)
    try:
        with httpx.Client(base_url=base, trust_env=False, timeout=3) as client:
            deadline = monotonic() + 10
            while True:
                try:
                    page = client.get("/")
                    break
                except httpx.ConnectError:
                    assert process.poll() is None and monotonic() < deadline
                    sleep(0.1)
            assert "Run fixture" in page.text
            assert client.post("/fixture", headers=headers).json()["state"] == "review"
            result = client.post("/fixture/decision", headers=headers,
                                 json={"revision": 1, "outcome": "approved"})
            assert result.json()["state"] == "approved"
    finally:
        process.terminate()
        process.wait(timeout=10)
    for action in ["status", "run"]:
        snapshot = json.loads(subprocess.check_output(cmd + [action], env=env, cwd=tmp_path))
        assert snapshot["state"] == "approved"
        assert len(snapshot["history"]) == 1
