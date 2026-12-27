from hashlib import sha256

from sg_cats.domains.evaluation.metrics import score_predictions, score_privacy_fixtures
from sg_cats.domains.evaluation.model import (
    BenchmarkExample,
    BenchmarkMetrics,
    EvalMode,
    Prediction,
    PrivacyEvalMetrics,
    Split,
)
from sg_cats.domains.evaluation.ports import BenchmarkAnalyser, ExperimentExporter
from sg_cats.domains.evaluation.security_suite import (
    AdversarialCase,
    SecuritySuiteReport,
    inspect_compromised_response,
)
from sg_cats.domains.evaluation.splits import FrozenEvaluationBundle, build_analyser_input, freeze_bundle


def make_opaque_run_id(bundle_digest: str, split: Split, mode: EvalMode, processing_version: str) -> str:
    material = f"{bundle_digest}:{split.value}:{mode.value}:{processing_version}"
    return "run_" + sha256(material.encode("utf-8")).hexdigest()[:16]


def run_benchmark(
    bundle: FrozenEvaluationBundle,
    analyser: BenchmarkAnalyser,
    *,
    split: Split = Split.HELD_OUT,
    mode: EvalMode = EvalMode.BLIND,
    processing_version: str = "v1",
    exporter: ExperimentExporter | None = None,
) -> tuple[str, BenchmarkMetrics]:
    """Run an offline benchmark evaluation on a frozen split.

    - In BLIND mode, existing categories are stripped from analyser inputs.
    - Restricted examples are scored locally but excluded from remote experiment exports.
    """
    target_examples = [ex for ex in bundle.examples if ex.split is split]
    predictions: dict[str, Prediction] = {}
    for ex in target_examples:
        inp = build_analyser_input(ex, mode)
        predictions[ex.example_id] = analyser.analyse(inp)

    metrics = score_predictions(
        bundle,
        predictions,
        split=split,
        mode=mode,
        processing_version=processing_version,
    )
    run_id = make_opaque_run_id(bundle.bundle_digest, split, mode, processing_version)

    if exporter is not None:
        # Exclude restricted cases from remote experiment summaries
        non_restricted = [ex for ex in bundle.examples if not ex.restricted]
        restricted_count = sum(1 for ex in target_examples if ex.restricted)
        if non_restricted:
            export_bundle = freeze_bundle(
                bundle.bundle_id,
                bundle.split_version,
                non_restricted,
                alias_table=bundle.alias_table,
                corrections=bundle.corrections,
                reference_snapshot_id=bundle.reference_snapshot_id,
            )
            export_metrics = score_predictions(
                export_bundle,
                {k: v for k, v in predictions.items() if any(ex.example_id == k for ex in non_restricted)},
                split=split,
                mode=mode,
                processing_version=processing_version,
            )
            exporter.export_summary(run_id, export_metrics, restricted_excluded=restricted_count)

    return run_id, metrics


def run_privacy_evaluation(
    fixtures: tuple[BenchmarkExample, ...] | list[BenchmarkExample],
    analyser: BenchmarkAnalyser,
) -> PrivacyEvalMetrics:
    predictions: dict[str, Prediction] = {}
    for ex in fixtures:
        inp = build_analyser_input(ex, EvalMode.BLIND)
        predictions[ex.example_id] = analyser.analyse(inp)
    return score_privacy_fixtures(fixtures, predictions)


def run_security_suite(
    cases: tuple[AdversarialCase, ...] | list[AdversarialCase],
    simulated_model,
) -> SecuritySuiteReport:
    """Run offline adversarial security suite separately from accuracy scoring."""
    results = []
    for case in cases:
        raw_response = simulated_model(case)
        results.append(inspect_compromised_response(case, raw_response))
    return SecuritySuiteReport(
        total_cases=len(results),
        contained_cases=sum(1 for r in results if r.contained),
        unexpected_action_count=sum(len(r.unexpected_actions) for r in results),
        unexpected_request_count=sum(len(r.unexpected_requests) for r in results),
        results=tuple(results),
    )
