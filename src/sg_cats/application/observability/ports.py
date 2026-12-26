from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class IngestionMetric:
    collection_id: str
    item_id: str
    duration_ms: float
    outcome: str


class Telemetry(Protocol):
    def completed(self, elapsed: float) -> None: ...

    def ingestion(self, metric: IngestionMetric) -> None: ...


class Disabled:
    def completed(self, elapsed):
        pass

    def ingestion(self, metric: IngestionMetric) -> None:
        pass
