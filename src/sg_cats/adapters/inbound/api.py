from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict
from typing import Literal
from sg_cats.domains.security.authority import Actor
from sg_cats.shared.records import Conflict
from sg_cats.adapters.outbound.fixture import SAMPLE
from .scheduler import tick


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int
    outcome: Literal["approved", "rejected"]


def create_api(app, port=8765):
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

    return api


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Singapore Commons | Fixture review</title>
<style>body{font:17px/1.6 system-ui;max-width:680px;margin:8vh auto;padding:1rem;color:#183840}
button{background:#126457;color:white;padding:.7rem 1rem;border:0;border-radius:.4rem;cursor:pointer}
article{background:#eff6f5;padding:1rem;margin:1rem 0}small{letter-spacing:.12em}</style>
<small>SG COMMONS / OFFLINE FIXTURE</small><h1>Review a synthetic photograph</h1>
<p>This exercise stores decisions locally. It cannot edit Wikimedia.</p>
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
