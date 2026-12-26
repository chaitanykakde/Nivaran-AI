"""Citizen photo storage. Local disk by default; S3 stays swappable and unused here."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

ALLOWED_MIME = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_BYTES = 5 * 1024 * 1024
MAX_FILES = 3


def sniff_image_mime(data: bytes, declared: str | None = None) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    declared_norm = (declared or "").split(";")[0].strip().lower()
    if declared_norm in ALLOWED_MIME and declared_norm != "image/jpg":
        raise ValueError("file_bytes_do_not_match_image_type")
    raise ValueError("unsupported_image_type")


def _jpeg_orientation(exif: bytes) -> int:
    """Orientation tag (1-8) from an APP1 Exif payload, or 1 if absent/invalid."""
    tiff = exif[6:]
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return 1
    order = "little" if tiff[:2] == b"II" else "big"
    ifd = int.from_bytes(tiff[4:8], order)
    count = int.from_bytes(tiff[ifd : ifd + 2], order)
    for idx in range(min(count, 64)):
        entry = tiff[ifd + 2 + idx * 12 : ifd + 14 + idx * 12]
        if len(entry) == 12 and int.from_bytes(entry[:2], order) == 0x0112:
            value = int.from_bytes(entry[8:10], order)
            return value if 1 <= value <= 8 else 1
    return 1


def _orientation_segment(value: int) -> bytes:
    tiff = (
        b"MM\x00\x2a\x00\x00\x00\x08\x00\x01"
        + b"\x01\x12\x00\x03\x00\x00\x00\x01"
        + value.to_bytes(2, "big")
        + b"\x00\x00\x00\x00\x00\x00"
    )
    body = b"Exif\x00\x00" + tiff
    return b"\xff\xe1" + (len(body) + 2).to_bytes(2, "big") + body


def _strip_jpeg(data: bytes) -> bytes:
    out = bytearray(data[:2])
    orientation = 1
    kept = bytearray()
    pos = 2
    while pos + 4 <= len(data) and data[pos] == 0xFF:
        marker = data[pos + 1]
        if marker == 0xFF:  # fill byte
            pos += 1
            continue
        if marker == 0xDA:  # start of scan: the rest is pixel data
            break
        end = pos + 2 + int.from_bytes(data[pos + 2 : pos + 4], "big")
        if end <= pos + 3 or end > len(data):
            raise ValueError("corrupt_image")
        segment = data[pos:end]
        if marker == 0xE1 and segment[4:10] == b"Exif\x00\x00":
            orientation = _jpeg_orientation(segment[4:])
        # Keep JFIF (E0), ICC colour (E2) and Adobe (EE); drop other APPn and comments.
        if not ((0xE1 <= marker <= 0xEF and marker not in (0xE2, 0xEE)) or marker == 0xFE):
            kept += segment
        pos = end
    if pos >= len(data) or data[pos : pos + 2] != b"\xff\xda":
        raise ValueError("corrupt_image")
    if orientation != 1:
        out += _orientation_segment(orientation)
    # Anything after the end-of-image marker (e.g. an appended video) is not image data.
    tail = data[pos:]
    eoi = tail.rfind(b"\xff\xd9")
    return bytes(out + kept + (tail[: eoi + 2] if eoi != -1 else tail))


def _strip_png(data: bytes) -> bytes:
    out = bytearray(data[:8])
    pos = 8
    while pos + 12 <= len(data):
        end = pos + 12 + int.from_bytes(data[pos : pos + 4], "big")
        kind = data[pos + 4 : pos + 8]
        if end > len(data):
            raise ValueError("corrupt_image")
        if kind not in (b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"):
            out += data[pos:end]
        pos = end
        if kind == b"IEND":
            return bytes(out)
    raise ValueError("corrupt_image")


def _strip_webp(data: bytes) -> bytes:
    body = bytearray()
    pos = 12
    while pos + 8 <= len(data):
        size = int.from_bytes(data[pos + 4 : pos + 8], "little")
        end = pos + 8 + size + (size & 1)
        kind = data[pos : pos + 4]
        if pos + 8 + size > len(data):
            raise ValueError("corrupt_image")
        chunk = bytearray(data[pos:end])
        if kind == b"VP8X" and size >= 1:
            chunk[8] &= ~0x0C & 0xFF  # clear the EXIF and XMP flags
        if kind not in (b"EXIF", b"XMP "):
            body += chunk
        pos = end
    if not body:
        raise ValueError("corrupt_image")
    return b"RIFF" + (len(body) + 4).to_bytes(4, "little") + b"WEBP" + bytes(body)


def strip_image_metadata(data: bytes, mime_type: str) -> bytes:
    """Remove EXIF/GPS, XMP, comments and trailing data without re-encoding pixels.

    JPEG orientation is kept so photos still display upright. Raises ValueError
    for a truncated or malformed file rather than storing it unstripped.
    """
    if mime_type in ("image/jpeg", "image/jpg"):
        return _strip_jpeg(data)
    if mime_type == "image/png":
        return _strip_png(data)
    if mime_type == "image/webp":
        return _strip_webp(data)
    raise ValueError("unsupported_image_type")


class LocalAttachmentStore:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root or os.getenv("LOCAL_UPLOAD_DIR", ".local_uploads")).resolve()

    def save(self, draft_id: str, data: bytes, mime_type: str) -> str:
        ext = ALLOWED_MIME[mime_type]
        key = f"grievance-attachments/{draft_id}/{uuid.uuid4()}{ext}"
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def path_for(self, storage_key: str) -> Path:
        path = (self.root / storage_key).resolve()
        if self.root not in path.parents and path != self.root:
            raise ValueError("invalid_storage_key")
        return path

    def read(self, storage_key: str) -> bytes:
        return self.path_for(storage_key).read_bytes()

    def delete(self, storage_key: str) -> None:
        path = self.path_for(storage_key)
        if path.exists():
            path.unlink()


class S3AttachmentStore:
    """Citizen photos in the dev media bucket (prefix grievance-attachments/)."""

    def __init__(self) -> None:
        import boto3

        bucket = (os.getenv("S3_BUCKET") or os.getenv("MEDIA_BUCKET") or "").strip()
        if not bucket:
            raise RuntimeError("S3_BUCKET is required when STORAGE_BACKEND=s3")
        self.bucket = bucket
        self._client = boto3.client("s3", region_name=os.getenv("AWS_REGION", "ap-south-1"))

    def save(self, draft_id: str, data: bytes, mime_type: str) -> str:
        ext = ALLOWED_MIME[mime_type]
        key = f"grievance-attachments/{draft_id}/{uuid.uuid4()}{ext}"
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=mime_type,
            CacheControl="private, max-age=31536000",
        )
        return key

    def path_for(self, storage_key: str) -> Path:
        raise RuntimeError("S3 attachments are not filesystem paths")

    def read(self, storage_key: str) -> bytes:
        resp = self._client.get_object(Bucket=self.bucket, Key=storage_key)
        return resp["Body"].read()

    def delete(self, storage_key: str) -> None:
        self._client.delete_object(Bucket=self.bucket, Key=storage_key)


def get_attachment_store():
    backend = (os.getenv("STORAGE_BACKEND") or "local").strip().lower()
    if backend == "s3":
        return S3AttachmentStore()
    return LocalAttachmentStore()


__all__ = [
    "ALLOWED_MIME",
    "MAX_BYTES",
    "MAX_FILES",
    "LocalAttachmentStore",
    "S3AttachmentStore",
    "get_attachment_store",
    "sniff_image_mime",
    "strip_image_metadata",
]
