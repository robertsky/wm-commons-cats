from dataclasses import dataclass
from enum import Enum
from hashlib import sha256


class Route(Enum):
    STANDARD = "standard"
    DERIVATIVE = "derivative"
    LOCAL = "local"
    BIOGRAPHY = "biography"
    HOLD = "hold"


class Lifecycle(Enum):
    TRANSIENT = "transient"
    RESTRICTED = "restricted"
    CACHE = "cache"
    REFERENCE = "reference"
    AUDIT = "audit"
    METRICS = "metrics"
    EXPORT = "export"

    def deadline(self, created):
        days = {self.TRANSIENT: 0, self.RESTRICTED: 30, self.CACHE: 30,
                self.METRICS: 30, self.EXPORT: 1}.get(self)
        return None if days is None else created + days * 86400


@dataclass(frozen=True)
class Clearance:
    work_key: str
    destination: str
    purpose: str
    payload_digest: str
    expires: float


def eligible(work, route, clearance, destination, purpose, payload, now, *,
             security_clear=False, privacy_clear=False):
    return bool(security_clear and privacy_clear
                and route in (Route.STANDARD, Route.DERIVATIVE)
                and clearance and clearance.expires > now
                and clearance.work_key == work.key
                and clearance.destination == destination
                and clearance.purpose == purpose
                and clearance.payload_digest == sha256(payload).hexdigest())
