import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivaran_db.locks import advisory_lock_key
from nivaran_db.passwords import hash_password, verify_password


def test_password_roundtrip():
    stored = hash_password("secret")
    assert verify_password("secret", stored)
    assert not verify_password("other", stored)


def test_lock_key_signed_32bit():
    key = advisory_lock_key("T001", "C001")
    assert -2**31 <= key < 2**31
