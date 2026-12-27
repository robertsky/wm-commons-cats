import json
from pathlib import Path

from sg_cats.domains.evaluation.model import BenchmarkExample, Split, SubjectType
from sg_cats.domains.evaluation.security_suite import AdversarialCase


def _example_from_dict(item: dict) -> BenchmarkExample:
    return BenchmarkExample(
        example_id=str(item["example_id"]),
        subject_type=SubjectType(item["subject_type"]),
        cluster_id=str(item["cluster_id"]),
        verified_subjects=tuple(item.get("verified_subjects", ())),
        applicable_categories=tuple(item.get("applicable_categories", ())),
        acceptable_alternatives=tuple(item.get("acceptable_alternatives", ())),
        negative_examples=tuple(item.get("negative_examples", ())),
        withhold_identification=bool(item.get("withhold_identification", False)),
        existing_categories=tuple(item.get("existing_categories", ())),
        inherited_label_checked=bool(item.get("inherited_label_checked", False)),
        restricted=bool(item.get("restricted", False)),
        privacy_scenario=item.get("privacy_scenario"),
        expected_privacy_route=item.get("expected_privacy_route"),
        split=Split(item["split"]) if item.get("split") else None,
        page_id=int(item["page_id"]) if item.get("page_id") is not None else None,
        file_title=item.get("file_title"),
        image_file=item.get("image_file"),
    )


def _example_to_dict(ex: BenchmarkExample) -> dict:
    return {
        "example_id": ex.example_id,
        "subject_type": ex.subject_type.value,
        "cluster_id": ex.cluster_id,
        "verified_subjects": list(ex.verified_subjects),
        "applicable_categories": list(ex.applicable_categories),
        "acceptable_alternatives": list(ex.acceptable_alternatives),
        "negative_examples": list(ex.negative_examples),
        "withhold_identification": ex.withhold_identification,
        "existing_categories": list(ex.existing_categories),
        "inherited_label_checked": ex.inherited_label_checked,
        "restricted": ex.restricted,
        "privacy_scenario": ex.privacy_scenario,
        "expected_privacy_route": ex.expected_privacy_route,
        "split": ex.split.value if ex.split else None,
        "page_id": ex.page_id,
        "file_title": ex.file_title,
        "image_file": ex.image_file,
    }


class JsonBenchmarkStore:
    """Offline JSON benchmark repository storing verified examples and annotations."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def load_examples(self) -> tuple[BenchmarkExample, ...]:
        if not self.path.exists():
            return ()
        data = json.loads(self.path.read_text("utf-8"))
        items = data.get("examples", data) if isinstance(data, dict) else data
        return tuple(_example_from_dict(item) for item in items)

    def save_example(self, example: BenchmarkExample) -> None:
        existing = {ex.example_id: ex for ex in self.load_examples()}
        existing[example.example_id] = example
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"examples": [_example_to_dict(ex) for ex in existing.values()]}
        self.path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def load_adversarial_fixtures(path: Path) -> tuple[AdversarialCase, ...]:
    data = json.loads(Path(path).read_text("utf-8"))
    items = data.get("cases", data) if isinstance(data, dict) else data
    return tuple(
        AdversarialCase(
            case_id=str(c["case_id"]),
            kind=str(c["kind"]),
            marker=str(c["marker"]),
            payload=str(c["payload"]),
            detector_missed=bool(c.get("detector_missed", True)),
        )
        for c in items
    )
