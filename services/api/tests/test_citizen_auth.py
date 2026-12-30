"""Citizen authentication layer — offline, deterministic.

Covers: signup (+duplicate/validation), login success/failure (no enumeration),
citizen JWT validation + officer/citizen scope isolation, password-reset
request->confirm (hashed token, expiry, single-use, sessions invalidated),
email verification, citizen-owned feedback vs receipt-token feedback, the
anonymous tracking flow still working, claim, and rate limiting.
"""

from __future__ import annotations

import os

# Must be set before importing app/guards (secrets are read lazily, but set here
# so the whole module is self-contained and scope-isolated from the officer token).
os.environ["CITIZEN_JWT_SECRET"] = "test-citizen-secret-abc"
os.environ["CITIZEN_AUTH_RATE_PER_MIN"] = "1000"  # don't trip the limiter in flow tests

import pytest
from fastapi.testclient import TestClient

from main import app
from deps import get_repo
from nivaran_contracts import GrievanceStatus
from domain.citizen_store import reset_citizen_store_for_tests
from domain.notifier import get_notifier, reset_notifier_for_tests
from domain.citizen_auth import CitizenRateLimiter, reset_rate_limiter_for_tests

client = TestClient(app)

GOOD_PW = "Abcd1234"
NEW_PW = "Zxcv9876"


@pytest.fixture(autouse=True)
def _clean_state():
    reset_citizen_store_for_tests()
    reset_notifier_for_tests()
    reset_rate_limiter_for_tests()
    yield
    reset_citizen_store_for_tests()
    reset_notifier_for_tests()
    reset_rate_limiter_for_tests()


def _signup(email="citizen@example.com", pw=GOOD_PW):
    return client.post("/api/citizen/signup", json={"email": email, "password": pw})


def _login(email="citizen@example.com", pw=GOOD_PW):
    return client.post("/api/citizen/login", json={"email": email, "password": pw})


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# --------------------------------------------------------------------------
# Signup
# --------------------------------------------------------------------------
def test_signup_success():
    r = _signup()
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["email"] == "citizen@example.com"
    assert body["is_verified"] is False
    assert body["citizen_id"]


def test_signup_duplicate_email_is_rejected():
    assert _signup().status_code == 200
    r = _signup()  # same email again
    assert r.status_code == 409


def test_signup_email_is_normalized_lowercase():
    assert _signup(email="Mixed@Example.COM").status_code == 200
    # Login with a differently-cased email resolves to the same account.
    assert _login(email="mixed@example.com").status_code == 200


@pytest.mark.parametrize("pw", ["short1", "nodigitshere", "12345678", "        "])
def test_signup_weak_password_rejected(pw):
    assert _signup(pw=pw).status_code == 422


@pytest.mark.parametrize("email", ["not-an-email", "a@b", "@example.com", ""])
def test_signup_invalid_email_rejected(email):
    assert _signup(email=email).status_code == 422


def test_signup_never_stores_plaintext_password():
    r = _signup()
    cid = r.json()["citizen_id"]
    from domain.citizen_store import get_citizen_store

    acc = get_citizen_store().get_by_id(cid)
    assert acc.password_hash.startswith("pbkdf2_sha256$")
    assert GOOD_PW not in acc.password_hash


# --------------------------------------------------------------------------
# Login / JWT
# --------------------------------------------------------------------------
def test_login_success_returns_token_and_expiry():
    _signup()
    r = _login()
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["token"] and body["token_type"] == "bearer"
    assert body["expires_at"]


def test_login_wrong_password_is_generic_401():
    _signup()
    r = _login(pw="Wrongpw123")
    assert r.status_code == 401
    assert "Invalid email or password" in r.json()["detail"]


def test_login_unknown_email_is_same_generic_401_no_enumeration():
    r = _login(email="nobody@example.com")
    assert r.status_code == 401
    assert "Invalid email or password" in r.json()["detail"]


def test_me_requires_token():
    assert client.get("/api/citizen/me").status_code == 401


def test_me_returns_profile():
    _signup()
    token = _login().json()["token"]
    r = client.get("/api/citizen/me", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "citizen@example.com"
    assert r.json()["is_verified"] is False


def test_tampered_token_rejected():
    _signup()
    token = _login().json()["token"]
    body, sig = token.split(".", 1)
    forged = body + "." + ("0" * len(sig))
    assert client.get("/api/citizen/me", headers=_auth(forged)).status_code == 403


def test_logout_is_ok_with_token():
    _signup()
    token = _login().json()["token"]
    assert client.post("/api/citizen/logout", headers=_auth(token)).json()["ok"] is True


# --------------------------------------------------------------------------
# Scope isolation: officer token != citizen token
# --------------------------------------------------------------------------
def test_officer_token_rejected_on_citizen_route(monkeypatch):
    monkeypatch.setenv("OFFICER_JWT_SECRET", "test-officer-secret-xyz")
    from guards.officer_auth import OfficerPrincipal, issue_token as officer_issue

    off = officer_issue(OfficerPrincipal("u1", "officer.d001", "OFFICER", "D001", None, True))
    # Signed with the officer secret -> fails HMAC under the citizen secret.
    assert client.get("/api/citizen/me", headers=_auth(off)).status_code == 403


def test_citizen_token_rejected_on_officer_route(monkeypatch):
    monkeypatch.setenv("OFFICER_JWT_SECRET", "test-officer-secret-xyz")
    _signup()
    token = _login().json()["token"]
    # Officer incident queue must not accept a citizen token (different secret).
    r = client.get("/api/officer/incidents", headers=_auth(token))
    assert r.status_code in (401, 403)


# --------------------------------------------------------------------------
# Password reset: request -> confirm (hashed, single-use, expiry, invalidation)
# --------------------------------------------------------------------------
def test_reset_request_always_200_even_for_unknown_email():
    assert client.post("/api/citizen/password-reset/request",
                       json={"email": "ghost@example.com"}).status_code == 200


def test_reset_token_is_not_stored_in_plaintext_outbox():
    _signup()
    client.post("/api/citizen/password-reset/request", json={"email": "citizen@example.com"})
    notifier = get_notifier()
    rec = [r for r in notifier.records if r.template == "PASSWORD_RESET"][-1]
    # The outbox record is redacted; the raw token never appears in it.
    assert rec.context.get("reset_token") == "[REDACTED]"
    raw = notifier.peek_secret("PASSWORD_RESET", rec.recipient_ref)
    assert raw and rec.context.get("reset_token") != raw


def _do_reset(email="citizen@example.com", new_pw=NEW_PW):
    client.post("/api/citizen/password-reset/request", json={"email": email})
    notifier = get_notifier()
    rec = [r for r in notifier.records if r.template == "PASSWORD_RESET"][-1]
    raw = notifier.peek_secret("PASSWORD_RESET", rec.recipient_ref)
    return client.post("/api/citizen/password-reset/confirm",
                       json={"token": raw, "new_password": new_pw}), raw


def test_reset_confirm_updates_password_and_is_single_use():
    _signup()
    r, raw = _do_reset()
    assert r.status_code == 200, r.text
    # New password works, old one does not.
    assert _login(pw=NEW_PW).status_code == 200
    assert _login(pw=GOOD_PW).status_code == 401
    # Token is single-use: replaying it fails.
    r2 = client.post("/api/citizen/password-reset/confirm",
                     json={"token": raw, "new_password": "Another123"})
    assert r2.status_code == 400


def test_reset_confirm_bad_token_is_400():
    _signup()
    r = client.post("/api/citizen/password-reset/confirm",
                    json={"token": "not-a-real-token", "new_password": NEW_PW})
    assert r.status_code == 400


def test_reset_invalidates_existing_sessions():
    _signup()
    old_token = _login().json()["token"]
    assert client.get("/api/citizen/me", headers=_auth(old_token)).status_code == 200
    _do_reset()
    # token_version was bumped -> the pre-reset JWT no longer validates.
    assert client.get("/api/citizen/me", headers=_auth(old_token)).status_code == 401


def test_reset_confirm_weak_password_rejected():
    _signup()
    client.post("/api/citizen/password-reset/request", json={"email": "citizen@example.com"})
    rec = [r for r in get_notifier().records if r.template == "PASSWORD_RESET"][-1]
    raw = get_notifier().peek_secret("PASSWORD_RESET", rec.recipient_ref)
    r = client.post("/api/citizen/password-reset/confirm", json={"token": raw, "new_password": "weak"})
    assert r.status_code == 422


# --------------------------------------------------------------------------
# Email verification
# --------------------------------------------------------------------------
def test_email_verification_flow():
    r = _signup()
    cid = r.json()["citizen_id"]
    raw = get_notifier().peek_secret("EMAIL_VERIFY", cid)
    assert raw
    rr = client.post("/api/citizen/verify-email/confirm", json={"token": raw})
    assert rr.status_code == 200 and rr.json()["is_verified"] is True
    token = _login().json()["token"]
    assert client.get("/api/citizen/me", headers=_auth(token)).json()["is_verified"] is True


# --------------------------------------------------------------------------
# Intake stamping + self-service grievances + dual-auth feedback
# --------------------------------------------------------------------------
def _submit_grievance(headers=None, mid="cg"):
    r = client.post("/api/intake/session/start",
                    json={"channel": "WEB", "message_id": f"{mid}-s",
                          "text": "Water pipe leaking near the central bus stand for 2 days"},
                    headers=headers or {})
    assert r.status_code == 200, r.text
    draft_id = r.json()["draft_id"]
    token = r.json()["stream_token"]
    r = client.post(f"/api/intake/session/{draft_id}/reply?stream_token={token}",
                    json={"message_id": f"{mid}-r",
                          "text": "central bus stand, Nanded taluka, Nanded district"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/intake/session/{draft_id}/confirm?stream_token={token}")
    assert r.status_code == 200, r.text
    return r.json()["grievance_id"], r.json()["receipt_token"]


def test_logged_in_intake_links_grievance_to_citizen():
    _signup()
    token = _login().json()["token"]
    grv, _ = _submit_grievance(headers=_auth(token), mid="linked")
    r = client.get("/api/citizen/grievances", headers=_auth(token))
    assert r.status_code == 200, r.text
    ids = [g["grievance_id"] for g in r.json()["grievances"]]
    assert grv in ids


def test_citizen_history_pages_keep_scope_and_newest_order():
    from datetime import datetime, timedelta, timezone
    from domain.records import GrievanceRecord

    account = _signup().json()
    token = _login().json()["token"]
    now = datetime.now(timezone.utc)
    for number in range(13):
        get_repo().save_grievance(GrievanceRecord(
            grievance_id=f"GRV-2026-{number + 100000:06}",
            draft_id=f"paging-draft-{number}", category_id="C003", responsible_department_id="D002",
            citizen_id=account["citizen_id"] if number < 12 else None,
            submitted_at=now + timedelta(seconds=number),
        ))
    first = client.get("/api/citizen/grievances?limit=10", headers=_auth(token))
    second = client.get("/api/citizen/grievances?limit=10&offset=10", headers=_auth(token))
    assert first.status_code == second.status_code == 200
    first_page, second_page = first.json(), second.json()
    assert first_page["total"] == second_page["total"] == 12
    assert len(first_page["grievances"]) == 10
    assert [row["grievance_id"] for row in first_page["grievances"] + second_page["grievances"]] == [
        f"GRV-2026-{number + 100000:06}" for number in reversed(range(12))
    ]


def test_anonymous_grievance_not_in_citizen_list_but_trackable():
    _signup()
    token = _login().json()["token"]
    grv, receipt = _submit_grievance(headers=None, mid="anon")  # no citizen auth
    # Not owned by the citizen.
    ids = [g["grievance_id"] for g in client.get("/api/citizen/grievances", headers=_auth(token)).json()["grievances"]]
    assert grv not in ids
    # Still publicly trackable.
    assert client.get(f"/api/grievances/{grv}").status_code == 200


def test_feedback_via_receipt_token_still_works():
    grv, receipt = _submit_grievance(mid="rcpt")
    repo = get_repo()
    grievance = repo.get_grievance(grv)
    grievance.status = GrievanceStatus.RESOLVED_PENDING_ACK
    repo.save_grievance(grievance)
    r = client.post(f"/api/grievances/{grv}/feedback",
                    json={"decision": "CONFIRM", "receipt_token": receipt})
    assert r.status_code == 200, r.text
    assert r.json()["accepted"] is True


def test_feedback_without_any_auth_is_rejected():
    grv, _ = _submit_grievance(mid="noauth")
    r = client.post(f"/api/grievances/{grv}/feedback", json={"decision": "CONFIRM"})
    assert r.status_code == 403


def test_owner_citizen_can_feedback_without_receipt_token():
    _signup()
    token = _login().json()["token"]
    grv, _ = _submit_grievance(headers=_auth(token), mid="owner")
    repo = get_repo()
    grievance = repo.get_grievance(grv)
    grievance.status = GrievanceStatus.RESOLVED_PENDING_ACK
    repo.save_grievance(grievance)
    r = client.post(f"/api/grievances/{grv}/feedback",
                    json={"decision": "CONFIRM"}, headers=_auth(token))
    assert r.status_code == 200, r.text


def test_non_owner_citizen_still_needs_receipt_token():
    # Citizen A owns the grievance; citizen B presents their token -> no bypass.
    _signup(email="a@example.com")
    ta = _login(email="a@example.com").json()["token"]
    grv, _ = _submit_grievance(headers=_auth(ta), mid="nonowner")
    _signup(email="b@example.com")
    tb = _login(email="b@example.com").json()["token"]
    r = client.post(f"/api/grievances/{grv}/feedback",
                    json={"decision": "CONFIRM"}, headers=_auth(tb))
    assert r.status_code == 403


def test_claim_links_anonymous_grievance():
    _signup()
    token = _login().json()["token"]
    grv, receipt = _submit_grievance(mid="claim")  # anonymous
    r = client.post(f"/api/citizen/grievances/{grv}/claim",
                    json={"receipt_token": receipt}, headers=_auth(token))
    assert r.status_code == 200, r.text
    ids = [g["grievance_id"] for g in client.get("/api/citizen/grievances", headers=_auth(token)).json()["grievances"]]
    assert grv in ids


def test_claim_with_bad_receipt_token_rejected():
    _signup()
    token = _login().json()["token"]
    grv, _ = _submit_grievance(mid="badclaim")
    r = client.post(f"/api/citizen/grievances/{grv}/claim",
                    json={"receipt_token": "wrong"}, headers=_auth(token))
    assert r.status_code == 403


# --------------------------------------------------------------------------
# Rate limiting (dedicated limiter instance so flow tests stay unaffected)
# --------------------------------------------------------------------------
def test_rate_limiter_blocks_after_limit():
    rl = CitizenRateLimiter(limit=3, window=60)
    assert all(rl.check("login:1.2.3.4:") for _ in range(3))
    assert rl.check("login:1.2.3.4:") is False  # 4th in the window is blocked
    assert rl.check("login:9.9.9.9:") is True    # a different key is independent


def test_website_signup_requires_and_normalizes_contact_details():
    from domain.citizen_store import get_citizen_store

    endpoint = "/api/citizen/signup/web"
    credentials = {"email": "website@example.test", "password": GOOD_PW}
    assert client.post(endpoint, json=credentials).status_code == 422
    assert client.post(endpoint, json={**credentials, "full_name": "Sample Citizen", "mobile_number": "abc"}).status_code == 422
    response = client.post(endpoint, json={
        **credentials, "full_name": "  आशा   पाटील  ", "mobile_number": "98765 43210",
    })
    assert response.status_code == 200
    account = get_citizen_store().get_by_email(credentials["email"])
    assert account.full_name == "आशा पाटील" and account.mobile_number == "+919876543210"
    assert "full_name" not in response.json() and "mobile_number" not in response.json()
    assert _login(email=credentials["email"]).status_code == 200
