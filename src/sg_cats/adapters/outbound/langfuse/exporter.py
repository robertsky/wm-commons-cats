from sg_cats.application.observability.redaction import redact_experiment_event
from sg_cats.domains.evaluation.model import BenchmarkMetrics


class DisabledExperimentExporter:
    def export_summary(self, run_id: str, metrics: BenchmarkMetrics, *, restricted_excluded: int = 0) -> bool:
        return False


class LangfuseExperimentExporter:
    """Optional, best-effort Langfuse experiment exporter.

    Lazily imports the langfuse SDK only when enabled without a custom transport.
    Applies strict allowlist redaction and swallows outages without affecting evaluation.
    """

    def __init__(self, *, enabled: bool = False, endpoint: str | None = None, transport=None):
        self.enabled = enabled
        self.endpoint = endpoint
        self.transport = transport
        self.dropped_count = 0
        self.sent_count = 0

    def _build_payload(self, run_id: str, metrics: BenchmarkMetrics, restricted_excluded: int) -> dict:
        return {
            "run_id": run_id,
            "bundle_digest": metrics.bundle_digest,
            "split": metrics.split.value,
            "mode": metrics.mode.value,
            "processing_version": metrics.processing_version,
            "total_examples": metrics.total_examples,
            "restricted_excluded": restricted_excluded,
            "precision": round(metrics.precision, 6),
            "recall": round(metrics.recall, 6),
            "exact_precision": round(metrics.exact_precision, 6),
            "exact_matches": metrics.exact_matches,
            "broader_matches": metrics.broader_matches,
            "abstention_rate": round(metrics.abstention_rate, 6),
            "subject_scores": {
                st.value: {
                    "examples": cm.examples,
                    "precision": round(cm.precision, 6),
                    "recall": round(cm.recall, 6),
                    "exact_precision": round(cm.exact_precision, 6),
                    "abstention_rate": round(cm.abstention_rate, 6),
                }
                for st, cm in metrics.by_subject.items()
            },
        }

    def export_summary(self, run_id: str, metrics: BenchmarkMetrics, *, restricted_excluded: int = 0) -> bool:
        if not self.enabled:
            return False
        raw = self._build_payload(run_id, metrics, restricted_excluded)
        redacted = redact_experiment_event(raw)
        if redacted is None:
            self.dropped_count += 1
            return False
        try:
            if self.transport is not None:
                self.transport(redacted)
            else:
                if not self.endpoint:
                    self.dropped_count += 1
                    return False
                import langfuse  # Lazy import so core starts cleanly without SDK

                client = langfuse.Langfuse(host=self.endpoint)
                client.score(name="benchmark_precision", value=redacted["precision"], trace_id=redacted["run_id"])
            self.sent_count += 1
            return True
        except Exception:
            self.dropped_count += 1
            return False
