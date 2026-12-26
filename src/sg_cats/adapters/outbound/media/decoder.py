import base64
import json
import os
from pathlib import Path
import subprocess
import sys

from sg_cats.adapters.outbound.filesystem import LocalStorage
from sg_cats.adapters.outbound.media.png_codec import mask_png_regions
from sg_cats.domains.vision.model import CropSpec, DecodeLimits, SanitizedImage, UnsafeMediaError

WORKER = Path(__file__).resolve().parent / "worker.py"


def _minimal_env() -> dict[str, str]:
    """Strip all secrets, credentials, proxy settings and app variables."""
    env: dict[str, str] = {}
    for key in ("SYSTEMROOT", "WINDIR", "COMSPEC"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


class IsolatedMediaDecoder:
    """Decodes and re-encodes raster media in an isolated subprocess without secrets."""

    def __init__(self, storage: LocalStorage):
        self.storage = storage

    def decode_and_reencode(self, raw_bytes: bytes, limits: DecodeLimits | None = None) -> SanitizedImage:
        limits = limits or DecodeLimits()
        if not raw_bytes or len(raw_bytes) > limits.max_bytes:
            raise UnsafeMediaError("Media byte limit exceeded or empty")
        with self.storage.transient_raw(raw_bytes) as raw_path:
            try:
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        str(WORKER),
                        str(raw_path),
                        str(limits.max_bytes),
                        str(limits.max_pixels),
                        str(limits.max_frames),
                    ],
                    env=_minimal_env(),
                    cwd=str(self.storage.tmp_dir),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=limits.timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise UnsafeMediaError("Media decode timed out") from exc
            if proc.returncode != 0:
                detail = proc.stderr.decode("utf-8", "replace").strip() or "Decoder rejected media"
                raise UnsafeMediaError(detail)
            data = json.loads(proc.stdout.decode("utf-8"))
            png_bytes = base64.b64decode(data["png_b64"])
            return SanitizedImage(
                width=int(data["width"]),
                height=int(data["height"]),
                png_bytes=png_bytes,
                stripped_metadata=bool(data["stripped_metadata"]),
                stripped_trailing_data=bool(data["stripped_trailing_data"]),
                warnings=tuple(data["warnings"]),
            )

    def mask_regions(self, image: SanitizedImage, regions: tuple[CropSpec, ...]) -> SanitizedImage:
        for box in regions:
            box.validate(image.width, image.height)
        masked = mask_png_regions(image.png_bytes, [(b.x, b.y, b.width, b.height) for b in regions])
        return SanitizedImage(
            width=image.width,
            height=image.height,
            png_bytes=masked,
            stripped_metadata=True,
            stripped_trailing_data=False,
            warnings=image.warnings,
        )
