"""EXIF/GPS and other metadata never reach storage; pixels and orientation survive."""

from __future__ import annotations

import struct
import zlib

import pytest

from domain.attachment_store import strip_image_metadata


def _seg(marker, body):
    return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body


def _exif(orientation):
    tiff = b"II*\x00" + struct.pack("<IH", 8, 1) + struct.pack("<HHIHH", 0x0112, 3, 1, orientation, 0)
    return b"Exif\x00\x00" + tiff + b"\x00\x00\x00\x00GPS-19.15N-77.30E"


def test_jpeg_drops_gps_keeps_orientation_and_pixels():
    jfif, scan = _seg(0xE0, b"JFIF\x00data"), b"\xff\xda\x00\x04ABpixels\xff\xd9"
    src = b"\xff\xd8" + jfif + _seg(0xE1, _exif(6)) + _seg(0xFE, b"my phone") + scan + b"TRAILING-VIDEO"
    out = strip_image_metadata(src, "image/jpeg")
    assert b"GPS" not in out and b"my phone" not in out and b"TRAILING" not in out
    assert jfif in out and out.endswith(scan)
    assert b"\x01\x12\x00\x03\x00\x00\x00\x01\x00\x06" in out
    assert strip_image_metadata(out, "image/jpeg") == out


def test_png_drops_text_and_exif():
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    ihdr, idat, iend = chunk(b"IHDR", b"0" * 13), chunk(b"IDAT", b"px"), chunk(b"IEND", b"")
    src = b"\x89PNG\r\n\x1a\n" + ihdr + chunk(b"eXIf", b"GPS") + chunk(b"tEXt", b"who") + idat + iend + b"junk"
    assert strip_image_metadata(src, "image/png") == b"\x89PNG\r\n\x1a\n" + ihdr + idat + iend


def test_webp_drops_exif_and_clears_flags():
    def chunk(kind, body):
        return kind + struct.pack("<I", len(body)) + body + (b"\x00" if len(body) % 2 else b"")

    body = chunk(b"VP8X", b"\x0c" + b"\x00" * 9) + chunk(b"VP8 ", b"pixels") + chunk(b"EXIF", b"GPS")
    out = strip_image_metadata(b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body, "image/webp")
    assert b"GPS" not in out and b"pixels" in out and out[20] == 0
    assert struct.unpack("<I", out[4:8])[0] == len(out) - 8


@pytest.mark.parametrize("data,mime", [(b"\xff\xd8\xff\xe1\xff\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\nxx", "image/png")])
def test_corrupt_images_are_rejected(data, mime):
    with pytest.raises(ValueError):
        strip_image_metadata(data, mime)


def test_citizen_photo_needs_a_login_or_receipt_but_public_proof_does_not(monkeypatch):
    monkeypatch.setenv("OFFICER_JWT_SECRET", "test-secret")
    from types import SimpleNamespace

    from fastapi import HTTPException
    from routers.attachments import _authorize_grievance_attachment as authorize

    case = SimpleNamespace(sensitive=False, identity_hiding=False, responsible_department_id="D002", taluka_id="T001")
    repo = SimpleNamespace(get_grievance=lambda gid: case, verify_receipt=lambda gid, tok: tok == "good")
    request = SimpleNamespace(headers={})

    for bad in (None, "wrong"):
        with pytest.raises(HTTPException) as exc:
            authorize(repo, "GRV-1", request, None, receipt_token=bad)
        assert exc.value.status_code == 401
    authorize(repo, "GRV-1", request, None, receipt_token="good")
    authorize(repo, "GRV-1", request, None, kind="resolution_proof")
