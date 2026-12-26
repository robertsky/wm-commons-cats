import logging
import json
from time import monotonic
from uuid import uuid4
from sg_cats.domains.intelligence.ports import Analyser
from sg_cats.application.observability.ports import Telemetry
from sg_cats.shared.records import Evidence, Proposal, Work
from .ports import Jobs


class PythonRunner:
    def __init__(self, jobs: Jobs, analyser: Analyser, telemetry: Telemetry):
        self.jobs, self.analyser, self.telemetry = jobs, analyser, telemetry

    def run(self, work: Work) -> bool:
        self.jobs.enqueue(work)
        lease = self.jobs.claim(work.key, uuid4().hex)
        if not lease:
            return False
        start = monotonic()
        observation = self.analyser.observe(work)
        evidence = Evidence(work.file.image_hash, observation)
        self.jobs.finish(lease, Proposal(evidence, "Category:Synthetic landmarks"))
        logging.getLogger("sg_cats").info(json.dumps({
            "event": "proposal_saved", "job": work.key, "generation": lease.generation
        }))
        try:
            self.telemetry.completed(monotonic() - start)
        except Exception:
            logging.getLogger("sg_cats").warning('{"event":"telemetry_dropped"}')
        return True
