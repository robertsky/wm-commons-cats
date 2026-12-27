from dataclasses import dataclass, replace
from hashlib import sha256
import json

from .model import AnalyserInput, BenchmarkExample, EvalMode, Split


@dataclass(frozen=True)
class ReferenceItem:
    reference_id: str
    source_example_id: str
    cluster_id: str
    copied_from_example_id: str | None = None
    is_derivative: bool = False


@dataclass(frozen=True)
class FrozenEvaluationBundle:
    bundle_id: str
    split_version: str
    examples: tuple[BenchmarkExample, ...]
    alias_table: dict[str, str]
    corrections: dict[str, tuple[str, ...]]
    reference_snapshot_id: str
    bundle_digest: str


def _cluster_bucket(cluster_id: str, seed: str) -> float:
    digest = sha256(f"{seed}:{cluster_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / float(1 << 64)


def assign_grouped_splits(
    examples: tuple[BenchmarkExample, ...] | list[BenchmarkExample],
    *,
    held_out_ratio: float = 0.2,
    seed: str = "split-v1",
) -> tuple[BenchmarkExample, ...]:
    """Assign DEVELOPMENT/HELD_OUT keeping every cluster_id strictly together."""
    if not (0.0 < held_out_ratio < 1.0):
        raise ValueError("held_out_ratio must be strictly between 0 and 1")
    cluster_splits: dict[str, Split] = {}
    for ex in examples:
        if ex.cluster_id not in cluster_splits:
            cluster_splits[ex.cluster_id] = (
                Split.HELD_OUT if _cluster_bucket(ex.cluster_id, seed) < held_out_ratio else Split.DEVELOPMENT
            )
    return tuple(replace(ex, split=cluster_splits[ex.cluster_id]) for ex in examples)


def freeze_bundle(
    bundle_id: str,
    split_version: str,
    examples: tuple[BenchmarkExample, ...] | list[BenchmarkExample],
    *,
    alias_table: dict[str, str] | None = None,
    corrections: dict[str, tuple[str, ...]] | None = None,
    reference_snapshot_id: str = "ref-snap-v1",
) -> FrozenEvaluationBundle:
    ex_tuple = tuple(examples)
    if any(ex.split is None for ex in ex_tuple):
        raise ValueError("All examples must be assigned to a split before freezing")
    # Verify no cluster spans both splits
    seen: dict[str, Split] = {}
    for ex in ex_tuple:
        prev = seen.get(ex.cluster_id)
        if prev is not None and prev is not ex.split:
            raise ValueError(f"Cluster {ex.cluster_id} spans both development and held-out splits")
        seen[ex.cluster_id] = ex.split

    aliases = dict(sorted((alias_table or {}).items()))
    corrs = {k: tuple(v) for k, v in sorted((corrections or {}).items())}
    canonical = {
        "bundle_id": bundle_id,
        "split_version": split_version,
        "reference_snapshot_id": reference_snapshot_id,
        "alias_table": aliases,
        "corrections": {k: list(v) for k, v in corrs.items()},
        "examples": [
            {
                "example_id": ex.example_id,
                "subject_type": ex.subject_type.value,
                "cluster_id": ex.cluster_id,
                "verified_subjects": list(ex.verified_subjects),
                "applicable_categories": list(ex.applicable_categories),
                "acceptable_alternatives": list(ex.acceptable_alternatives),
                "negative_examples": list(ex.negative_examples),
                "withhold_identification": ex.withhold_identification,
                "inherited_label_checked": ex.inherited_label_checked,
                "restricted": ex.restricted,
                "split": ex.split.value,
            }
            for ex in ex_tuple
        ],
    }
    digest = sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return FrozenEvaluationBundle(
        bundle_id=bundle_id,
        split_version=split_version,
        examples=ex_tuple,
        alias_table=aliases,
        corrections=corrs,
        reference_snapshot_id=reference_snapshot_id,
        bundle_digest=digest,
    )


def filter_retrieval_pool(
    references: tuple[ReferenceItem, ...] | list[ReferenceItem],
    bundle: FrozenEvaluationBundle,
) -> tuple[ReferenceItem, ...]:
    """Exclude held-out images, their derivatives, their clusters, and copied labels."""
    held_out_ids = {ex.example_id for ex in bundle.examples if ex.split is Split.HELD_OUT}
    held_out_clusters = {ex.cluster_id for ex in bundle.examples if ex.split is Split.HELD_OUT}
    return tuple(
        ref
        for ref in references
        if ref.source_example_id not in held_out_ids
        and ref.cluster_id not in held_out_clusters
        and ref.copied_from_example_id not in held_out_ids
    )


def build_analyser_input(example: BenchmarkExample, mode: EvalMode) -> AnalyserInput:
    """Hide existing categories during blind identification."""
    if mode is EvalMode.BLIND:
        return AnalyserInput(example_id=example.example_id, mode=EvalMode.BLIND, existing_categories=())
    return AnalyserInput(
        example_id=example.example_id,
        mode=EvalMode.ASSISTED,
        existing_categories=example.existing_categories,
    )
