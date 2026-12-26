import struct
import zlib

PNG_SIG = b"\x89PNG\r\n\x1a\n"
FORBIDDEN_PREFIXES = (b"<svg", b"<?xml", b"<!doctype", b"<html", b"<script")
METADATA_CHUNKS = {b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"tIME", b"pHYs", b"cHRM", b"gAMA", b"iCCP", b"sRGB"}


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter_scanlines(raw: bytes, width: int, height: int, bpp: int) -> bytearray:
    stride = width * bpp
    expected = height * (stride + 1)
    if len(raw) != expected:
        raise ValueError("Corrupt PNG image data length")
    out = bytearray(height * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(height):
        ftype = raw[pos]
        pos += 1
        row = bytearray(raw[pos : pos + stride])
        pos += stride
        if ftype == 0:
            pass
        elif ftype == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev[i]
                up_left = prev[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(left, up, up_left)) & 0xFF
        else:
            raise ValueError(f"Unsupported PNG filter type: {ftype}")
        out[y * stride : (y + 1) * stride] = row
        prev = row
    return out


def _make_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def encode_png(width: int, height: int, rgb_bytes: bytes, color_type: int = 2) -> bytes:
    bpp = {0: 1, 2: 3, 6: 4}[color_type]
    stride = width * bpp
    if len(rgb_bytes) != height * stride:
        raise ValueError("Pixel buffer size mismatch")
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        rows.extend(rgb_bytes[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=6)
    return PNG_SIG + _make_chunk(b"IHDR", ihdr) + _make_chunk(b"IDAT", idat) + _make_chunk(b"IEND", b"")


def _inspect_jpeg_and_reject_unsafe(raw: bytes, max_pixels: int) -> None:
    """Inspect JPEG markers for dimensions, EXIF/COM, and trailing data."""
    pos = 2
    width = height = 0
    while pos + 4 <= len(raw):
        if raw[pos] != 0xFF:
            raise ValueError("Malformed JPEG marker")
        while pos < len(raw) and raw[pos] == 0xFF:
            pos += 1
        if pos >= len(raw):
            break
        marker = raw[pos]
        pos += 1
        if marker == 0xD9:  # EOI
            break
        if marker in (0xD8, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if pos + 2 > len(raw):
            raise ValueError("Truncated JPEG segment")
        seg_len = struct.unpack(">H", raw[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > len(raw):
            raise ValueError("Invalid JPEG segment length")
        if marker in (0xC0, 0xC1, 0xC2) and seg_len >= 7:
            height, width = struct.unpack(">HH", raw[pos + 3 : pos + 7])
            if width <= 0 or height <= 0 or width * height > max_pixels:
                raise ValueError("JPEG pixel limit exceeded")
        pos += seg_len
    raise ValueError("JPEG pixel re-encoding requires raster PNG input in offline decoder")


def decode_and_sanitize_png(
    raw: bytes,
    *,
    max_bytes: int = 8 * 1024 * 1024,
    max_pixels: int = 16_000_000,
    max_frames: int = 1,
) -> dict:
    if not raw or len(raw) > max_bytes:
        raise ValueError("Media byte limit exceeded or empty")
    head = raw[:64].lstrip().lower()
    if any(head.startswith(prefix) for prefix in FORBIDDEN_PREFIXES):
        raise ValueError("Unsafe active document format rejected")
    if raw.startswith(b"\xff\xd8"):
        _inspect_jpeg_and_reject_unsafe(raw, max_pixels)
    if not raw.startswith(PNG_SIG):
        raise ValueError("Unsupported or invalid raster format")

    pos = len(PNG_SIG)
    width = height = bit_depth = color_type = interlace = 0
    saw_ihdr = False
    saw_iend = False
    stripped_metadata = False
    stripped_trailing = False
    warnings: list[str] = []
    idat_parts: list[bytes] = []
    frames = 1

    while pos + 8 <= len(raw):
        length, ctype = struct.unpack(">I4s", raw[pos : pos + 8])
        pos += 8
        if pos + length + 4 > len(raw):
            raise ValueError("Truncated PNG chunk")
        data = raw[pos : pos + length]
        crc_expected = struct.unpack(">I", raw[pos + length : pos + length + 4])[0]
        pos += length + 4
        crc_actual = zlib.crc32(ctype + data) & 0xFFFFFFFF
        if crc_actual != crc_expected:
            raise ValueError("Corrupt PNG chunk CRC")

        if ctype == b"IHDR":
            if saw_ihdr or length != 13:
                raise ValueError("Invalid IHDR chunk")
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", data)
            if width <= 0 or height <= 0 or width * height > max_pixels:
                raise ValueError("Image pixel limit exceeded")
            if bit_depth != 8 or color_type not in (0, 2, 6) or comp != 0 or filt != 0 or interlace != 0:
                raise ValueError("Unsupported PNG encoding parameters")
            saw_ihdr = True
        elif ctype == b"acTL":
            if length >= 4:
                frames = struct.unpack(">I", data[:4])[0]
                if frames > max_frames:
                    raise ValueError("Image frame limit exceeded")
        elif ctype == b"IDAT":
            if not saw_ihdr:
                raise ValueError("IDAT before IHDR")
            idat_parts.append(data)
        elif ctype == b"IEND":
            saw_iend = True
            if pos < len(raw):
                stripped_trailing = True
                warnings.append("trailing_data_stripped")
            break
        elif ctype in METADATA_CHUNKS:
            stripped_metadata = True
            warnings.append(f"metadata_chunk_stripped:{ctype.decode('ascii', 'ignore')}")
        else:
            stripped_metadata = True

    if not saw_ihdr or not saw_iend or not idat_parts:
        raise ValueError("Incomplete PNG stream")
    if frames > max_frames:
        raise ValueError("Image frame limit exceeded")

    bpp = {0: 1, 2: 3, 6: 4}[color_type]
    max_raw = height * (width * bpp + 1)
    decompressor = zlib.decompressobj()
    decompressed = decompressor.decompress(b"".join(idat_parts), max_raw + 1)
    if len(decompressed) > max_raw or decompressor.unconsumed_tail:
        raise ValueError("PNG decompression bomb detected")
    decompressed += decompressor.flush(max_raw + 1 - len(decompressed))
    pixels = _unfilter_scanlines(decompressed, width, height, bpp)
    fresh = encode_png(width, height, bytes(pixels), color_type=color_type)
    return {
        "width": width,
        "height": height,
        "color_type": color_type,
        "png_bytes": fresh,
        "stripped_metadata": stripped_metadata,
        "stripped_trailing_data": stripped_trailing,
        "warnings": warnings,
    }


def mask_png_regions(png_bytes: bytes, boxes: list[tuple[int, int, int, int]]) -> bytes:
    """Paint opaque neutral rectangles over specified (x, y, w, h) boxes and re-encode."""
    if not png_bytes.startswith(PNG_SIG):
        raise ValueError("Expected sanitized PNG")
    pos = len(PNG_SIG)
    width = height = color_type = 0
    idat_parts: list[bytes] = []
    while pos + 8 <= len(png_bytes):
        length, ctype = struct.unpack(">I4s", png_bytes[pos : pos + 8])
        data = png_bytes[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, _, color_type, _, _, _ = struct.unpack(">IIBBBBB", data)
        elif ctype == b"IDAT":
            idat_parts.append(data)
        elif ctype == b"IEND":
            break
    bpp = {0: 1, 2: 3, 6: 4}[color_type]
    raw = zlib.decompress(b"".join(idat_parts))
    pixels = _unfilter_scanlines(raw, width, height, bpp)
    stride = width * bpp
    fill = bytes([128] * bpp) if bpp < 4 else bytes([128, 128, 128, 255])
    for x, y, w, h in boxes:
        for row in range(y, y + h):
            start = row * stride + x * bpp
            pixels[start : start + w * bpp] = fill * w
    return encode_png(width, height, bytes(pixels), color_type=color_type)
