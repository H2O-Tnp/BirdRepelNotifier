from __future__ import annotations

import asyncio
from typing import Any, Optional, Tuple

import aiohttp


class FirebaseError(Exception):
    pass


class FirebaseReader:
    def __init__(self, session: aiohttp.ClientSession, db_url: str, auth: Optional[str] = None,
                 timeout: float = 8.0):
        self.session = session
        self.db_url = db_url.rstrip("/")
        self.auth = auth
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    async def get(self, path: str) -> Any:
        url = f"{self.db_url}/{path.strip('/')}.json"
        params = {"auth": self.auth} if self.auth else None
        try:
            async with self.session.get(url, params=params, timeout=self.timeout) as response:
                if response.status != 200:
                    body = (await response.text())[:200]
                    raise FirebaseError(f"HTTP {response.status} ที่ /{path}: {body}")
                return await response.json(content_type=None)
        except asyncio.TimeoutError as exc:
            raise FirebaseError(f"หมดเวลารอ /{path}") from exc
        except aiohttp.ClientError as exc:
            raise FirebaseError(f"{type(exc).__name__} ที่ /{path}: {exc}") from exc

    async def read_state(self) -> Tuple[Any, Any]:
        return await asyncio.gather(self.get("live_status"), self.get("birdml"))


async def check_stream(session: aiohttp.ClientSession, url: str, timeout: float = 10.0) -> Tuple[bool, str]:
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout),
                               allow_redirects=True) as response:
            return response.status < 500, f"HTTP {response.status}"
    except asyncio.TimeoutError:
        return False, "หมดเวลารอ"
    except aiohttp.ClientError as exc:
        return False, type(exc).__name__
