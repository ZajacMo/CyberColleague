"""Web/HTTP tools."""

import httpx


async def http_request(method: str, url: str, headers: dict | None = None, body: str = "") -> str:
    """Make an HTTP request."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            req_headers = headers or {}
            kwargs = {}
            if body and method in ("POST", "PUT"):
                kwargs["content"] = body

            response = await client.request(method, url, headers=req_headers, **kwargs)
            return f"Status: {response.status_code}\nBody: {response.text[:2000]}"
        except Exception as e:
            return f"Error: {e}"
