"""Async HTTP client for the fish-species-researcher standby server."""
from __future__ import annotations
import httpx


class ResearcherClient:
    def __init__(self, base_url: str = "http://localhost:8888") -> None:
        self.base_url = base_url
        self._client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        self._client = httpx.AsyncClient(timeout=60.0)

    async def stop(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def research_species(self, name: str) -> dict:
        assert self._client, "Call start() first"
        resp = await self._client.get(
            f"{self.base_url}/research",
            params={"species": name},
        )
        resp.raise_for_status()
        body = resp.json()
        return body.get("data") or body

    async def health_check(self) -> bool:
        try:
            assert self._client
            resp = await self._client.get(f"{self.base_url}/health", timeout=5.0)
            return resp.status_code == 200
        except Exception:
            return False
