"""Local cluster proposals. Only approved decisions contribute to split assignments."""
import json
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from sg_cats.domains.security.authority import Actor, require_reviewer


class ClusterDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    proposal_id: str = Field(min_length=1, max_length=128)
    cluster_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    members: list[str] = Field(min_length=2, max_length=500)
    status: Literal["draft", "approved", "rejected"]
    note: str = Field(default="", max_length=2000)
    revision: int = Field(ge=0)


class ClusterAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    cluster_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    members: list[str] = Field(min_length=1, max_length=500)
    # Empty for creation. Otherwise bind an addition to the membership shown in the dialog.
    existing_members: list[str] = Field(max_length=500)
    title: str = Field(default="", max_length=160)


def _load(path, default):
    return json.loads(path.read_bytes()) if path.is_file() else default


def approved_clusters(directory: Path) -> dict[str, str]:
    decisions = _load(directory / "cluster_decisions.json", {}).get("decisions", {})
    return {member: row["cluster_id"] for row in decisions.values()
            if row["status"] == "approved" for member in row["members"]}


def register_cluster_routes(api, directory, storage, write_json):
    path = directory / "cluster_decisions.json"
    lock = Lock()

    def proposals(data):
        return _load(directory / "cluster_proposals.json", {}).get("proposals", []) + data.get("manual", [])

    def anchors():
        fixed = {s["example_id"]: s["cluster_id"] for s in samples()}
        queue = _load(directory / "adjudication_queue.json", {})
        for rows in queue.values():
            if isinstance(rows, list):
                fixed.update({r["example_id"]: r["cluster_id"] for r in rows if r.get("cluster_id")})
        return fixed

    def active_groups(data):
        groups = {}
        for eid, cid in anchors().items():
            groups.setdefault(cid, []).append(eid)
        for row in data["decisions"].values():
            if row["status"] == "approved":
                groups[row["cluster_id"]] = row["members"]
        return groups

    def samples():
        return _load(directory / "sample_examples.json", {}).get("examples", [])

    def decisions():
        return _load(path, {"version": "v1", "decisions": {}})

    @api.get("/benchmark/clusters")
    def get_clusters():
        data = decisions()
        saved = data["decisions"]
        audit = _load(storage.root / "clusters" / "proposals.json", {}).get("photos", {})
        evidence = {photo["example_id"]: {
            key: photo.get(key) for key in ("time", "clock", "model", "camera", "gps_source", "revision")
        } for photo in audit.values()}
        return {
            "groups": [{**group, "decision": saved.get(group["proposal_id"])} for group in proposals(data)],
            "active": active_groups(data),
            "samples": samples(),
            "evidence": evidence,
        }

    def persist(data, item: ClusterDecision):
        saved = data["decisions"]
        original = next((g for g in proposals(data) if g["proposal_id"] == item.proposal_id), None)
        if not original:
            raise HTTPException(404, "Unknown cluster proposal.")
        if saved.get(item.proposal_id, {}).get("revision", 0) != item.revision:
            raise HTTPException(409, "This decision has changed. Reload before editing it again.")
        if item.status == "draft" and saved.get(item.proposal_id, {}).get("status") == "approved":
            raise HTTPException(409, "Use Approve to replace this assignment or Reject to remove it.")
        members = set(item.members)
        if len(members) != len(item.members):
            raise HTTPException(422, "Each photo can appear only once.")
        fixed = anchors()
        known = {r["example_id"] for r in _load(directory / "blind_sources.json", [])}
        if members - known - fixed.keys():
            raise HTTPException(422, "Unknown photo in the proposed group.")
        if item.status == "approved":
            for eid, cid in fixed.items():
                if (eid in members) != (cid == item.cluster_id):
                    raise HTTPException(409, f"Existing cluster {cid} must keep its members and ID.")
            for key, other in saved.items():
                if key != item.proposal_id and other["status"] == "approved":
                    if item.cluster_id == other["cluster_id"] or members.intersection(other["members"]):
                        raise HTTPException(409, f"Conflicts with approved cluster {other['cluster_id']}.")
        saved[item.proposal_id] = {
            **item.model_dump(exclude={"proposal_id"}), "revision": item.revision + 1,
        }
        write_json(path, data)
        return saved[item.proposal_id]

    @api.post("/benchmark/clusters")
    def decide_cluster(item: ClusterDecision):
        require_reviewer(Actor.REVIEWER)
        with lock:
            return persist(decisions(), item)

    @api.post("/benchmark/clusters/assign")
    def assign_photos(item: ClusterAssignment):
        require_reviewer(Actor.REVIEWER)
        with lock:
            data = decisions()
            cid = item.cluster_id
            existing = active_groups(data).get(cid, [])
            if sorted(existing) != sorted(item.existing_members):
                raise HTTPException(409, "Cluster membership changed. Reopen the dialog to review it.")
            members = existing + item.members
            if not 2 <= len(members) <= 500:
                raise HTTPException(422, "Choose between two and 500 photos.")
            key = next((k for k, v in data["decisions"].items()
                        if v["status"] == "approved" and v["cluster_id"] == cid), None)
            if key is None:
                key = "manual_" + uuid4().hex
                data.setdefault("manual", []).append({
                    "proposal_id": key, "tier": "Manual", "original_cluster_id": cid,
                    "title": item.title.strip() or cid,
                    "members": members,
                    "note": "Manually grouped during photo review.",
                })
            prior = data["decisions"].get(key, {})
            return persist(data, ClusterDecision(
                proposal_id=key, cluster_id=cid, members=members, status="approved",
                revision=prior.get("revision", 0), note=prior.get("note", ""),
            ))
