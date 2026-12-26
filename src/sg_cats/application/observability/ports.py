from typing import Protocol


class Telemetry(Protocol):
    def completed(self, elapsed: float) -> None: ...


class Disabled:
    def completed(self, elapsed):
        pass
