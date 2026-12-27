import json
import os
import tempfile
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from sg_cats.adapters.outbound.benchmark_store import JsonBenchmarkStore
from sg_cats.domains.evaluation.model import BenchmarkExample, SubjectType
from sg_cats.domains.security.authority import Actor, require_reviewer
from sg_cats.shared.records import Conflict
from sg_cats.adapters.outbound.fixture import SAMPLE
from .scheduler import tick

BENCHMARKS_DIR = Path(__file__).resolve().parents[4] / "benchmarks" / "v1"


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int
    outcome: Literal["approved", "rejected"]


class AnnotationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    example_id: str
    subject_type: str
    cluster_id: str
    verified_subjects: list[str]
    applicable_categories: list[str]
    acceptable_alternatives: list[str] = []
    negative_examples: list[str] = []
    withhold_identification: bool = False
    existing_categories: list[str] = []
    inherited_label_checked: bool = True
    restricted: bool = False
    privacy_scenario: Literal["portrait", "group", "memorial", "masking"] | None = None
    expected_privacy_route: Literal["standard", "derivative", "biography", "local", "hold"] | None = None
    page_id: int | None = None
    file_title: str | None = None
    image_file: str | None = None


class AdjudicationInput(BaseModel):
    # ASVS V2.2: strict schema validation on all reviewer adjudication inputs
    model_config = ConfigDict(extra="forbid", strict=True)
    example_id: str = Field(min_length=1, max_length=64)
    position: int = Field(ge=1, le=10000)
    decision_status: Literal["approved", "needs_followup", "deferred", "pending"]
    verified_subjects: list[str] = []
    applicable_categories: list[str] = []
    acceptable_alternatives: list[str] = []
    negative_examples: list[str] = []
    withhold_identification: bool = False
    restricted: bool = False
    commons_error: bool = False
    resolution_note: str = Field(default="", max_length=2000)


class AliasDecisionInput(BaseModel):
    # ASVS V2.2: strict schema validation on alias table entries
    model_config = ConfigDict(extra="forbid", strict=True)
    alias: str = Field(min_length=1, max_length=256)
    canonical: str = Field(default="", max_length=256)
    status: Literal["approved", "rejected", "pending"]
    source: Literal["redirect", "normalisation", "unresolved", "custom"] = "custom"


def create_api(app, port=8765, benchmarks_dir: Path | None = None):
    bm_dir = Path(benchmarks_dir) if benchmarks_dir is not None else BENCHMARKS_DIR
    host = f"127.0.0.1:{port}"
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @api.middleware("http")
    async def local(request: Request, next_handler):
        headers = request.headers
        origin = [f"http://{host}"]
        if (request.client is None or request.client.host != "127.0.0.1"
                or headers.getlist("host") != [host] or headers.getlist("origin") not in ([], origin)):
            return JSONResponse({"error": "local requests only"}, status_code=403)
        if request.method != "GET" and (headers.getlist("origin") != origin or
                headers.getlist("x-sg-cats") != ["review"]):
            return JSONResponse({"error": "invalid mutation"}, status_code=403)
        response = await next_handler(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @api.exception_handler(Conflict)
    async def stale(request, exc):
        return JSONResponse({"error": "Refresh the proposal"}, status_code=409)

    @api.get("/", response_class=HTMLResponse)
    def index():
        return PAGE

    @api.get("/benchmark", response_class=HTMLResponse)
    def benchmark_ui():
        return BENCHMARK_PAGE

    @api.get("/fixture")
    def read():
        try:
            return app.jobs.snapshot(SAMPLE.key)
        except Conflict:
            return {"state": "empty", "history": []}

    @api.post("/fixture")
    def start():
        tick(app)
        return read()

    @api.post("/fixture/decision")
    def decide(review: Review):
        app.jobs.decide(Actor.REVIEWER, SAMPLE.key, review.revision, review.outcome)
        return read()

    def _serialize_example(ex: BenchmarkExample) -> dict:
        return {
            "example_id": ex.example_id,
            "subject_type": ex.subject_type.value,
            "cluster_id": ex.cluster_id,
            "verified_subjects": list(ex.verified_subjects),
            "applicable_categories": list(ex.applicable_categories),
            "acceptable_alternatives": list(ex.acceptable_alternatives),
            "negative_examples": list(ex.negative_examples),
            "withhold_identification": ex.withhold_identification,
            "existing_categories": list(ex.existing_categories),
            "inherited_label_checked": ex.inherited_label_checked,
            "restricted": ex.restricted,
            "privacy_scenario": ex.privacy_scenario,
            "expected_privacy_route": ex.expected_privacy_route,
            "page_id": ex.page_id,
            "file_title": ex.file_title,
            "image_file": ex.image_file,
        }

    @api.get("/benchmark/examples")
    def list_benchmark_examples():
        return {"examples": [_serialize_example(ex) for ex in app.benchmarks.load_examples()]}

    @api.get("/benchmark/samples")
    def list_benchmark_samples():
        samples = JsonBenchmarkStore(BENCHMARKS_DIR / "sample_examples.json").load_examples()
        privacy = JsonBenchmarkStore(BENCHMARKS_DIR / "privacy_fixtures.json").load_examples()
        discovered = []
        for item in app.discovery.list_files():
            thumb = Path(item["thumb_path"]).name if item.get("thumb_path") else None
            discovered.append({
                "example_id": f"page_{item['page_id']}",
                "page_id": item["page_id"],
                "file_title": item["title"],
                "image_file": thumb,
                "existing_categories": item["categories"],
                "privacy_route": item["privacy_route"],
                "security_status": item["security_status"],
            })
        return {
            "samples": [_serialize_example(ex) for ex in samples],
            "privacy_fixtures": [_serialize_example(ex) for ex in privacy],
            "discovered": discovered,
        }

    @api.get("/benchmark/blind")
    def pending_blind_photos():
        queue = BENCHMARKS_DIR / "blind_queue.json"
        if not queue.exists():
            return {"pending": []}
        saved = {ex.example_id for ex in app.benchmarks.load_examples()}
        return {"pending": [
            {"example_id": row["example_id"], "image_file": row["image_file"],
             "restricted": True, "inherited_label_checked": False}
            for row in json.loads(queue.read_bytes())["pending"]
            if row["example_id"] not in saved
        ]}

    @api.get("/benchmark/image/{image_name}")
    def get_benchmark_image(image_name: str):
        lower = image_name.lower()
        if (
            not lower.endswith((".png", ".jpg", ".jpeg"))
            or "/" in image_name
            or "\\" in image_name
            or ".." in image_name
            or Path(image_name).name != image_name
        ):
            return JSONResponse({"error": "Invalid image name"}, status_code=400)
        media_type = "image/png" if lower.endswith(".png") else "image/jpeg"
        for directory in (BENCHMARKS_DIR / "images", app.storage.cache_dir):
            candidate = directory / image_name
            if candidate.is_file():
                return Response(
                    content=candidate.read_bytes(),
                    media_type=media_type,
                    headers={"X-Content-Type-Options": "nosniff"},
                )
        return JSONResponse({"error": "Image not found"}, status_code=404)

    @api.post("/benchmark/annotations")
    def save_benchmark_annotation(item: AnnotationInput):
        require_reviewer(Actor.REVIEWER)
        try:
            subject_type = SubjectType(item.subject_type)
        except ValueError:
            return JSONResponse({"error": "Invalid subject type"}, status_code=400)
        example = BenchmarkExample(
            example_id=item.example_id,
            subject_type=subject_type,
            cluster_id=item.cluster_id,
            verified_subjects=tuple(item.verified_subjects),
            applicable_categories=tuple(item.applicable_categories),
            acceptable_alternatives=tuple(item.acceptable_alternatives),
            negative_examples=tuple(item.negative_examples),
            withhold_identification=item.withhold_identification,
            existing_categories=tuple(item.existing_categories),
            inherited_label_checked=item.inherited_label_checked,
            restricted=item.restricted,
            privacy_scenario=item.privacy_scenario,
            expected_privacy_route=item.expected_privacy_route,
            page_id=item.page_id,
            file_title=item.file_title,
            image_file=item.image_file,
        )
        app.benchmarks.save_example(example)
        return {"saved": example.example_id}

    def _load_adjudications() -> dict:
        path = bm_dir / "adjudications.json"
        if not path.exists():
            return {"version": "v1", "decisions": {}}
        return json.loads(path.read_text(encoding="utf-8"))

    def _load_alias_decisions() -> dict:
        path = bm_dir / "alias_table.json"
        if not path.exists():
            return {"version": "v1", "decisions": {}, "alias_table": {}}
        return json.loads(path.read_text(encoding="utf-8"))

    @api.get("/benchmark/adjudication")
    def get_adjudication_queue():
        queue_path = bm_dir / "adjudication_queue.json"
        if not queue_path.exists():
            return {"items": [], "summary": {}}
        queue_data = json.loads(queue_path.read_text(encoding="utf-8"))
        saved = _load_adjudications().get("decisions", {})
        suggested_fixes = {
            3: {
                "verified_subjects": ["Garlanded Sri Bhairavar shrine"],
                "applicable_categories": ["Category:Sri Veeramakaliamman Temple"],
                "acceptable_alternatives": ["Category:Hindu sculptures in Singapore"],
                "negative_examples": ["Category:Ganesha statues in Singapore", "Category:Statues of Murugan"],
                "resolution_note": "Shrine inscription reads SRI BHAIRAVAR; rejected Ganesha.",
            },
            14: {
                "verified_subjects": ["The Rain Vortex indoor waterfall at Jewel Changi Airport"],
                "applicable_categories": ["Category:The Rain Vortex"],
                "acceptable_alternatives": ["Category:Jewel Changi Airport"],
                "negative_examples": ["Category:Rain Oculus", "Category:Marina Bay Sands"],
                "resolution_note": "Confirmed The Rain Vortex at Jewel Changi; rejected Rain Oculus and Marina Bay Sands.",
            },
            96: {
                "verified_subjects": ["Four Seasons restaurant sign and escalator at Capitol Piazza"],
                "applicable_categories": ["Category:Escalators in Singapore", "Category:Interior of Capitol Piazza", "Category:Chinese style restaurants in Singapore"],
                "acceptable_alternatives": [],
                "negative_examples": ["Category:Four Seasons Hotel Singapore", "Category:Hotels in Singapore"],
                "resolution_note": "Confirmed Four Seasons restaurant at Capitol Piazza; rejected hotel.",
            },
            163: {
                "verified_subjects": ["Raffles City atrium with indoor palms"],
                "applicable_categories": ["Category:Interior of Raffles City"],
                "acceptable_alternatives": ["Category:Shopping malls in Singapore"],
                "negative_examples": ["Category:Ngee Ann City", "Category:ION Orchard"],
                "resolution_note": "Confirmed Raffles City atrium; rejected Ngee Ann City.",
            },
            197: {
                "verified_subjects": ["Raffles City atrium with indoor palms and Robinsons"],
                "applicable_categories": ["Category:Interior of Raffles City"],
                "acceptable_alternatives": ["Category:Shopping malls in Singapore"],
                "negative_examples": ["Category:Ngee Ann City", "Category:ION Orchard"],
                "resolution_note": "Confirmed Raffles City atrium; rejected Ngee Ann City.",
            },
            208: {
                "verified_subjects": ["Illuminated Parliament House and CBD skyline at night"],
                "applicable_categories": ["Category:Parliament House, Singapore, at night", "Category:Central Business District, Singapore, at night", "Category:Night skylines in Singapore"],
                "acceptable_alternatives": ["Category:Parliament House, Singapore"],
                "negative_examples": ["Category:National Gallery Singapore at night", "Category:Old Supreme Court Building, Singapore", "Category:National Museum of Singapore"],
                "resolution_note": "Confirmed Parliament House at night; rejected Former Supreme Court / National Gallery.",
            },
            410: {
                "verified_subjects": ["Elevated view along Bayfront Bridge beside The Helix Bridge"],
                "applicable_categories": ["Category:Bayfront Bridge", "Category:The Helix Bridge", "Category:Marina Centre"],
                "acceptable_alternatives": ["Category:Marina Bay, Singapore", "Category:Bridges in Singapore"],
                "negative_examples": ["Category:Esplanade Bridge"],
                "resolution_note": "Confirmed Bayfront Bridge beside The Helix Bridge; rejected Esplanade Bridge and removed Helix Bridge from negatives.",
            },
            4: {
                "applicable_categories": ["Category:Plants in the Singapore Botanic Gardens"],
                "acceptable_alternatives": ["Category:Flora of Singapore"],
                "resolution_note": "Collapsed redirect collision Plants of Singapore -> Flora of Singapore.",
            },
            21: {
                "applicable_categories": ["Category:Singapore Botanic Gardens"],
                "acceptable_alternatives": ["Category:Trees in Singapore"],
                "negative_examples": [],
                "resolution_note": "Removed Aerial roots -> Pneumatophores redirect collision pending botanical check.",
            },
            214: {
                "applicable_categories": ["Category:History of Singapore", "Category:Gardens in Singapore"],
                "acceptable_alternatives": ["Category:1880s photographs of Singapore"],
                "resolution_note": "Collapsed redirect collision Historical photographs of Singapore -> History of Singapore.",
            },
            307: {
                "applicable_categories": ["Category:Singapore Botanic Gardens"],
                "acceptable_alternatives": ["Category:Trees in Singapore"],
                "negative_examples": [],
                "resolution_note": "Removed Aerial roots -> Pneumatophores redirect collision pending botanical check.",
            },
            397: {
                "verified_subjects": ["Traffic below Swissôtel The Stamford"],
                "applicable_categories": ["Category:Swissôtel The Stamford"],
                "acceptable_alternatives": ["Category:Streets in Singapore"],
                "negative_examples": ["Category:Marina Bay Sands"],
                "commons_error": True,
                "resolution_note": "Commons mis-categorised under Marina Bay Sands; kept Swissôtel The Stamford and valid negative.",
            },
        }
        sections = [
            ("p1", "p1_blind_conflicts"),
            ("p2", "p2_collisions_and_nonconflict_negative_matches"),
            ("p3a", "p3_commons_miscategorisations"),
            ("p3b", "p3_other_reviews"),
            ("p4", "p4_candidate_additions"),
        ]
        items = []
        seen = set()
        for priority, key in sections:
            for raw in queue_data.get(key, []):
                eid = raw["example_id"]
                if eid in seen:
                    continue
                seen.add(eid)
                dec = saved.get(eid, {})
                sug = suggested_fixes.get(raw["position"])
                items.append({
                    **raw,
                    "priority": priority,
                    "image_file": f"{eid}.jpg",
                    "blind_verified_subjects": list(raw.get("blind_subjects", [])),
                    "blind_applicable_categories": list(raw.get("applicable_categories", [])),
                    "blind_acceptable_alternatives": list(raw.get("acceptable_alternatives", [])),
                    "blind_negative_examples": list(raw.get("negative_examples", [])),
                    "suggested": sug,
                    "applicable_categories": dec.get("applicable_categories", raw.get("applicable_categories", [])),
                    "acceptable_alternatives": dec.get("acceptable_alternatives", raw.get("acceptable_alternatives", [])),
                    "negative_examples": dec.get("negative_examples", raw.get("negative_examples", [])),
                    "verified_subjects": dec.get("verified_subjects", raw.get("blind_subjects", [])),
                    "withhold_identification": dec.get("withhold_identification", False),
                    "restricted": dec.get("restricted", False),
                    "commons_error": dec.get("commons_error", bool(raw.get("commons_error_suspected", False))),
                    "resolution_note": dec.get("resolution_note", ""),
                    "decision_status": dec.get("decision_status", raw.get("decision_status", "pending")),
                })
        return {"items": items, "summary": queue_data.get("summary", {})}

    @api.post("/benchmark/adjudication")
    def save_adjudication(item: AdjudicationInput):
        require_reviewer(Actor.REVIEWER)
        data = _load_adjudications()
        decisions = data.setdefault("decisions", {})
        decisions[item.example_id] = {
            "position": item.position,
            "decision_status": item.decision_status,
            "verified_subjects": item.verified_subjects,
            "applicable_categories": item.applicable_categories,
            "acceptable_alternatives": item.acceptable_alternatives,
            "negative_examples": item.negative_examples,
            "withhold_identification": item.withhold_identification,
            "restricted": item.restricted,
            "commons_error": item.commons_error,
            "resolution_note": item.resolution_note,
        }
        _atomic_write_json(bm_dir / "adjudications.json", data)
        return {"saved": item.example_id, "decision_status": item.decision_status}

    @api.get("/benchmark/aliases")
    def get_aliases():
        draft_path = bm_dir / "alias_table_draft.json"
        draft = json.loads(draft_path.read_text(encoding="utf-8")) if draft_path.exists() else {}
        saved = _load_alias_decisions()
        return {
            "verified_redirects": draft.get("verified_redirects", {}),
            "proposed_normalisations": draft.get("proposed_normalisations", {}),
            "unresolved_recurring_missing": draft.get("unresolved_recurring_missing", []),
            "decisions": saved.get("decisions", {}),
            "alias_table": saved.get("alias_table", {}),
        }

    @api.post("/benchmark/aliases")
    def save_alias_decision(item: AliasDecisionInput):
        require_reviewer(Actor.REVIEWER)
        alias = item.alias.strip()
        canonical = item.canonical.strip()
        if not alias.startswith("Category:"):
            return JSONResponse({"error": "Alias must start with Category:"}, status_code=400)
        if item.status == "approved":
            if not canonical.startswith("Category:") or canonical == alias:
                return JSONResponse({"error": "Approved canonical target must start with Category: and differ from alias"}, status_code=400)
        data = _load_alias_decisions()
        decisions = data.setdefault("decisions", {})
        if item.status == "pending":
            decisions.pop(alias, None)
        else:
            decisions[alias] = {
                "canonical": canonical,
                "status": item.status,
                "source": item.source,
            }
        data["alias_table"] = {
            k: v["canonical"]
            for k, v in sorted(decisions.items())
            if v.get("status") == "approved" and v.get("canonical")
        }
        _atomic_write_json(bm_dir / "alias_table.json", data)
        return {"saved": alias, "status": item.status, "approved_count": len(data["alias_table"])}

    @api.post("/benchmark/aliases/approve-redirects")
    def approve_all_redirects():
        require_reviewer(Actor.REVIEWER)
        draft_path = bm_dir / "alias_table_draft.json"
        if not draft_path.exists():
            return JSONResponse({"error": "Draft alias table not found"}, status_code=404)
        draft = json.loads(draft_path.read_text(encoding="utf-8"))
        data = _load_alias_decisions()
        decisions = data.setdefault("decisions", {})
        count = 0
        for alias, canonical in draft.get("verified_redirects", {}).items():
            decisions[alias] = {"canonical": canonical, "status": "approved", "source": "redirect"}
            count += 1
        data["alias_table"] = {
            k: v["canonical"]
            for k, v in sorted(decisions.items())
            if v.get("status") == "approved" and v.get("canonical")
        }
        _atomic_write_json(bm_dir / "alias_table.json", data)
        return {"approved_redirects": count, "approved_count": len(data["alias_table"])}

    return api


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Singapore Commons | Fixture review</title>
<style>body{font:17px/1.6 system-ui;max-width:680px;margin:8vh auto;padding:1rem;color:#183840}
button{background:#126457;color:white;padding:.7rem 1rem;border:0;border-radius:.4rem;cursor:pointer}
article{background:#eff6f5;padding:1rem;margin:1rem 0}small{letter-spacing:.12em}</style>
<small>SG COMMONS / OFFLINE FIXTURE</small><h1>Review a synthetic photograph</h1>
<p>This exercise stores decisions locally. It cannot edit Wikimedia. <a href="/benchmark">Open benchmark annotations</a>.</p>
<p id="status"></p><section></section>
<script>
const statusLine=document.querySelector('#status'), panel=document.querySelector('section');
function button(text,fn){const b=document.createElement('button');b.textContent=text;
 b.onclick=fn;panel.append(b,' ')}
async function load(path='/fixture',body){
 const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json',
 'X-SG-Cats':'review'},body:JSON.stringify(body)}:{});
 if(!r.ok){statusLine.textContent='Request failed or outdated. Refresh to continue.';panel.replaceChildren();return}
 const data=await r.json();panel.replaceChildren();statusLine.textContent='State: '+data.state;
 if(data.state==='empty')button('Run fixture',()=>load('/fixture',{}));
 for(const item of data.history){const a=document.createElement('article');
 a.textContent='Revision '+item.revision+' · '+item.body.evidence.observation.subject+
 ' → '+item.body.category+' · '+(item.outcome||'Undecided');panel.append(a)}
 if(data.state==='review')for(const outcome of ['approved','rejected'])
 button(outcome==='approved'?'Approve':'Reject',()=>load('/fixture/decision',{revision:data.revision,outcome}));
}
load()
</script></html>"""


BENCHMARK_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Singapore Commons | Benchmark annotation</title>
<style>
body{font:15px/1.5 system-ui;max-width:1120px;margin:3vh auto;padding:1rem;color:#183840}
h1{margin:.2rem 0 .4rem}h2{margin:1.2rem 0 .5rem;font-size:1.1rem}small{letter-spacing:.12em;color:#4a6b73}
.layout{display:grid;grid-template-columns:1.15fr .85fr;gap:1.2rem;align-items:start}
@media(max-width:860px){.layout{grid-template-columns:1fr}}
.preview{background:#10252b;color:#d6e4e7;border-radius:.5rem;padding:.8rem;margin-bottom:.9rem;text-align:center}
.preview img{max-width:100%;max-height:260px;border-radius:.35rem;display:none;margin:0 auto .5rem}
form{display:grid;gap:.65rem;background:#eff6f5;padding:1rem;border-radius:.5rem}
label{display:grid;gap:.2rem;font-weight:600;font-size:.88rem}
input,select{font:inherit;padding:.4rem .5rem;border:1px solid #b5cccf;border-radius:.35rem;background:white}
.row{display:grid;grid-template-columns:1fr 1fr;gap:.65rem}
.checks{display:flex;flex-wrap:wrap;gap:.9rem;font-weight:500}
.checks label{display:flex;align-items:center;gap:.35rem}
button{background:#126457;color:white;padding:.55rem .95rem;border:0;border-radius:.35rem;cursor:pointer;font:inherit;font-weight:600}
button.secondary{background:#4a6b73}
.tabs{display:flex;gap:.4rem;flex-wrap:wrap;margin-bottom:.7rem}
.tabs button{background:#d7e5e4;color:#183840;padding:.4rem .75rem;font-size:.88rem}
.tabs button.active{background:#126457;color:white}
.pills{display:flex;gap:.35rem;flex-wrap:wrap;align-items:center;margin-bottom:.6rem}
.pills button{background:#e7f0ef;color:#183840;padding:.25rem .6rem;font-size:.8rem}
.pills button.active{background:#183840;color:white}
.badge{display:inline-block;padding:.1rem .4rem;border-radius:.25rem;font-size:.75rem;font-weight:700;background:#d7e5e4;color:#183840;margin-right:.3rem}
.badge.approved{background:#c8ebd9;color:#0f5132}
.badge.rejected{background:#f8d7da;color:#842029}
.badge.p1{background:#f8d7da;color:#842029}
.badge.p2,.badge.p3a{background:#fff3cd;color:#664d03}
.box{background:#eff6f5;padding:.9rem;border-radius:.5rem;margin-bottom:.7rem;display:grid;gap:.55rem}
.alias-row{display:grid;grid-template-columns:1fr;gap:.4rem;background:#f7faf9;border:1px solid #d7e5e4;padding:.65rem;margin:.45rem 0;border-radius:.4rem}
.alias-actions{display:flex;gap:.4rem;align-items:center;flex-wrap:wrap}
.alias-actions input{flex:1;min-width:220px}
.compare-grid{display:grid;grid-template-columns:1fr 1fr;gap:.55rem}
@media(max-width:700px){.compare-grid{grid-template-columns:1fr}}
.compare-card{background:#fff;border:1px solid #d7e5e4;border-radius:.35rem;padding:.55rem .65rem;font-size:.83rem}
.compare-card h3{margin:0 0 .35rem;font-size:.82rem;text-transform:uppercase;letter-spacing:.05em;color:#4a6b73}
.diff-box{background:#fff;border:1px solid #b5cccf;border-radius:.35rem;padding:.5rem .65rem;font-size:.83rem}
.diff-add{color:#0f5132;background:#d1e7dd;padding:.05rem .3rem;border-radius:.2rem;margin-right:.25rem;display:inline-block}
.diff-del{color:#842029;background:#f8d7da;padding:.05rem .3rem;border-radius:.2rem;margin-right:.25rem;text-decoration:line-through;display:inline-block}
.chip-btn{background:#e7f0ef;color:#183840;padding:.15rem .45rem;font-size:.76rem;font-weight:500;margin:.15rem .2rem .15rem 0}
.chip-btn:hover{background:#cfe3e1}
.hidden{display:none!important}
article{display:grid;grid-template-columns:72px 1fr;gap:.75rem;background:#f7faf9;border:1px solid #d7e5e4;padding:.65rem;margin:.5rem 0;border-radius:.4rem;align-items:center}
article img{width:72px;height:54px;object-fit:cover;border-radius:.3rem;background:#d7e5e4}
.meta{color:#4a6b73;font-size:.82rem}
#msg{font-weight:600;min-height:1.4em;color:#126457}
</style>
<small>SG COMMONS / PHASE 3 BENCHMARK</small>
<h1>Photograph benchmark annotation</h1>
<p>Select a photograph from the bundled samples, privacy fixtures, or discovered photos on the right to inspect its image and record ground-truth labels locally. <a href="/">Back to fixture review</a>.</p>
<p id="msg"></p>
<div class="layout">
 <div>
  <div class="preview">
   <img id="previewImg" alt="Selected photograph preview">
   <div id="previewCaption">Select a sample or discovered photograph to preview its image.</div>
  </div>
  <form id="f">
   <div class="row">
    <label>Example ID<input name="example_id" required placeholder="ex_lm_01"></label>
    <label>Cluster ID (bursts / near-duplicates)<input name="cluster_id" required placeholder="cl_merlion_01"></label>
   </div>
   <div class="row">
    <label>Commons File title<input name="file_title" placeholder="File:Synthetic_ex_lm_01.png"></label>
    <label>Local image filename<input name="image_file" placeholder="ex_lm_01.png"></label>
   </div>
   <label>Subject type
    <select name="subject_type" required>
     <option value="">Choose a subject after inspection</option>
     <option value="landmarks">Landmarks</option>
     <option value="ordinary_buildings_hdb">Ordinary buildings and HDB blocks</option>
     <option value="shophouses">Shophouses</option>
     <option value="roads_infrastructure">Roads and infrastructure</option>
     <option value="religious_buildings">Religious buildings</option>
     <option value="signs_plaques_inscriptions">Signs, plaques and inscriptions</option>
     <option value="parks_natural_features">Parks and natural features</option>
     <option value="skylines_distant">Skylines and distant subjects</option>
     <option value="interiors">Interiors</option>
     <option value="ambiguous_metadata">Ambiguous or misleading metadata</option>
     <option value="unknown_subjects">Unknown or poorly documented subjects</option>
     <option value="portraits_people">Portraits / people (local privacy &amp; biography)</option>
    </select>
   </label>
   <div class="row">
    <label>Privacy scenario
     <select name="privacy_scenario">
      <option value="">(None / ordinary accuracy benchmark)</option>
      <option value="portrait">Portrait (biography)</option>
      <option value="group">Group / crowd</option>
      <option value="memorial">Memorial / statue</option>
      <option value="masking">Incidental person / masking</option>
     </select>
    </label>
    <label>Expected privacy route
     <select name="expected_privacy_route">
      <option value="">(Not specified)</option>
      <option value="standard">Standard</option>
      <option value="derivative">Derivative (masked)</option>
      <option value="biography">Biography (local)</option>
      <option value="local">Local only</option>
      <option value="hold">Privacy hold</option>
     </select>
    </label>
   </div>
   <label>Verified subjects (separate entries with |)<input name="verified_subjects"></label>
   <label>Applicable categories (separate entries with |)<input name="applicable_categories"></label>
   <label>Acceptable alternatives / broader (separate entries with |)<input name="acceptable_alternatives"></label>
   <label>Negative examples (separate entries with |)<input name="negative_examples"></label>
   <label>Existing categories (hidden in blind runs, separate entries with |)<input name="existing_categories"></label>
   <div class="checks">
    <label><input type="checkbox" name="withhold_identification"> Withhold identification</label>
    <label><input type="checkbox" name="inherited_label_checked" checked> Inherited label checked</label>
    <label><input type="checkbox" name="restricted"> Restricted (local only)</label>
   </div>
   <div><button type="submit">Save annotation</button> <button type="button" class="secondary" id="clear">Clear form</button></div>
  </form>
  <form id="adjForm" class="hidden">
   <div id="adjMeta" class="meta"></div>
   <div id="adjNote" style="font-size:.9rem;background:#fff;padding:.5rem .65rem;border-radius:.35rem;border:1px solid #d7e5e4"></div>
   <div class="compare-grid">
    <div class="compare-card">
     <h3>Before · Blind assessment (read-only)</h3>
     <div id="adjBefore"></div>
    </div>
    <div class="compare-card">
     <h3>Commons visible (click to add)</h3>
     <div id="adjCommonsChips"></div>
    </div>
   </div>
   <div class="pills" style="margin:.1rem 0">
    <button type="button" id="adjApplySuggested" class="hidden">Apply suggested fix</button>
    <button type="button" id="adjUseCommons">Copy Commons → Applicable</button>
    <button type="button" id="adjResetBlind">Reset to blind</button>
   </div>
   <strong style="font-size:.85rem;color:#126457">After · Ground truth to save (editable)</strong>
   <label>Verified subjects (separate with |)<input name="verified_subjects"></label>
   <label>Applicable categories (separate with |)<input name="applicable_categories"></label>
   <label>Acceptable alternatives (separate with |)<input name="acceptable_alternatives"></label>
   <label>Negative examples (separate with |)<input name="negative_examples"></label>
   <div class="diff-box">
    <strong style="font-size:.8rem;color:#4a6b73">Changes you are approving (Before → After):</strong>
    <div id="adjDiff" style="margin-top:.3rem"></div>
   </div>
   <div class="row">
    <label>Decision status
     <select name="decision_status">
      <option value="approved">Approved</option>
      <option value="needs_followup">Needs follow-up</option>
      <option value="deferred">Deferred</option>
      <option value="pending">Pending</option>
     </select>
    </label>
    <label>Resolution note<input name="resolution_note" placeholder="Why this resolution was chosen"></label>
   </div>
   <div class="checks">
    <label><input type="checkbox" name="withhold_identification"> Withhold identification</label>
    <label><input type="checkbox" name="restricted"> Restricted (local only)</label>
    <label><input type="checkbox" name="commons_error"> Commons mis-categorised</label>
   </div>
   <div><button type="submit">Save decision</button> <button type="button" class="secondary" id="adjSaveNext">Save &amp; next pending</button></div>
  </form>
  <div id="aliasPanel" class="box hidden">
   <strong>Alias table controls</strong>
   <div id="aliasStats" class="meta"></div>
   <div><button type="button" id="approveRedirectsBtn">Approve all verified redirects</button></div>
   <form id="customAliasForm" style="padding:.65rem">
    <label>Add custom alias (Category:...)<input name="alias" required placeholder="Category:Skyline of Singapore"></label>
    <label>Canonical Commons target (Category:...)<input name="canonical" required placeholder="Category:Skylines of Singapore"></label>
    <div><button type="submit">Approve &amp; add alias</button></div>
   </form>
  </div>
 </div>
 <div>
  <div class="tabs">
   <button type="button" data-tab="samples" class="active">Bundled samples</button>
   <button type="button" data-tab="blind">Blind queue</button>
   <button type="button" data-tab="adjudication">Adjudication</button>
   <button type="button" data-tab="aliases">Alias table</button>
   <button type="button" data-tab="privacy">Privacy fixtures</button>
   <button type="button" data-tab="discovered">Discovered photos</button>
   <button type="button" data-tab="saved">Saved annotations</button>
  </div>
  <div id="subFilters" class="pills hidden"></div>
  <section id="list"></section>
 </div>
</div>
<script>
const form=document.querySelector('#f'), adjForm=document.querySelector('#adjForm'), aliasPanel=document.querySelector('#aliasPanel');
const customAliasForm=document.querySelector('#customAliasForm'), subFilters=document.querySelector('#subFilters');
const msg=document.querySelector('#msg'), list=document.querySelector('#list');
const previewBox=document.querySelector('.preview'), previewImg=document.querySelector('#previewImg'), previewCaption=document.querySelector('#previewCaption');
const adjMeta=document.querySelector('#adjMeta'), adjNote=document.querySelector('#adjNote');
const adjBefore=document.querySelector('#adjBefore'), adjCommonsChips=document.querySelector('#adjCommonsChips'), adjDiff=document.querySelector('#adjDiff');
const adjApplySuggested=document.querySelector('#adjApplySuggested');
const aliasStats=document.querySelector('#aliasStats');
const split=v=>v.split('|').map(s=>s.trim()).filter(Boolean);
let currentTab='samples', adjFilter='all', adjPendingOnly=false, aliasFilter='all';
let state={samples:[],blind:[],privacy_fixtures:[],discovered:[],saved:[],adjudication:[],aliases:{verified_redirects:{},proposed_normalisations:{},unresolved_recurring_missing:[],decisions:{},alias_table:{}}};
let currentPageId=null, currentAdj=null;

function updatePreview(imageFile, title){
 if(imageFile){
  previewImg.src='/benchmark/image/'+encodeURIComponent(imageFile);
  previewImg.style.display='block';
  previewCaption.textContent=(title||imageFile);
 }else{
  previewImg.removeAttribute('src');
  previewImg.style.display='none';
  previewCaption.textContent='No local image selected.';
 }
}
function switchLeftPanel(){
 const isAdj=currentTab==='adjudication', isAlias=currentTab==='aliases';
 form.classList.toggle('hidden', isAdj || isAlias);
 adjForm.classList.toggle('hidden', !isAdj);
 aliasPanel.classList.toggle('hidden', !isAlias);
 previewBox.classList.toggle('hidden', isAlias);
}
function fill(ex){
 currentPageId=ex.page_id??null;
 form.example_id.value=ex.example_id||'';
 form.cluster_id.value=ex.cluster_id||('cl_'+(ex.example_id||'item'));
 form.file_title.value=ex.file_title||'';
 form.image_file.value=ex.image_file||'';
 form.subject_type.value=ex.subject_type||'';
 for(const field of ['verified_subjects','applicable_categories','acceptable_alternatives','negative_examples','existing_categories']){
  form.elements[field].value=(ex[field]||[]).join(' | ');
 }
 form.withhold_identification.checked=!!ex.withhold_identification;
 form.inherited_label_checked.checked=ex.inherited_label_checked!==false;
 form.restricted.checked=!!ex.restricted;
 form.privacy_scenario.value=ex.privacy_scenario||'';
 form.expected_privacy_route.value=ex.expected_privacy_route||'';
 updatePreview(ex.image_file, ex.file_title||ex.example_id);
}
function renderAdjDiff(){
 adjDiff.replaceChildren();
 if(!currentAdj)return;
 const fields=[
  ['Applicable', currentAdj.blind_applicable_categories||[], split(adjForm.applicable_categories.value)],
  ['Alternatives', currentAdj.blind_acceptable_alternatives||[], split(adjForm.acceptable_alternatives.value)],
  ['Negatives', currentAdj.blind_negative_examples||[], split(adjForm.negative_examples.value)],
  ['Subjects', currentAdj.blind_verified_subjects||[], split(adjForm.verified_subjects.value)],
 ];
 let anyChange=false;
 for(const [label, before, after] of fields){
  const bSet=new Set(before), aSet=new Set(after);
  const removed=before.filter(x=>!aSet.has(x));
  const added=after.filter(x=>!bSet.has(x));
  if(!removed.length && !added.length)continue;
  anyChange=true;
  const line=document.createElement('div');line.style.marginBottom='.25rem';
  const lbl=document.createElement('strong');lbl.textContent=label+': ';
  line.append(lbl);
  for(const r of removed){const s=document.createElement('span');s.className='diff-del';s.textContent='− '+r;line.append(s)}
  for(const a of added){const s=document.createElement('span');s.className='diff-add';s.textContent='+ '+a;line.append(s)}
  adjDiff.append(line);
 }
 if(!anyChange){
  const p=document.createElement('span');p.className='meta';
  p.textContent='No edits yet — saving now will keep the original blind values as-is.';
  adjDiff.append(p);
 }
}
function addCatToField(fieldName, cat){
 const vals=split(adjForm.elements[fieldName].value);
 if(!vals.includes(cat)) vals.push(cat);
 adjForm.elements[fieldName].value=vals.join(' | ');
 renderAdjDiff();
}
function applySuggestedToForm(item){
 if(!item||!item.suggested)return;
 const s=item.suggested;
 if(s.verified_subjects) adjForm.verified_subjects.value=s.verified_subjects.join(' | ');
 if(s.applicable_categories) adjForm.applicable_categories.value=s.applicable_categories.join(' | ');
 if(s.acceptable_alternatives!==undefined) adjForm.acceptable_alternatives.value=s.acceptable_alternatives.join(' | ');
 if(s.negative_examples!==undefined) adjForm.negative_examples.value=s.negative_examples.join(' | ');
 if(s.resolution_note) adjForm.resolution_note.value=s.resolution_note;
 if(s.commons_error!==undefined) adjForm.commons_error.checked=!!s.commons_error;
 renderAdjDiff();
}
function fillAdj(item){
 currentAdj=item||null;
 if(!item){adjMeta.textContent='No item selected.';adjNote.textContent='';adjBefore.replaceChildren();adjCommonsChips.replaceChildren();adjDiff.replaceChildren();updatePreview('','');return}
 adjMeta.replaceChildren();
 const b=document.createElement('span');b.className='badge '+item.priority;b.textContent=item.priority.toUpperCase();
 const info=document.createTextNode(' Pos '+item.position+' (B'+item.batch+') · '+item.file_title+' · ');
 const a=document.createElement('a');a.href=item.permanent_link;a.target='_blank';a.rel='noopener noreferrer';a.textContent='Open on Commons (rev '+item.revision+')';
 adjMeta.append(b, info, a);
 adjNote.textContent=item.note||'';
 adjBefore.replaceChildren();
 for(const [lbl, vals] of [
  ['Subjects', item.blind_verified_subjects||[]],
  ['Applicable', item.blind_applicable_categories||[]],
  ['Alternatives', item.blind_acceptable_alternatives||[]],
  ['Negatives', item.blind_negative_examples||[]],
 ]){
  const d=document.createElement('div');
  const s=document.createElement('strong');s.textContent=lbl+': ';
  d.append(s, document.createTextNode(vals.join(' | ')||'(none)'));
  adjBefore.append(d);
 }
 adjCommonsChips.replaceChildren();
 if(!(item.commons_visible||[]).length){
  adjCommonsChips.textContent='(none)';
 }else{
  for(const c of item.commons_visible){
   const cb=document.createElement('button');cb.type='button';cb.className='chip-btn';cb.textContent='+ '+c;
   cb.title='Add to Applicable categories';
   cb.onclick=()=>addCatToField('applicable_categories', c);
   adjCommonsChips.append(cb);
  }
 }
 adjApplySuggested.classList.toggle('hidden', !item.suggested);
 adjForm.verified_subjects.value=(item.verified_subjects||[]).join(' | ');
 adjForm.applicable_categories.value=(item.applicable_categories||[]).join(' | ');
 adjForm.acceptable_alternatives.value=(item.acceptable_alternatives||[]).join(' | ');
 adjForm.negative_examples.value=(item.negative_examples||[]).join(' | ');
 adjForm.decision_status.value=item.decision_status==='pending'?'approved':(item.decision_status||'approved');
 adjForm.resolution_note.value=item.resolution_note||'';
 adjForm.withhold_identification.checked=!!item.withhold_identification;
 adjForm.restricted.checked=!!item.restricted;
 adjForm.commons_error.checked=!!item.commons_error;
 if(item.decision_status==='pending' && item.suggested){applySuggestedToForm(item)}
 else{renderAdjDiff()}
 updatePreview(item.image_file, 'Pos '+item.position+' · '+item.file_title);
}
for(const fn of ['verified_subjects','applicable_categories','acceptable_alternatives','negative_examples']){
 adjForm.elements[fn].oninput=renderAdjDiff;
}
adjApplySuggested.onclick=()=>applySuggestedToForm(currentAdj);
document.querySelector('#adjUseCommons').onclick=()=>{
 if(!currentAdj)return;
 adjForm.applicable_categories.value=(currentAdj.commons_visible||[]).join(' | ');
 renderAdjDiff();
};
document.querySelector('#adjResetBlind').onclick=()=>{
 if(!currentAdj)return;
 adjForm.verified_subjects.value=(currentAdj.blind_verified_subjects||[]).join(' | ');
 adjForm.applicable_categories.value=(currentAdj.blind_applicable_categories||[]).join(' | ');
 adjForm.acceptable_alternatives.value=(currentAdj.blind_acceptable_alternatives||[]).join(' | ');
 adjForm.negative_examples.value=(currentAdj.blind_negative_examples||[]).join(' | ');
 adjForm.resolution_note.value='';
 renderAdjDiff();
};
form.image_file.oninput=()=>updatePreview(form.image_file.value.trim(), form.file_title.value.trim());
form.subject_type.onchange=()=>{if(form.subject_type.value==='portraits_people'){form.restricted.checked=true;if(!form.privacy_scenario.value)form.privacy_scenario.value='portrait';if(!form.expected_privacy_route.value)form.expected_privacy_route.value='biography'}};
document.querySelector('#clear').onclick=()=>{currentPageId=null;form.reset();form.inherited_label_checked.checked=true;msg.textContent='';updatePreview('','')};

for(const btn of document.querySelectorAll('.tabs button')){
 btn.onclick=()=>{
  currentTab=btn.dataset.tab;
  for(const b of document.querySelectorAll('.tabs button'))b.classList.toggle('active', b===btn);
  switchLeftPanel();
  renderSubFilters();
  renderList();
  if(currentTab==='blind') fill(state.blind[0]||{});
  if(currentTab==='adjudication') fillAdj(filteredAdjudication()[0]||null);
 };
}

function filteredAdjudication(){
 return state.adjudication.filter(it=>(adjFilter==='all'||it.priority===adjFilter)&&(!adjPendingOnly||it.decision_status==='pending'));
}

function renderSubFilters(){
 subFilters.replaceChildren();
 if(currentTab==='adjudication'){
  subFilters.classList.remove('hidden');
  const opts=[['all','All'],['p1','P1 Conflicts'],['p2','P2 Collisions/Neg'],['p3a','P3a Commons Errors'],['p3b','P3b Reviews'],['p4','P4 Candidates']];
  for(const [val,label] of opts){
   const b=document.createElement('button');b.type='button';b.textContent=label;b.classList.toggle('active',adjFilter===val);
   b.onclick=()=>{adjFilter=val;renderSubFilters();renderList();fillAdj(filteredAdjudication()[0]||null)};
   subFilters.append(b);
  }
  const lbl=document.createElement('label');lbl.style.display='inline-flex';lbl.style.alignItems='center';lbl.style.gap='.3rem';lbl.style.marginLeft='.4rem';
  const cb=document.createElement('input');cb.type='checkbox';cb.checked=adjPendingOnly;
  cb.onchange=()=>{adjPendingOnly=cb.checked;renderList();fillAdj(filteredAdjudication()[0]||null)};
  lbl.append(cb,'Pending only');
  subFilters.append(lbl);
 }else if(currentTab==='aliases'){
  subFilters.classList.remove('hidden');
  const opts=[['all','All'],['redirect','Redirects'],['normalisation','Normalisations'],['unresolved','Unresolved'],['approved','Approved']];
  for(const [val,label] of opts){
   const b=document.createElement('button');b.type='button';b.textContent=label;b.classList.toggle('active',aliasFilter===val);
   b.onclick=()=>{aliasFilter=val;renderSubFilters();renderList()};
   subFilters.append(b);
  }
 }else{
  subFilters.classList.add('hidden');
 }
}

function buildAliasRows(){
 const al=state.aliases, decs=al.decisions||{}, rows=[], seen=new Set();
 for(const [alias, canonical] of Object.entries(al.verified_redirects||{})){
  seen.add(alias);
  const d=decs[alias];
  rows.push({alias, canonical:d?d.canonical:canonical, status:d?d.status:'pending', source:'redirect', meta:'Verified Commons redirect'});
 }
 for(const [alias, info] of Object.entries(al.proposed_normalisations||{})){
  seen.add(alias);
  const d=decs[alias];
  rows.push({alias, canonical:d?d.canonical:info.canonical, status:d?d.status:'pending', source:'normalisation', meta:info.occurrences+'x · pos '+(info.positions||[]).slice(0,5).join(', ')});
 }
 for(const u of (al.unresolved_recurring_missing||[])){
  seen.add(u.title);
  const d=decs[u.title];
  rows.push({alias:u.title, canonical:d?d.canonical:'', status:d?d.status:'pending', source:'unresolved', meta:u.occurrences+'x · pos '+(u.positions||[]).slice(0,5).join(', ')});
 }
 for(const [alias, d] of Object.entries(decs)){
  if(!seen.has(alias)) rows.push({alias, canonical:d.canonical||'', status:d.status||'approved', source:d.source||'custom', meta:'Custom alias'});
 }
 return rows;
}

async function saveAlias(alias, canonical, status, source){
 const r=await fetch('/benchmark/aliases',{method:'POST',headers:{'Content-Type':'application/json','X-SG-Cats':'review'},body:JSON.stringify({alias,canonical,status,source})});
 if(!r.ok){const e=await r.json().catch(()=>({}));msg.textContent='Alias save failed: '+(e.error||r.status);return}
 const res=await r.json();
 msg.textContent='Saved alias '+res.saved+' ('+res.status+'). Total approved: '+res.approved_count;
 await refresh();
}

function renderAliasList(){
 const rows=buildAliasRows();
 const approvedCount=Object.keys(state.aliases.alias_table||{}).length;
 aliasStats.textContent=approvedCount+' approved in alias_table.json · '+Object.keys(state.aliases.verified_redirects||{}).length+' redirects · '+Object.keys(state.aliases.proposed_normalisations||{}).length+' proposed normalisations · '+(state.aliases.unresolved_recurring_missing||[]).length+' unresolved';
 const shown=rows.filter(r=>aliasFilter==='all'||(aliasFilter==='approved'?r.status==='approved':r.source===aliasFilter));
 if(!shown.length){const p=document.createElement('p');p.textContent='No alias entries match this filter.';list.append(p);return}
 for(const row of shown){
  const box=document.createElement('div');box.className='alias-row';
  const head=document.createElement('div');
  const badge=document.createElement('span');badge.className='badge '+row.status;badge.textContent=row.status.toUpperCase();
  const strong=document.createElement('strong');strong.textContent=row.alias+' ';
  const meta=document.createElement('span');meta.className='meta';meta.textContent='['+row.source+'] '+row.meta;
  head.append(badge, strong, meta);
  const actions=document.createElement('div');actions.className='alias-actions';
  const inp=document.createElement('input');inp.value=row.canonical;inp.placeholder='Category:Canonical target';
  const bApp=document.createElement('button');bApp.type='button';bApp.textContent='Approve';
  bApp.onclick=()=>saveAlias(row.alias, inp.value.trim(), 'approved', row.source);
  const bRej=document.createElement('button');bRej.type='button';bRej.className='secondary';bRej.textContent='Reject';
  bRej.onclick=()=>saveAlias(row.alias, inp.value.trim(), 'rejected', row.source);
  actions.append(inp, bApp, bRej);
  box.append(head, actions);
  list.append(box);
 }
}

function renderAdjudicationList(){
 const items=filteredAdjudication();
 const done=state.adjudication.filter(x=>x.decision_status!=='pending').length;
 const summary=document.createElement('p');summary.className='meta';
 summary.textContent=done+'/'+state.adjudication.length+' adjudicated · Showing '+items.length+' items.';
 list.append(summary);
 if(!items.length){const p=document.createElement('p');p.textContent='No adjudication items match this filter.';list.append(p);return}
 for(const it of items){
  const a=document.createElement('article');
  const thumb=document.createElement('img');thumb.loading='lazy';
  thumb.src='/benchmark/image/'+encodeURIComponent(it.image_file);thumb.alt=it.file_title;
  const info=document.createElement('div');
  const head=document.createElement('div');
  const bp=document.createElement('span');bp.className='badge '+it.priority;bp.textContent=it.priority.toUpperCase();
  const bs=document.createElement('span');bs.className='badge '+it.decision_status;bs.textContent=it.decision_status.toUpperCase();
  const strong=document.createElement('strong');strong.textContent='#'+it.position+' '+it.file_title;
  head.append(bp, bs, strong);
  const meta=document.createElement('div');meta.className='meta';meta.textContent=it.note;
  const btn=document.createElement('button');btn.type='button';btn.className='secondary';btn.textContent='Adjudicate';
  btn.style.marginTop='.35rem';btn.onclick=()=>fillAdj(it);
  info.append(head, meta, btn);
  a.append(thumb, info);
  list.append(a);
 }
}

function renderList(){
 list.replaceChildren();
 if(currentTab==='adjudication'){renderAdjudicationList();return}
 if(currentTab==='aliases'){renderAliasList();return}
 const items=currentTab==='privacy'?state.privacy_fixtures:state[currentTab];
 if(currentTab==='blind'){
  const count=document.createElement('p');
  count.textContent=items.length+' pending · Assess the photograph before consulting Commons.';
  list.append(count);
 }
 if(!items.length){const p=document.createElement('p');p.textContent='No items in this list yet.';list.append(p);return}
 for(const ex of items){
  const a=document.createElement('article');
  const thumb=document.createElement('img');
  thumb.loading='lazy';
  if(ex.image_file){thumb.src='/benchmark/image/'+encodeURIComponent(ex.image_file);thumb.alt=ex.file_title||ex.example_id}
  const info=document.createElement('div');
  const title=document.createElement('div');
  const strong=document.createElement('strong');strong.textContent=(ex.file_title||ex.example_id)+' ';
  const meta=document.createElement('div');meta.className='meta';
  meta.textContent=[ex.example_id, ex.subject_type, ex.privacy_scenario, ex.expected_privacy_route, ex.withhold_identification?'WITHHOLD':'', ex.restricted?'RESTRICTED':''].filter(Boolean).join(' · ');
  title.append(strong, meta);
  const body=document.createElement('div');body.className='meta';
  body.textContent='Categories: '+((ex.applicable_categories||[]).join(', ')||'(none)');
  const btn=document.createElement('button');btn.type='button';btn.className='secondary';btn.textContent='Inspect & annotate';
  btn.style.marginTop='.35rem';btn.onclick=()=>fill(ex);
  info.append(title, body, btn);
  a.append(thumb, info);
  list.append(a);
 }
}

async function refresh(){
 const [sr, er, br, ar, alr]=await Promise.all([
  fetch('/benchmark/samples'), fetch('/benchmark/examples'), fetch('/benchmark/blind'),
  fetch('/benchmark/adjudication'), fetch('/benchmark/aliases')
 ]);
 if(br.ok)state.blind=(await br.json()).pending;
 if(sr.ok){const s=await sr.json();state.samples=s.samples||[];state.privacy_fixtures=s.privacy_fixtures||[];state.discovered=s.discovered||[]}
 if(er.ok){const e=await er.json();state.saved=e.examples||[]}
 if(ar.ok){const a=await ar.json();state.adjudication=a.items||[]}
 if(alr.ok){state.aliases=await alr.json()}
 renderSubFilters();
 renderList();
 if(currentTab==='blind') fill(state.blind[0]||{});
 else if(currentTab==='adjudication'){
  const still=currentAdj?state.adjudication.find(x=>x.example_id===currentAdj.example_id):null;
  fillAdj(still||filteredAdjudication()[0]||null);
 }else if(currentTab!=='aliases' && !form.example_id.value && state.samples.length) fill(state.samples[0]);
}

async function submitAdjudication(advance){
 if(!currentAdj)return;
 const payload={
  example_id:currentAdj.example_id,
  position:currentAdj.position,
  decision_status:adjForm.decision_status.value,
  verified_subjects:split(adjForm.verified_subjects.value),
  applicable_categories:split(adjForm.applicable_categories.value),
  acceptable_alternatives:split(adjForm.acceptable_alternatives.value),
  negative_examples:split(adjForm.negative_examples.value),
  withhold_identification:adjForm.withhold_identification.checked,
  restricted:adjForm.restricted.checked,
  commons_error:adjForm.commons_error.checked,
  resolution_note:adjForm.resolution_note.value.trim(),
 };
 const r=await fetch('/benchmark/adjudication',{method:'POST',headers:{'Content-Type':'application/json','X-SG-Cats':'review'},body:JSON.stringify(payload)});
 if(!r.ok){msg.textContent='Adjudication save failed (HTTP '+r.status+').';return}
 msg.textContent='Saved adjudication for #'+payload.position+' ('+payload.decision_status+').';
 await refresh();
 if(advance){
  const nextPending=filteredAdjudication().find(x=>x.decision_status==='pending')||filteredAdjudication()[0]||null;
  fillAdj(nextPending);
 }
}
adjForm.onsubmit=async e=>{e.preventDefault();await submitAdjudication(false)};
document.querySelector('#adjSaveNext').onclick=()=>submitAdjudication(true);
document.querySelector('#approveRedirectsBtn').onclick=async ()=>{
 const r=await fetch('/benchmark/aliases/approve-redirects',{method:'POST',headers:{'Content-Type':'application/json','X-SG-Cats':'review'},body:'{}'});
 if(!r.ok){msg.textContent='Bulk approve failed (HTTP '+r.status+').';return}
 const res=await r.json();
 msg.textContent='Approved '+res.approved_redirects+' verified redirects. Total approved: '+res.approved_count;
 await refresh();
};
customAliasForm.onsubmit=async e=>{
 e.preventDefault();
 await saveAlias(customAliasForm.alias.value.trim(), customAliasForm.canonical.value.trim(), 'approved', 'custom');
 customAliasForm.reset();
};

form.onsubmit=async e=>{
 e.preventDefault();
 const payload={
  example_id:form.example_id.value.trim(),
  cluster_id:form.cluster_id.value.trim(),
  file_title:form.file_title.value.trim()||null,
  image_file:form.image_file.value.trim()||null,
  page_id:currentPageId,
  subject_type:form.subject_type.value,
  verified_subjects:split(form.verified_subjects.value),
  applicable_categories:split(form.applicable_categories.value),
  acceptable_alternatives:split(form.acceptable_alternatives.value),
  negative_examples:split(form.negative_examples.value),
  existing_categories:split(form.existing_categories.value),
  withhold_identification:form.withhold_identification.checked,
  inherited_label_checked:form.inherited_label_checked.checked,
  restricted:form.restricted.checked,
  privacy_scenario:form.privacy_scenario.value||null,
  expected_privacy_route:form.expected_privacy_route.value||null,
 };
 const r=await fetch('/benchmark/annotations',{method:'POST',headers:{'Content-Type':'application/json','X-SG-Cats':'review'},body:JSON.stringify(payload)});
 if(!r.ok){msg.textContent='Save failed (HTTP '+r.status+').';return}
 msg.textContent='Saved '+payload.example_id+' to local annotations.';
 await refresh();
};
switchLeftPanel();
refresh();
</script></html>"""
