"""Isolated media decoder subprocess entry point.

Runs with stripped environment (no secrets, no proxy vars) and bounded resource limits.
Reads raw bytes from the provided input path and writes JSON metadata + base64 fresh PNG to stdout.
"""
import base64
import json
from pathlib import Path
import sys

# Ensure only the codec module's directory is importable when invoked with -I
sys.path.insert(0, str(Path(__file__).resolve().parent))
import png_codec  # noqa: E402


def main() -> int:
    if len(sys.argv) != 5:
        sys.stderr.write("Usage: worker.py <input_path> <max_bytes> <max_pixels> <max_frames>\n")
        return 2
    input_path = Path(sys.argv[1])
    max_bytes = int(sys.argv[2])
    max_pixels = int(sys.argv[3])
    max_frames = int(sys.argv[4])
    try:
        raw = input_path.read_bytes()
        result = png_codec.decode_and_sanitize_png(
            raw,
            max_bytes=max_bytes,
            max_pixels=max_pixels,
            max_frames=max_frames,
        )
        payload = {
            "width": result["width"],
            "height": result["height"],
            "png_b64": base64.b64encode(result["png_bytes"]).decode("ascii"),
            "stripped_metadata": result["stripped_metadata"],
            "stripped_trailing_data": result["stripped_trailing_data"],
            "warnings": result["warnings"],
        }
        sys.stdout.write(json.dumps(payload))
        return 0
    except Exception as exc:
        sys.stderr.write(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
