from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
from uuid import uuid4


class LocalStorage:
    """Managed local filesystem storage for thumbnail cache and transient raw inputs."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.tmp_dir = self.root / "tmp"
        self.cache_dir = self.root / "cache" / "thumbnails"
        self.restricted_dir = self.root / "restricted"

    def _ensure_dirs(self) -> None:
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.restricted_dir.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def transient_raw(self, raw_bytes: bytes):
        """Write raw untrusted bytes to a transient file and always delete it on exit."""
        self._ensure_dirs()
        path = self.tmp_dir / f"raw_{uuid4().hex}.bin"
        try:
            path.write_bytes(raw_bytes)
            yield path
        finally:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def store_thumbnail(self, png_bytes: bytes) -> Path:
        """Persist freshly encoded raster bytes under an opaque digest filename."""
        self._ensure_dirs()
        digest = sha256(png_bytes).hexdigest()
        target = self.cache_dir / f"{digest}.png"
        if target.exists():
            return target
        stage = self.tmp_dir / f"thumb_{uuid4().hex}.png"
        try:
            stage.write_bytes(png_bytes)
            os.replace(stage, target)
            return target
        finally:
            try:
                stage.unlink(missing_ok=True)
            except OSError:
                pass

    def list_transient(self) -> list[Path]:
        if not self.tmp_dir.exists():
            return []
        return sorted(p for p in self.tmp_dir.iterdir() if p.is_file())
