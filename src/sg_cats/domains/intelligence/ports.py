from typing import Protocol
from sg_cats.shared.records import Observation, Work


class Analyser(Protocol):
    def observe(self, request: Work) -> Observation: ...
