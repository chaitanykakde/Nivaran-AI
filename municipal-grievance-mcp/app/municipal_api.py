"""One allowlisted REST client; no DB access, arbitrary URLs, or automatic POST retries."""
import httpx


class MunicipalError(ValueError):
    pass


class MunicipalAPI:
    def __init__(self, base_url: str, timeout: float = 20, transport=None):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.transport = transport

    async def request(self, method: str, path: str, *, token: str | None = None, data=None):
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout,
                                         transport=self.transport, follow_redirects=False) as client:
                r = await client.request(method, path, headers=headers, json=data)
        except httpx.TimeoutException:
            raise MunicipalError('Backend timed out. Registration is not confirmed; retry the same draft.') from None
        except httpx.RequestError:
            raise MunicipalError('Backend unavailable. No successful operation can be confirmed.') from None
        if r.status_code >= 300:
            # Do not reflect upstream bodies: they may contain PII or credentials.
            raise MunicipalError(f'Backend rejected operation (HTTP {r.status_code}). No success is confirmed.')
        try:
            result = r.json()
        except ValueError:
            raise MunicipalError('Backend returned an invalid response.') from None
        if not isinstance(result, dict):
            raise MunicipalError('Backend returned an invalid response.')
        return result
