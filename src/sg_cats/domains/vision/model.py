from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol


@dataclass(frozen=True)
class DecodeLimits:
    max_bytes: int = 8 * 1024 * 1024
    max_pixels: int = 16_000_000
    max_frames: int = 1
    timeout_seconds: float = 5.0


@dataclass(frozen=True)
class CropSpec:
    x: int
    y: int
    width: int
    height: int

    def validate(self, image_width: int, image_height: int) -> None:
        if self.x < 0 or self.y < 0 or self.width <= 0 or self.height <= 0:
            raise ValueError("Crop dimensions must be positive")
        if self.x + self.width > image_width or self.y + self.height > image_height:
            raise ValueError("Crop exceeds image bounds")


@dataclass(frozen=True)
class SanitizedImage:
    width: int
    height: int
    png_bytes: bytes
    stripped_metadata: bool = True
    stripped_trailing_data: bool = False
    warnings: tuple[str, ...] = ()

    @property
    def digest(self) -> str:
        return sha256(self.png_bytes).hexdigest()


class UnsafeMediaError(ValueError):
    """Raised when media violates security limits or format safety."""


class MediaDecoder(Protocol):
    def decode_and_reencode(self, raw_bytes: bytes, limits: DecodeLimits | None = None) -> SanitizedImage: ...

    def mask_regions(self, image: SanitizedImage, regions: tuple[CropSpec, ...]) -> SanitizedImage: ...
