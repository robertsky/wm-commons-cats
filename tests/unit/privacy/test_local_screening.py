from sg_cats.adapters.outbound.filesystem import LocalStorage
from sg_cats.adapters.outbound.media.decoder import IsolatedMediaDecoder
from sg_cats.adapters.outbound.media.png_codec import encode_png
from sg_cats.application.screen_image import screen_image
from sg_cats.domains.privacy.classification import DetectedRegion, ScreeningSignals
from sg_cats.domains.privacy.policies import Route, eligible
from sg_cats.domains.vision.model import CropSpec, SanitizedImage
from sg_cats.shared.records import FileSnapshot, Work


def _blank_image(width=16, height=16) -> SanitizedImage:
    png = encode_png(width, height, bytes([200, 210, 220] * (width * height)), color_type=2)
    return SanitizedImage(width=width, height=height, png_bytes=png)


class _ScriptedDetector:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def inspect(self, image, context_text: str = "") -> ScreeningSignals:
        self.calls += 1
        item = self.responses[min(self.calls - 1, len(self.responses) - 1)]
        if isinstance(item, Exception):
            raise item
        return item


def test_standard_route_clears_exact_payload(tmp_path):
    work = Work(FileSnapshot(1, 10, "img-1"))
    img = _blank_image()
    decoder = IsolatedMediaDecoder(LocalStorage(tmp_path))
    detector = _ScriptedDetector([ScreeningSignals()])

    res = screen_image(work, img, detector, decoder, now=100.0)
    assert res.route is Route.STANDARD
    assert res.clearance is not None
    assert eligible(
        work, res.route, res.clearance, "gemini", "blind_observation", img.png_bytes, 150.0,
        security_clear=True, privacy_clear=True,
    )
    # Different payload bytes must fail eligibility
    assert not eligible(
        work, res.route, res.clearance, "gemini", "blind_observation", img.png_bytes + b"x", 150.0,
        security_clear=True, privacy_clear=True,
    )


def test_incidental_pedestrian_masked_and_rechecked(tmp_path):
    work = Work(FileSnapshot(2, 11, "img-2"))
    img = _blank_image()
    decoder = IsolatedMediaDecoder(LocalStorage(tmp_path))
    pedestrian = DetectedRegion("person", CropSpec(2, 2, 4, 6))
    plate = DetectedRegion("plate", CropSpec(8, 8, 4, 2))
    detector = _ScriptedDetector([
        ScreeningSignals(regions=(pedestrian, plate)),
        ScreeningSignals(),  # recheck finds no remaining identifiers
    ])

    res = screen_image(work, img, detector, decoder, now=100.0)
    assert detector.calls == 2
    assert res.route is Route.DERIVATIVE
    assert res.payload is not None
    assert res.payload.digest != img.digest
    assert res.clearance is not None
    # Cleared for masked derivative, NOT for original image
    assert eligible(
        work, res.route, res.clearance, "gemini", "blind_observation", res.payload.png_bytes, 150.0,
        security_clear=True, privacy_clear=True,
    )
    assert not eligible(
        work, res.route, res.clearance, "gemini", "blind_observation", img.png_bytes, 150.0,
        security_clear=True, privacy_clear=True,
    )


def test_derivative_recheck_blocks_newly_readable_name(tmp_path):
    work = Work(FileSnapshot(3, 12, "img-3"))
    img = _blank_image()
    decoder = IsolatedMediaDecoder(LocalStorage(tmp_path))
    detector = _ScriptedDetector([
        ScreeningSignals(regions=(DetectedRegion("person", CropSpec(0, 0, 4, 4)),)),
        ScreeningSignals(regions=(DetectedRegion("badge", CropSpec(6, 6, 4, 2), text="Tan Ah Kow"),)),
    ])

    res = screen_image(work, img, detector, decoder, now=100.0)
    assert detector.calls == 2
    assert res.route is Route.LOCAL
    assert res.clearance is None
    assert res.payload is None


def test_detector_failure_crowd_biography_and_minor_hold(tmp_path):
    work = Work(FileSnapshot(4, 13, "img-4"))
    img = _blank_image()
    decoder = IsolatedMediaDecoder(LocalStorage(tmp_path))

    # Detector crash fails closed to LOCAL
    failed = screen_image(work, img, _ScriptedDetector([RuntimeError("model crashed")]), decoder, now=100.0)
    assert failed.route is Route.LOCAL and failed.clearance is None

    # Crowd -> LOCAL
    crowd = screen_image(work, img, _ScriptedDetector([ScreeningSignals(crowd=True)]), decoder, now=100.0)
    assert crowd.route is Route.LOCAL and crowd.clearance is None

    # Portrait/biography -> BIOGRAPHY
    bio = screen_image(work, img, _ScriptedDetector([ScreeningSignals(portrait_or_biography=True)]), decoder, now=100.0)
    assert bio.route is Route.BIOGRAPHY and bio.clearance is None

    # Potential minor -> HOLD
    minor = screen_image(
        work, img, _ScriptedDetector([ScreeningSignals(potential_minor=True, sensitive_context=True)]), decoder, now=100.0
    )
    assert minor.route is Route.HOLD and minor.decision.requires_hold and minor.clearance is None
