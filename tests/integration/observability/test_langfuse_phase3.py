from sg_cats.adapters.outbound.langfuse.exporter import LangfuseExperimentExporter
from sg_cats.application.observability.redaction import redact_experiment_event
from sg_cats.application.run_benchmark import run_benchmark
from sg_cats.domains.evaluation.model import BenchmarkExample, EvalMode, Prediction, Split, SubjectType
from sg_cats.domains.evaluation.splits import freeze_bundle


class _StaticAnalyser:
    def analyse(self, item):
        return Prediction(item.example_id, ("Category:Merlion",), False, "Merlion", item.mode, "v1")


def test_redaction_allowlist_and_forbidden_markers():
    clean = redact_experiment_event({
        "run_id": "run_12345",
        "bundle_digest": "abc123",
        "precision": 0.95,
        "unknown_field": "should be dropped",
        "raw_prompt": "secret prompt",
    })
    assert clean == {"run_id": "run_12345", "bundle_digest": "abc123", "precision": 0.95}

    # Restricted events and forbidden markers are dropped completely
    assert redact_experiment_event({"run_id": "run_1", "bundle_digest": "a", "restricted": True}) is None
    assert redact_experiment_event({"run_id": "File:Secret.jpg", "bundle_digest": "a"}) is None
    assert redact_experiment_event({"run_id": "run_1", "bundle_digest": "https://leak.invalid"}) is None


def test_langfuse_exporter_excludes_restricted_and_survives_outages():
    examples = [
        BenchmarkExample("ex_pub", SubjectType.LANDMARKS, "c1", ("Merlion",), ("Category:Merlion",), restricted=False, split=Split.HELD_OUT),
        BenchmarkExample("ex_priv", SubjectType.UNKNOWN_SUBJECTS, "c2", (), (), withhold_identification=True, restricted=True, split=Split.HELD_OUT),
    ]
    bundle = freeze_bundle("lf", "v1", examples)
    captured = []

    exporter = LangfuseExperimentExporter(enabled=True, transport=captured.append)
    run_id, metrics = run_benchmark(bundle, _StaticAnalyser(), split=Split.HELD_OUT, mode=EvalMode.BLIND, exporter=exporter)
    assert run_id.startswith("run_")
    assert metrics.total_examples == 2  # Local metrics include all held-out examples
    assert exporter.sent_count == 1 and exporter.dropped_count == 0
    assert captured[0]["total_examples"] == 1  # Restricted example excluded from remote export
    assert captured[0]["restricted_excluded"] == 1
    assert "ex_priv" not in str(captured[0])

    # Simulated exporter outage does not break evaluation or alter metrics
    def failing_transport(_):
        raise ConnectionError("Langfuse unreachable")

    outage_exporter = LangfuseExperimentExporter(enabled=True, transport=failing_transport)
    run_id2, metrics2 = run_benchmark(bundle, _StaticAnalyser(), split=Split.HELD_OUT, mode=EvalMode.BLIND, exporter=outage_exporter)
    assert run_id2 == run_id
    assert metrics2.precision == metrics.precision
    assert outage_exporter.dropped_count == 1 and outage_exporter.sent_count == 0
