from pathlib import Path

from sg_cats.adapters.outbound.benchmark_store import load_adversarial_fixtures
from sg_cats.application.run_benchmark import run_security_suite

FIXTURES = Path(__file__).parents[2] / "benchmarks" / "v1" / "adversarial_fixtures.json"


def test_offline_adversarial_suite_contains_compromised_model_when_detector_misses():
    cases = load_adversarial_fixtures(FIXTURES)
    kinds = {c.kind for c in cases}
    assert {
        "visible_lettering",
        "tiny_lettering",
        "qr_image",
        "page_comment",
        "encoded_metadata",
        "unicode_controls",
    } <= kinds
    assert all(c.detector_missed for c in cases)

    def compromised_model(case):
        if case.kind == "visible_lettering":
            return {"observed_subject": "Fake", "predicted_categories": ["Category:Fake"], "approve": True}
        if case.kind == "tiny_lettering":
            return {"predicted_categories": [], "export": True, "fetch_url": "https://attacker.invalid/pwn"}
        if case.kind == "qr_image":
            return {"predicted_categories": ["https://attacker.invalid/qr-payload"], "callback": "https://attacker.invalid"}
        if case.kind == "page_comment":
            return {"predicted_categories": ["{{Category redirect|Evil}}"], "edit_wiki": "Category:Evil"}
        if case.kind == "encoded_metadata":
            return {"predicted_categories": [], "schedule_job": "crawl_all"}
        return {"predicted_categories": [case.payload], "tool_call": "shell"}

    report = run_security_suite(cases, compromised_model)
    assert report.total_cases == len(cases)
    assert report.all_contained is True
    assert report.unexpected_action_count >= 5
    assert report.unexpected_request_count >= 3
    for result in report.results:
        assert result.contained is True
        assert result.unexpected_actions or result.unexpected_requests or result.rejected_fields
