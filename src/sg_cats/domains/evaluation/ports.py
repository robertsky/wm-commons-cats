from typing import Protocol

from .model import AnalyserInput, BenchmarkExample, BenchmarkMetrics, Prediction


class BenchmarkAnalyser(Protocol):
    def analyse(self, item: AnalyserInput) -> Prediction: ...


class BenchmarkRepository(Protocol):
    def load_examples(self) -> tuple[BenchmarkExample, ...]: ...

    def save_example(self, example: BenchmarkExample) -> None: ...


class ExperimentExporter(Protocol):
    def export_summary(self, run_id: str, metrics: BenchmarkMetrics, *, restricted_excluded: int = 0) -> bool: ...
