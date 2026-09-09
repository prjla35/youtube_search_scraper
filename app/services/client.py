import asyncio
import aiohttp
from typing import Optional, Dict, Any
from app.config import settings
from app.proxy import proxy_manager

try:
    from aiohttp_socks import ProxyConnector
except ImportError:
    ProxyConnector = None

class HttpClientManager:
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        self.semaphore: Optional[asyncio.Semaphore] = None

    async def start(self):
        if self.semaphore is None:
            self.semaphore = asyncio.Semaphore(settings.MAX_CONCURRENT_SCRAPES)
            
        timeout = aiohttp.ClientTimeout(total=settings.REQUEST_TIMEOUT_SECONDS, connect=10)
        headers = {
            "User-Agent": settings.DEFAULT_USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        }
        
        # Check if single SOCKS proxy is configured
        active_proxy = proxy_manager.get_proxy()
        connector = None
        if active_proxy and (active_proxy.startswith("socks5://") or active_proxy.startswith("socks4://")):
            if ProxyConnector:
                connector = ProxyConnector.from_url(active_proxy)
        if not connector:
            connector = aiohttp.TCPConnector(limit=100, limit_per_host=30, ttl_dns_cache=300)

        cookies = {"CONSENT": "YES+cb"}
        self.session = aiohttp.ClientSession(
            connector=connector,
            headers=headers,
            cookies=cookies,
            timeout=timeout
        )

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def get_text(self, url: str, params: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None) -> str:
        """Execute async GET request respecting global semaphore and dynamic proxies."""
        if not self.session or self.session.closed:
            await self.start()
            
        proxy = proxy_manager.get_proxy()
        # For aiohttp, http/https proxies are passed per-request unless handled by connector
        proxy_arg = proxy if proxy and not (proxy.startswith("socks5://") or proxy.startswith("socks4://")) else None

        async with self.semaphore:
            async with self.session.get(url, params=params, headers=headers, proxy=proxy_arg) as resp:
                resp.raise_for_status()
                return await resp.text()

    async def post_json(self, url: str, json_data: Dict[str, Any], params: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """Execute async POST request respecting global semaphore and dynamic proxies."""
        if not self.session or self.session.closed:
            await self.start()

        proxy = proxy_manager.get_proxy()
        proxy_arg = proxy if proxy and not (proxy.startswith("socks5://") or proxy.startswith("socks4://")) else None

        async with self.semaphore:
            async with self.session.post(url, json=json_data, params=params, headers=headers, proxy=proxy_arg) as resp:
                resp.raise_for_status()
                return await resp.json()

http_client = HttpClientManager()
