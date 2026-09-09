import random
import re
from typing import Optional, List
from urllib.parse import urlparse
from app.config import settings

class ProxyManager:
    def __init__(self):
        self._proxies: List[str] = settings.get_proxy_list()
        self._index: int = 0
        self._strategy: str = settings.PROXY_ROTATION_STRATEGY.lower()

    def reload(self):
        """Reload proxies from current settings."""
        self._proxies = settings.get_proxy_list()

    @property
    def is_configured(self) -> bool:
        return len(self._proxies) > 0

    @property
    def count(self) -> int:
        return len(self._proxies)

    def get_proxy(self) -> Optional[str]:
        """Returns the next proxy URL according to the rotation strategy, or None if direct."""
        if not self._proxies:
            return None
        
        if len(self._proxies) == 1 or self._strategy == "single":
            return self._proxies[0]
            
        if self._strategy == "random":
            return random.choice(self._proxies)
            
        # Default: round-robin
        proxy = self._proxies[self._index % len(self._proxies)]
        self._index = (self._index + 1) % len(self._proxies)
        return proxy

    def get_redacted_info(self) -> dict:
        """Returns sanitized status info without exposing passwords in logs or health check."""
        redacted = []
        for p in self._proxies:
            try:
                parsed = urlparse(p)
                if parsed.password:
                    safe = p.replace(f":{parsed.password}@", ":***@")
                else:
                    safe = p
                redacted.append(safe)
            except Exception:
                redacted.append("invalid_proxy_format")
                
        return {
            "configured": self.is_configured,
            "total_proxies": len(self._proxies),
            "strategy": self._strategy,
            "active_proxies": redacted
        }

proxy_manager = ProxyManager()
