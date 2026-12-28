"""Allowlisted intake operations. No redirects, automatic retries, or response-body errors."""
from __future__ import annotations

import re

import httpx


class BackendError(Exception):
    def __init__(self, code: str, *, ambiguous: bool = False):
        super().__init__(code)
        self.code = code
        self.ambiguous = ambiguous


class IntakeBackend:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def request(self, operation: str, *, draft_id=None, token=None, body=None):
        if operation == "start":
            method, path = "POST", "/api/intake/session/start"
        else:
            if operation not in {"reply", "edit", "confirm"} or not re.fullmatch(
                    r"[0-9a-fA-F-]{36}", draft_id or ""):
                raise BackendError("invalid_backend_state", ambiguous=True)
            method = "PATCH" if operation == "edit" else "POST"
            path = f"/api/intake/session/{draft_id}/{operation}"
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            response = await self.client.request(method, path, headers=headers,
                                                 **({"json": body} if body is not None else {}))
        except httpx.RequestError:
            raise BackendError("backend_outcome_unknown", ambiguous=True) from None
        if response.status_code in {400, 401, 403, 404, 409, 413, 415, 422, 429}:
            raise BackendError(f"backend_rejected_{response.status_code}")
        if response.status_code != 200:
            raise BackendError("backend_outcome_unknown", ambiguous=True)
        try:
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError
            return data
        except ValueError:
            raise BackendError("invalid_backend_response", ambiguous=True) from None
