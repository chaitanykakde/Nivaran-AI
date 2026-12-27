"""Canonical pixel fingerprints and bounded vision inputs."""
from hashlib import sha256
from io import BytesIO
from struct import pack


def _decode(data: bytes):
    from PIL import Image, ImageOps

    if len(data) > 5 * 1024 * 1024:
        raise ValueError("Image exceeds 5 MB")
    with Image.open(BytesIO(data)) as source:
        if source.width * source.height > 20_000_000:
            raise ValueError("Image has too many pixels")
        return ImageOps.exif_transpose(source).convert("RGB")


def fingerprints(data: bytes) -> tuple[str, str]:
    image = _decode(data)
    pixels = pack(">II", *image.size) + image.tobytes()
    return sha256(data).hexdigest(), sha256(pixels).hexdigest()


def jpeg_for_judge(data: bytes) -> bytes:
    image = _decode(data)
    image.thumbnail((1024, 1024))
    output = BytesIO()
    image.save(output, "JPEG", quality=82)
    return output.getvalue()
