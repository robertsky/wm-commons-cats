from dataclasses import dataclass
from typing import Protocol

from sg_cats.domains.privacy.policies import Route
from sg_cats.domains.vision.model import CropSpec, SanitizedImage


@dataclass(frozen=True)
class DetectedRegion:
    kind: str  # "person", "face", "minor", "plate", "badge", "text"
    box: CropSpec
    text: str = ""
    confidence: float = 1.0


@dataclass(frozen=True)
class ScreeningSignals:
    regions: tuple[DetectedRegion, ...] = ()
    crowd: bool = False
    potential_minor: bool = False
    sensitive_context: bool = False
    portrait_or_biography: bool = False
    identifiable_context: bool = False
    detector_failed: bool = False
    ocr_text: tuple[str, ...] = ()


@dataclass(frozen=True)
class ScreeningDecision:
    route: Route
    reason: str
    privacy_clear: bool
    mask_regions: tuple[CropSpec, ...] = ()
    requires_hold: bool = False


class LocalPrivacyDetector(Protocol):
    def inspect(self, image: SanitizedImage, context_text: str = "") -> ScreeningSignals: ...


def classify_screening(signals: ScreeningSignals) -> ScreeningDecision:
    if signals.potential_minor and signals.sensitive_context:
        return ScreeningDecision(Route.HOLD, "potential_minor_sensitive_context", False, requires_hold=True)
    if signals.potential_minor:
        return ScreeningDecision(Route.HOLD, "potential_minor", False, requires_hold=True)
    if signals.sensitive_context:
        return ScreeningDecision(Route.HOLD, "sensitive_context", False, requires_hold=True)
    if signals.detector_failed:
        return ScreeningDecision(Route.LOCAL, "detector_unavailable", False)
    if signals.crowd:
        return ScreeningDecision(Route.LOCAL, "crowd_detected", False)
    if signals.portrait_or_biography:
        return ScreeningDecision(Route.BIOGRAPHY, "biographical_subject", False)
    if signals.identifiable_context:
        return ScreeningDecision(Route.LOCAL, "identifiable_context", False)

    maskable = tuple(r.box for r in signals.regions if r.kind in ("person", "face", "plate", "badge", "text"))
    if maskable:
        return ScreeningDecision(Route.DERIVATIVE, "incidental_identifiers_maskable", False, mask_regions=maskable)
    return ScreeningDecision(Route.STANDARD, "no_personal_information_detected", True)


def classify_derivative_recheck(signals: ScreeningSignals) -> ScreeningDecision:
    if signals.potential_minor or signals.sensitive_context:
        return ScreeningDecision(Route.HOLD, "derivative_sensitive_signal", False, requires_hold=True)
    if signals.detector_failed:
        return ScreeningDecision(Route.LOCAL, "derivative_detector_unavailable", False)
    if signals.crowd or signals.identifiable_context or signals.portrait_or_biography or signals.regions:
        return ScreeningDecision(Route.LOCAL, "derivative_still_identifiable", False)
    return ScreeningDecision(Route.DERIVATIVE, "derivative_cleared", True)
