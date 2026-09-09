import os
from typing import Optional, List
from pydantic_settings import BaseSettings
from pydantic import Field

class Settings(BaseSettings):
    # Security & API Keys
    API_KEY: str = Field(default="dev_secret_key", description="Master API Key required to authenticate requests")
    ALLOWED_API_KEYS: Optional[str] = Field(default=None, description="Comma-separated list of additional valid API keys")
    
    # Server & Concurrency
    PORT: int = Field(default=8000, description="Port to listen on (auto-assigned on Heroku via $PORT)")
    MAX_CONCURRENT_SCRAPES: int = Field(default=20, description="Max concurrent scraping operations across all users")
    REQUEST_TIMEOUT_SECONDS: int = Field(default=25, description="Timeout for YouTube requests")
    
    # Database
    DATABASE_URL: Optional[str] = Field(default=None, description="Postgres connection string on Heroku or sqlite fallback")
    
    # Proxy Configuration (Future-Proof Setup)
    PROXY_URL: Optional[str] = Field(default=None, description="Single proxy URL (http://, https://, or socks5://)")
    PROXY_LIST: Optional[str] = Field(default=None, description="Comma-separated list of proxies for rotation")
    PROXY_ROTATION_STRATEGY: str = Field(default="round-robin", description="'round-robin' or 'random'")
    
    # Default Scraping Headers
    DEFAULT_USER_AGENT: str = Field(
        default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        description="User-Agent sent to YouTube"
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"

    def get_allowed_keys(self) -> set[str]:
        keys = {self.API_KEY.strip()} if self.API_KEY else set()
        if self.ALLOWED_API_KEYS:
            for k in self.ALLOWED_API_KEYS.split(","):
                if k.strip():
                    keys.add(k.strip())
        return keys

    def get_proxy_list(self) -> List[str]:
        proxies = []
        if self.PROXY_URL:
            proxies.append(self.PROXY_URL.strip())
        if self.PROXY_LIST:
            for p in self.PROXY_LIST.split(","):
                p_clean = p.strip()
                if p_clean and p_clean not in proxies:
                    proxies.append(p_clean)
        return proxies

settings = Settings()
