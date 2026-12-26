from dataclasses import dataclass

from sg_cats.domains.privacy.classification import (
    LocalPrivacyDetector,
    ScreeningDecision,
    ScreeningSignals,
    classify_derivative_recheck,
    classify_screening,
)
from sg_cats.domains.privacy.policies import Clearance, Route
from sg_cats.domains.vision.model import MediaDecoder, SanitizedImage
from sg_cats.shared.records import Work


@dataclass(frozen=True)
class ScreeningResult:
    route: Route
    decision: ScreeningDecision
    payload: SanitizedImage | None
    clearance: Clearance | None


def _safe_inspect(detector: LocalPrivacyDetector, image: SanitizedImage, context_text: str) -> ScreeningSignals:
    try:
        return detector.inspect(image, context_text=context_text)
    except Exception:
        return ScreeningSignals(detector_failed=True)


def screen_image(
    work: Work,
    image: SanitizedImage,
    detector: LocalPrivacyDetector,
    decoder: MediaDecoder,
    *,
    context_text: str = "",
    destination: str = "gemini",
    purpose: str = "blind_observation",
    now: float = 0.0,
    ttl: float = 3600.0,
) -> ScreeningResult:
    signals = _safe_inspect(detector, image, context_text)
    decision = classify_screening(signals)

    if decision.route is Route.STANDARD and decision.privacy_clear:
        clearance = Clearance(
            work_key=work.key,
            destination=destination,
            purpose=purpose,
            payload_digest=image.digest,
            expires=now + ttl,
        )
        return ScreeningResult(Route.STANDARD, decision, image, clearance)

    if decision.route is Route.DERIVATIVE and decision.mask_regions:
        try:
            masked = decoder.mask_regions(image, decision.mask_regions)
        except Exception:
            fallback = ScreeningDecision(Route.LOCAL, "masking_failed", False)
            return ScreeningResult(Route.LOCAL, fallback, None, None)
        recheck_signals = _safe_inspect(detector, masked, context_text)
        recheck = classify_derivative_recheck(recheck_signals)
        if recheck.route is Route.DERIVATIVE and recheck.privacy_clear:
            clearance = Clearance(
                work_key=work.key,
                destination=destination,
                purpose=purpose,
                payload_digest=masked.digest,
                expires=now + ttl,
            )
            return ScreeningResult(Route.DERIVATIVE, recheck, masked, clearance)
        return ScreeningResult(recheck.route, recheck, None, None)

    return ScreeningResult(decision.route, decision, None, None)
