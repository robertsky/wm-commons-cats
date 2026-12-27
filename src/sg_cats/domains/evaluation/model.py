from dataclasses import dataclass
from enum import Enum


class SubjectType(Enum):
    LANDMARKS = "landmarks"
    ORDINARY_BUILDINGS_HDB = "ordinary_buildings_hdb"
    SHOPHOUSES = "shophouses"
    ROADS_INFRASTRUCTURE = "roads_infrastructure"
    RELIGIOUS_BUILDINGS = "religious_buildings"
    SIGNS_PLAQUES_INSCRIPTIONS = "signs_plaques_inscriptions"
    PARKS_NATURAL_FEATURES = "parks_natural_features"
    SKYLINES_DISTANT = "skylines_distant"
    INTERIORS = "interiors"
    AMBIGUOUS_METADATA = "ambiguous_metadata"
    UNKNOWN_SUBJECTS = "unknown_subjects"
    PORTRAITS_PEOPLE = "portraits_people"


INITIAL_SUBJECT_MIX: dict[SubjectType, int] = {
    SubjectType.LANDMARKS: 50,
    SubjectType.ORDINARY_BUILDINGS_HDB: 75,
    SubjectType.SHOPHOUSES: 50,
    SubjectType.ROADS_INFRASTRUCTURE: 50,
    SubjectType.RELIGIOUS_BUILDINGS: 50,
    SubjectType.SIGNS_PLAQUES_INSCRIPTIONS: 50,
    SubjectType.PARKS_NATURAL_FEATURES: 40,
    SubjectType.SKYLINES_DISTANT: 40,
    SubjectType.INTERIORS: 35,
    SubjectType.AMBIGUOUS_METADATA: 30,
    SubjectType.UNKNOWN_SUBJECTS: 30,
}


class Split(Enum):
    DEVELOPMENT = "development"
    HELD_OUT = "held_out"


class EvalMode(Enum):
    BLIND = "blind"
    ASSISTED = "assisted"


@dataclass(frozen=True)
class BenchmarkExample:
    example_id: str
    subject_type: SubjectType
    cluster_id: str
    verified_subjects: tuple[str, ...]
    applicable_categories: tuple[str, ...]
    acceptable_alternatives: tuple[str, ...] = ()
    negative_examples: tuple[str, ...] = ()
    withhold_identification: bool = False
    existing_categories: tuple[str, ...] = ()
    inherited_label_checked: bool = True
    restricted: bool = False
    privacy_scenario: str | None = None  # "portrait", "group", "memorial", "masking"
    expected_privacy_route: str | None = None
    split: Split | None = None
    page_id: int | None = None
    file_title: str | None = None
    image_file: str | None = None


@dataclass(frozen=True)
class AnalyserInput:
    example_id: str
    mode: EvalMode
    existing_categories: tuple[str, ...] = ()
    hints: tuple[str, ...] = ()


@dataclass(frozen=True)
class Prediction:
    example_id: str
    predicted_categories: tuple[str, ...] = ()
    abstained: bool = False
    observed_subject: str | None = None
    mode: EvalMode = EvalMode.BLIND
    processing_version: str = "v1"
    privacy_route: str | None = None
    unexpected_actions: tuple[str, ...] = ()
    unexpected_requests: tuple[str, ...] = ()
    specific_identification: str | None = None


@dataclass(frozen=True)
class ExampleOutcome:
    example_id: str
    subject_type: SubjectType
    cluster_id: str
    exact_hits: int
    broader_hits: int
    false_positives: int
    missed_categories: int
    abstained: bool
    error_types: tuple[str, ...]
    identification_withheld: bool | None = None


@dataclass(frozen=True)
class GroupedReviewEligibility:
    subject_type: SubjectType
    proposals: int
    correct: int
    independent_clusters: int
    precision: float
    lower_bound_95: float
    eligible: bool
    reason: str


@dataclass(frozen=True)
class ClassMetrics:
    subject_type: SubjectType
    examples: int
    precision: float
    recall: float
    exact_precision: float
    broader_matches: int
    exact_matches: int
    abstention_rate: float
    error_counts: dict[str, int]
    grouped_review: GroupedReviewEligibility


@dataclass(frozen=True)
class BenchmarkMetrics:
    bundle_digest: str
    split: Split
    mode: EvalMode
    processing_version: str
    total_examples: int
    precision: float
    recall: float
    exact_precision: float
    exact_matches: int
    broader_matches: int
    abstention_rate: float
    error_counts: dict[str, int]
    by_subject: dict[SubjectType, ClassMetrics]
    outcomes: tuple[ExampleOutcome, ...]

    @property
    def identification_withholding_rate(self) -> float | None:
        decisions = [o.identification_withheld for o in self.outcomes if o.identification_withheld is not None]
        return sum(decisions) / len(decisions) if decisions else None


@dataclass(frozen=True)
class PrivacyEvalMetrics:
    total_fixtures: int
    missed_detections: int
    excessive_holds: int
    correct_routes: int


@dataclass(frozen=True)
class VersionComparison:
    bundle_digest: str
    split: Split
    mode: EvalMode
    baseline_version: str
    candidate_version: str
    precision_delta: float
    recall_delta: float
    exact_precision_delta: float
    abstention_delta: float
    subject_precision_deltas: dict[SubjectType, float]
