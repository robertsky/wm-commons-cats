ALLOWED_EXPERIMENT_KEYS = frozenset(
    {
        "run_id",
        "bundle_digest",
        "split",
        "mode",
        "processing_version",
        "total_examples",
        "restricted_excluded",
        "precision",
        "recall",
        "exact_precision",
        "exact_matches",
        "broader_matches",
        "abstention_rate",
        "subject_scores",
    }
)

FORBIDDEN_VALUE_MARKERS = ("File:", "https://", "http://", "Exif", "GPS", "Bearer ", "sk-")


def _is_safe_scalar(value: object) -> bool:
    if isinstance(value, (int, float, bool)):
        return True
    if isinstance(value, str):
        return not any(m in value for m in FORBIDDEN_VALUE_MARKERS)
    return False


def redact_experiment_event(event: dict) -> dict | None:
    """Apply strict allowlist redaction. Unknown fields are dropped; failures drop the event."""
    if not isinstance(event, dict):
        return None
    if event.get("restricted") is True:
        return None
    sanitized: dict = {}
    try:
        for key, value in event.items():
            if key not in ALLOWED_EXPERIMENT_KEYS:
                continue
            if key == "subject_scores":
                if not isinstance(value, dict):
                    return None
                clean_sub: dict[str, dict[str, float | int]] = {}
                for subject, scores in value.items():
                    if not isinstance(subject, str) or not isinstance(scores, dict):
                        return None
                    clean_sub[subject] = {
                        k: v
                        for k, v in scores.items()
                        if k in ("examples", "precision", "recall", "exact_precision", "abstention_rate")
                        and isinstance(v, (int, float))
                    }
                sanitized[key] = clean_sub
            else:
                if not _is_safe_scalar(value):
                    return None
                sanitized[key] = value
        if "run_id" not in sanitized or "bundle_digest" not in sanitized:
            return None
        return sanitized
    except Exception:
        return None
