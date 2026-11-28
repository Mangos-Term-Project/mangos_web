"""Checks on flash card drawings, which arrive as PNG data URLs from the canvas."""
import base64
import binascii
import struct
import zlib

PNG_PREFIX = "data:image/png;base64,"
_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Bytes per pixel for 8-bit PNG colour types (grey, RGB, palette, grey+alpha, RGBA).
_BYTES_PER_PIXEL = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def is_blank_png(data_url: str) -> bool:
    """True when the drawing has nothing on it: every pixel byte is zero.

    A canvas that was never drawn on, cleared, or fully erased saves as an
    all-transparent image, whose pixel bytes are all zero; any stroke makes
    some non-zero. Anything this cannot read is treated as not blank, so an
    unusual but real drawing is never refused.
    """
    try:
        data = base64.b64decode(data_url[len(PNG_PREFIX):], validate=True)
        if not data.startswith(_SIGNATURE):
            return False
        position, width, height, bytes_per_pixel, compressed = len(_SIGNATURE), 0, 0, 0, b""
        while position + 8 <= len(data):
            length, kind = struct.unpack(">I4s", data[position:position + 8])
            body = data[position + 8:position + 8 + length]
            if kind == b"IHDR":
                width, height, bit_depth, colour_type, _, _, interlace = struct.unpack(">IIBBBBB", body)
                if bit_depth != 8 or interlace != 0 or colour_type not in _BYTES_PER_PIXEL:
                    return False
                bytes_per_pixel = _BYTES_PER_PIXEL[colour_type]
            elif kind == b"IDAT":
                compressed += body
            elif kind == b"IEND":
                break
            position += 12 + length
        if not width or not height or not bytes_per_pixel:
            return False
        # Never inflate more than an 8000 x 8000 RGBA image, whatever the file claims.
        row = 1 + width * bytes_per_pixel
        if row * height > 8000 * 8000 * 4 + 8000:
            return False
        pixels = zlib.decompressobj().decompress(compressed, row * height)
        if len(pixels) != row * height:
            return False
        # Each row starts with a filter-type byte; with every pixel zero, every
        # filter leaves the row's other bytes zero, and the reverse is also true.
        return all(not any(pixels[start + 1:start + row]) for start in range(0, len(pixels), row))
    except (binascii.Error, struct.error, zlib.error, ValueError):
        return False
