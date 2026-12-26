from dataclasses import asdict, dataclass
from hashlib import sha256
import json


def digest(record):
    return sha256(json.dumps(asdict(record), sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class FileSnapshot:
    page_id: int
    revision: int
    image_hash: str


@dataclass(frozen=True)
class Work:
    file: FileSnapshot
    model: str = "fixture-v1"
    prompt: str = "observation-v1"
    policy: str = "local-v1"
    operation: str = "categorise"
    references: str = "none"
    purpose: str = "synthetic"

    @property
    def key(self):
        return digest(self)


@dataclass(frozen=True, kw_only=True)
class GraphWork(Work):
    graph_generation: str


@dataclass(frozen=True)
class Observation:
    subject: str


@dataclass(frozen=True)
class Evidence:
    source_version: str
    observation: Observation


@dataclass(frozen=True)
class Proposal:
    evidence: Evidence
    category: str
    person_id: str | None = None
    role: str | None = None

    def __post_init__(self):
        if bool(self.person_id) != bool(self.role):
            raise ValueError("Person and role must be supplied together")


@dataclass(frozen=True)
class Decision:
    job: str
    revision: int
    outcome: str
    operator: str
    at: float


@dataclass(frozen=True)
class Lease:
    job: str
    owner: str
    generation: int


class Conflict(Exception):
    """The expected state is no longer current."""
