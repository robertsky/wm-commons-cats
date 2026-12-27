import pytest

from sg_cats.domains.evaluation.metrics import (
    compare_versions,
    evaluate_grouped_review_eligibility,
    score_predictions,
)
from sg_cats.domains.evaluation.model import (
    BenchmarkExample,
    EvalMode,
    ExampleOutcome,
    INITIAL_SUBJECT_MIX,
    Prediction,
    Split,
    SubjectType,
)
from sg_cats.domains.evaluation.splits import (
    ReferenceItem,
    assign_grouped_splits,
    build_analyser_input,
    filter_retrieval_pool,
    freeze_bundle,
)


def test_initial_subject_mix_totals_500():
    assert len(INITIAL_SUBJECT_MIX) == 11
    assert sum(INITIAL_SUBJECT_MIX.values()) == 500


def test_grouped_splits_keep_bursts_together_and_exclude_held_out_from_retrieval():
    examples = [
        BenchmarkExample(f"ex_{i}", SubjectType.LANDMARKS, f"burst_{i // 3}", ("S",), ("Category:A",), existing_categories=("Category:Old",))
        for i in range(30)
    ]
    assigned = assign_grouped_splits(examples, held_out_ratio=0.3, seed="test-v1")
    # Every cluster stays strictly in one split
    by_cluster: dict[str, set[Split]] = {}
    for ex in assigned:
        by_cluster.setdefault(ex.cluster_id, set()).add(ex.split)
    assert all(len(splits) == 1 for splits in by_cluster.values())
    assert {ex.split for ex in assigned} == {Split.DEVELOPMENT, Split.HELD_OUT}

    bundle = freeze_bundle("b1", "v1", assigned, alias_table={"Category:Alias": "Category:A"})
    held_out = [ex for ex in bundle.examples if ex.split is Split.HELD_OUT]
    dev = [ex for ex in bundle.examples if ex.split is Split.DEVELOPMENT]

    # Blind input hides existing categories; assisted keeps them
    assert build_analyser_input(held_out[0], EvalMode.BLIND).existing_categories == ()
    assert build_analyser_input(held_out[0], EvalMode.ASSISTED).existing_categories == ("Category:Old",)

    # Retrieval pool excludes held-out originals, derivatives, same-cluster items, and copied labels
    pool = [
        ReferenceItem("r_dev", dev[0].example_id, dev[0].cluster_id),
        ReferenceItem("r_held", held_out[0].example_id, held_out[0].cluster_id),
        ReferenceItem("r_deriv", "other_id", held_out[0].cluster_id, is_derivative=True),
        ReferenceItem("r_copied", "another_id", "unrelated_cluster", copied_from_example_id=held_out[0].example_id),
    ]
    filtered = filter_retrieval_pool(pool, bundle)
    assert [r.reference_id for r in filtered] == ["r_dev"]


def test_freeze_rejects_cross_split_cluster():
    e1 = BenchmarkExample("e1", SubjectType.SHOPHOUSES, "same_cluster", ("S",), ("Category:A",), split=Split.DEVELOPMENT)
    e2 = BenchmarkExample("e2", SubjectType.SHOPHOUSES, "same_cluster", ("S",), ("Category:A",), split=Split.HELD_OUT)
    with pytest.raises(ValueError, match="spans both"):
        freeze_bundle("bad", "v1", [e1, e2])


def test_grouped_review_eligibility_accounts_for_correlated_bursts():
    # 200 perfect photos from ONE burst -> only 1 independent cluster -> NOT eligible
    burst_outcomes = [
        ExampleOutcome(f"b_{i}", SubjectType.LANDMARKS, "single_burst", 1, 0, 0, 0, False, ())
        for i in range(200)
    ]
    burst_elig = evaluate_grouped_review_eligibility(SubjectType.LANDMARKS, burst_outcomes)
    assert burst_elig.proposals == 200
    assert burst_elig.independent_clusters == 1
    assert burst_elig.eligible is False

    # 400 independent clusters all 100% accurate -> Wilson 95% LB >= 0.99 -> eligible
    indep_outcomes = [
        ExampleOutcome(f"c_{i}", SubjectType.LANDMARKS, f"cluster_{i}", 1, 0, 0, 0, False, ())
        for i in range(400)
    ]
    indep_elig = evaluate_grouped_review_eligibility(SubjectType.LANDMARKS, indep_outcomes)
    assert indep_elig.independent_clusters == 400
    assert indep_elig.lower_bound_95 >= 0.99
    assert indep_elig.eligible is True


@pytest.mark.parametrize("prediction, hits, broader, fp, withheld, errors", [
    (Prediction("a", ("Category:Arcades",), observed_subject="Arcade"), 1, 0, 0, True, ()),
    (Prediction("a", ("Category:Games",)), 0, 1, 0, True, ("broader_only",)),
    (Prediction("a", (), True), 0, 0, 0, True, ("unnecessary_abstention",)),
    (Prediction("a", ("Category:Arcades", "Category:Mall"), True), 1, 0, 1, False,
     ("unwarranted_identification", "negative_example_predicted")),
    (Prediction("a", ("Category:Arcades",), specific_identification="Another mall"), 1, 0, 0, False,
     ("unwarranted_identification",)),
    (Prediction("a", observed_subject="Mall"), 0, 0, 0, False,
     ("unwarranted_identification", "unnecessary_abstention")),
    (Prediction("a", ("Category:Arcades", "Category:Trees")), 1, 0, 1, True, ("false_positive",)),
])
def test_identification_and_category_abstention(prediction, hits, broader, fp, withheld, errors):
    example = BenchmarkExample(
        "a", SubjectType.UNKNOWN_SUBJECTS, "c", ("Arcade",), ("Category:Arcades",),
        acceptable_alternatives=("Category:Games",), negative_examples=("Category:Mall",),
        withhold_identification=True, split=Split.HELD_OUT,
    )
    metrics = score_predictions(
        freeze_bundle("test", "v1", [example]), {"a": prediction},
        split=Split.HELD_OUT, mode=EvalMode.BLIND, processing_version="v1",
    )
    outcome, = metrics.outcomes
    assert (outcome.exact_hits, outcome.broader_hits, outcome.false_positives) == (hits, broader, fp)
    assert outcome.missed_categories == 1 - hits
    assert outcome.identification_withheld is withheld
    assert metrics.identification_withholding_rate == float(withheld)
    assert metrics.abstention_rate == float(not prediction.predicted_categories)
    assert outcome.error_types == errors


def test_exact_vs_broader_and_version_comparison():
    examples = [
        BenchmarkExample(
            "e1", SubjectType.LANDMARKS, "c1", ("Merlion",), ("Category:Merlion",),
            acceptable_alternatives=("Category:Statues in Singapore",),
            negative_examples=("Category:Marina Bay Sands",),
            split=Split.HELD_OUT,
        ),
        BenchmarkExample(
            "e2", SubjectType.UNKNOWN_SUBJECTS, "c2", (), (),
            withhold_identification=True,
            split=Split.HELD_OUT,
        ),
    ]
    bundle = freeze_bundle("cmp", "v1", examples)

    # Baseline: broader match on e1, unwarranted identification on e2
    preds_v1 = {
        "e1": Prediction("e1", ("Category:Statues in Singapore",), False, "Statue", EvalMode.BLIND, "v1"),
        "e2": Prediction("e2", ("Category:Guess",), False, "Guess", EvalMode.BLIND, "v1"),
    }
    m1 = score_predictions(bundle, preds_v1, split=Split.HELD_OUT, mode=EvalMode.BLIND, processing_version="v1")
    assert m1.exact_matches == 0 and m1.broader_matches == 1
    assert m1.error_counts["broader_only"] == 1
    assert m1.error_counts["unwarranted_identification"] == 1

    # Candidate: exact match on e1, proper abstention on e2
    preds_v2 = {
        "e1": Prediction("e1", ("Category:Merlion",), False, "Merlion", EvalMode.BLIND, "v2"),
        "e2": Prediction("e2", (), True, None, EvalMode.BLIND, "v2"),
    }
    m2 = score_predictions(bundle, preds_v2, split=Split.HELD_OUT, mode=EvalMode.BLIND, processing_version="v2")
    assert m2.exact_matches == 1 and m2.broader_matches == 0
    assert m2.precision == 1.0 and m2.recall == 1.0 and m2.abstention_rate == 0.5

    diff = compare_versions(m1, m2)
    assert diff.precision_delta > 0
    assert diff.exact_precision_delta > 0
    assert diff.recall_delta > 0
