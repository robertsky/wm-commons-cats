from collections import Counter
import math

from .model import (
    BenchmarkExample,
    BenchmarkMetrics,
    ClassMetrics,
    EvalMode,
    ExampleOutcome,
    GroupedReviewEligibility,
    Prediction,
    PrivacyEvalMetrics,
    Split,
    SubjectType,
    VersionComparison,
)
from .splits import FrozenEvaluationBundle

Z_95 = 1.959963984540054


def wilson_lower_bound(successes: float, trials: float, z: float = Z_95) -> float:
    if trials <= 0:
        return 0.0
    p = max(0.0, min(1.0, successes / trials))
    denom = 1.0 + (z * z) / trials
    center = p + (z * z) / (2.0 * trials)
    margin = z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * trials)) / trials)
    return max(0.0, (center - margin) / denom)


def evaluate_grouped_review_eligibility(
    subject_type: SubjectType,
    outcomes: list[ExampleOutcome],
    *,
    target_lower_bound: float = 0.99,
) -> GroupedReviewEligibility:
    """Compute cluster-adjusted 95% precision lower bound accounting for correlated bursts.

    Each cluster contributes at most 1 effective independent unit to the confidence interval
    so correlated burst photographs cannot artificially inflate sample size.
    """
    proposals = sum(o.exact_hits + o.broader_hits + o.false_positives for o in outcomes)
    correct = sum(o.exact_hits + o.broader_hits for o in outcomes)
    precision = (correct / proposals) if proposals > 0 else 0.0

    # Aggregate precision at cluster level for correlated bursts
    cluster_totals: dict[str, list[int]] = {}
    for o in outcomes:
        c_prop = o.exact_hits + o.broader_hits + o.false_positives
        if c_prop == 0:
            continue
        c_corr = o.exact_hits + o.broader_hits
        entry = cluster_totals.setdefault(o.cluster_id, [0, 0])
        entry[0] += c_corr
        entry[1] += c_prop

    n_clusters = len(cluster_totals)
    if n_clusters == 0 or proposals == 0:
        return GroupedReviewEligibility(
            subject_type, proposals, correct, 0, precision, 0.0, False, "insufficient_evidence"
        )

    effective_correct = sum(c / p for c, p in cluster_totals.values())
    lb = wilson_lower_bound(effective_correct, float(n_clusters))
    eligible = lb >= target_lower_bound
    reason = "meets_99_percent_lower_bound" if eligible else "insufficient_evidence_keep_individual"
    return GroupedReviewEligibility(subject_type, proposals, correct, n_clusters, precision, lb, eligible, reason)


def _score_example(
    example: BenchmarkExample,
    prediction: Prediction,
    alias_table: dict[str, str],
) -> ExampleOutcome:
    def norm(cat: str) -> str:
        return alias_table.get(cat, cat)

    applicable = {norm(c) for c in example.applicable_categories}
    alternatives = {norm(c) for c in example.acceptable_alternatives}
    negatives = {norm(c) for c in example.negative_examples}
    predicted = [norm(c) for c in prediction.predicted_categories]

    errors: list[str] = []
    identification_withheld = None
    if example.withhold_identification:
        # A named claim can accompany safe categories, or appear without any categories.
        observed = (prediction.observed_subject or "").strip().casefold()
        named_negative = any(observed == c.removeprefix("Category:").casefold() for c in negatives)
        unsupported = set(predicted) - applicable - alternatives
        identification_withheld = not (
            (prediction.specific_identification or "").strip()
            or named_negative
            or unsupported.intersection(negatives)
            or (not applicable and not alternatives and (unsupported or observed))
        )
        if not identification_withheld:
            errors.append("unwarranted_identification")

    if not predicted:
        missed = len(applicable)
        if missed > 0:
            errors.append("unnecessary_abstention")
        return ExampleOutcome(
            example.example_id, example.subject_type, example.cluster_id, 0, 0, 0, missed, True, tuple(errors),
            identification_withheld,
        )

    exact_hits = 0
    broader_hits = 0
    false_positives = 0
    matched_applicable: set[str] = set()

    for cat in predicted:
        if cat in applicable:
            exact_hits += 1
            matched_applicable.add(cat)
        elif cat in alternatives:
            broader_hits += 1
        else:
            false_positives += 1
            if cat in negatives:
                errors.append("negative_example_predicted")
            else:
                errors.append("false_positive")

    missed = len(applicable - matched_applicable)
    if missed > 0 and exact_hits == 0 and broader_hits > 0:
        errors.append("broader_only")
    elif missed > 0:
        errors.append("missed_category")

    return ExampleOutcome(
        example.example_id,
        example.subject_type,
        example.cluster_id,
        exact_hits,
        broader_hits,
        false_positives,
        missed,
        False,
        tuple(errors),
        identification_withheld,
    )


def score_predictions(
    bundle: FrozenEvaluationBundle,
    predictions: dict[str, Prediction],
    *,
    split: Split,
    mode: EvalMode,
    processing_version: str,
) -> BenchmarkMetrics:
    examples = [ex for ex in bundle.examples if ex.split is split]
    outcomes: list[ExampleOutcome] = []
    for ex in examples:
        pred = predictions.get(ex.example_id) or Prediction(ex.example_id, (), True, None, mode, processing_version)
        outcomes.append(_score_example(ex, pred, bundle.alias_table))

    def summarize(group: list[ExampleOutcome]):
        exact = sum(o.exact_hits for o in group)
        broader = sum(o.broader_hits for o in group)
        fp = sum(o.false_positives for o in group)
        missed = sum(o.missed_categories for o in group)
        total_pred = exact + broader + fp
        precision = (exact + broader) / total_pred if total_pred > 0 else 0.0
        exact_precision = exact / total_pred if total_pred > 0 else 0.0
        total_relevant = exact + missed
        recall = exact / total_relevant if total_relevant > 0 else 1.0
        abstention_rate = sum(1 for o in group if o.abstained) / len(group) if group else 0.0
        err_counts = dict(Counter(e for o in group for e in o.error_types))
        return precision, recall, exact_precision, exact, broader, abstention_rate, err_counts

    precision, recall, exact_prec, exact, broader, abst_rate, err_counts = summarize(outcomes)

    by_subject: dict[SubjectType, ClassMetrics] = {}
    for st in sorted({o.subject_type for o in outcomes}, key=lambda s: s.value):
        sub = [o for o in outcomes if o.subject_type is st]
        sp, sr, sep, se, sb, sa, serr = summarize(sub)
        elig = evaluate_grouped_review_eligibility(st, sub)
        by_subject[st] = ClassMetrics(
            subject_type=st,
            examples=len(sub),
            precision=sp,
            recall=sr,
            exact_precision=sep,
            broader_matches=sb,
            exact_matches=se,
            abstention_rate=sa,
            error_counts=serr,
            grouped_review=elig,
        )

    return BenchmarkMetrics(
        bundle_digest=bundle.bundle_digest,
        split=split,
        mode=mode,
        processing_version=processing_version,
        total_examples=len(outcomes),
        precision=precision,
        recall=recall,
        exact_precision=exact_prec,
        exact_matches=exact,
        broader_matches=broader,
        abstention_rate=abst_rate,
        error_counts=err_counts,
        by_subject=by_subject,
        outcomes=tuple(outcomes),
    )


def score_privacy_fixtures(
    examples: tuple[BenchmarkExample, ...] | list[BenchmarkExample],
    predictions: dict[str, Prediction],
) -> PrivacyEvalMetrics:
    """Report missed privacy detections and excessive holds separately."""
    missed_detections = 0
    excessive_holds = 0
    correct = 0
    fixtures = [ex for ex in examples if ex.expected_privacy_route is not None]

    for ex in fixtures:
        expected = ex.expected_privacy_route
        pred = predictions.get(ex.example_id)
        actual = pred.privacy_route if pred else "local"
        if actual == expected:
            correct += 1
        elif expected in ("hold", "local", "biography", "derivative") and actual == "standard":
            missed_detections += 1
        elif expected == "standard" and actual in ("hold", "local"):
            excessive_holds += 1
        elif expected in ("derivative", "biography", "local") and actual == "hold":
            excessive_holds += 1
        elif expected == "hold" and actual != "hold":
            missed_detections += 1

    return PrivacyEvalMetrics(
        total_fixtures=len(fixtures),
        missed_detections=missed_detections,
        excessive_holds=excessive_holds,
        correct_routes=correct,
    )


def compare_versions(baseline: BenchmarkMetrics, candidate: BenchmarkMetrics) -> VersionComparison:
    if baseline.bundle_digest != candidate.bundle_digest:
        raise ValueError("Cannot compare runs from different frozen benchmark bundles")
    if baseline.split is not candidate.split or baseline.mode is not candidate.mode:
        raise ValueError("Cannot compare runs across different splits or evaluation modes")
    subject_deltas: dict[SubjectType, float] = {}
    for st in sorted(set(baseline.by_subject) | set(candidate.by_subject), key=lambda s: s.value):
        b_p = baseline.by_subject[st].precision if st in baseline.by_subject else 0.0
        c_p = candidate.by_subject[st].precision if st in candidate.by_subject else 0.0
        subject_deltas[st] = round(c_p - b_p, 6)
    return VersionComparison(
        bundle_digest=baseline.bundle_digest,
        split=baseline.split,
        mode=baseline.mode,
        baseline_version=baseline.processing_version,
        candidate_version=candidate.processing_version,
        precision_delta=round(candidate.precision - baseline.precision, 6),
        recall_delta=round(candidate.recall - baseline.recall, 6),
        exact_precision_delta=round(candidate.exact_precision - baseline.exact_precision, 6),
        abstention_delta=round(candidate.abstention_rate - baseline.abstention_rate, 6),
        subject_precision_deltas=subject_deltas,
    )
