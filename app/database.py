import os
import aiosqlite
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from app.config import settings

try:
    import asyncpg
except ImportError:
    asyncpg = None

class DatabaseManager:
    def __init__(self):
        self.db_url = settings.DATABASE_URL
        self.is_postgres = bool(self.db_url and (self.db_url.startswith("postgres://") or self.db_url.startswith("postgresql://")))
        self.pg_pool: Optional[Any] = None
        self.sqlite_path = "data.db"
        self._initialized = False

    async def ensure_ready(self):
        if not self._initialized:
            await self.connect()

    async def connect(self):
        if self.is_postgres:
            if not asyncpg:
                raise RuntimeError("asyncpg is required for PostgreSQL connections.")
            # Heroku provides postgres:// which asyncpg requires as postgresql://
            pg_url = self.db_url
            if pg_url.startswith("postgres://"):
                pg_url = pg_url.replace("postgres://", "postgresql://", 1)
            self.pg_pool = await asyncpg.create_pool(dsn=pg_url, min_size=1, max_size=10)
        await self.init_tables()
        self._initialized = True

    async def disconnect(self):
        if self.pg_pool:
            await self.pg_pool.close()
        self._initialized = False

    async def init_tables(self):
        """Create necessary tables if they don't exist."""
        if self.is_postgres:
            create_competitors = """
            CREATE TABLE IF NOT EXISTS competitor_channels (
                id SERIAL PRIMARY KEY,
                channel_id VARCHAR(100) UNIQUE NOT NULL,
                channel_name VARCHAR(255) NOT NULL,
                handle VARCHAR(100),
                custom_url TEXT,
                avatar_url TEXT,
                notes TEXT,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            );
            """
            create_snapshots = """
            CREATE TABLE IF NOT EXISTS subscriber_snapshots (
                id SERIAL PRIMARY KEY,
                channel_id VARCHAR(100) NOT NULL,
                subscriber_count BIGINT NOT NULL,
                subscriber_text VARCHAR(100),
                video_count INTEGER DEFAULT 0,
                recorded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_snapshots_channel_time ON subscriber_snapshots(channel_id, recorded_at DESC);
            """
            async with self.pg_pool.acquire() as conn:
                await conn.execute(create_competitors)
                await conn.execute(create_snapshots)
        else:
            create_competitors = """
            CREATE TABLE IF NOT EXISTS competitor_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id TEXT UNIQUE NOT NULL,
                channel_name TEXT NOT NULL,
                handle TEXT,
                custom_url TEXT,
                avatar_url TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
            create_snapshots = """
            CREATE TABLE IF NOT EXISTS subscriber_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id TEXT NOT NULL,
                subscriber_count INTEGER NOT NULL,
                subscriber_text TEXT,
                video_count INTEGER DEFAULT 0,
                recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_snapshots_channel_time ON subscriber_snapshots(channel_id, recorded_at DESC);
            """
            async with aiosqlite.connect(self.sqlite_path) as db:
                await db.executescript(create_competitors + "\n" + create_snapshots)
                await db.commit()

    def _prepare_pg_args(self, args: tuple) -> list:
        normalized = []
        for a in args:
            if isinstance(a, str) and len(a) >= 19 and ("T" in a or "-" in a):
                try:
                    dt = datetime.fromisoformat(a)
                    normalized.append(dt)
                    continue
                except (ValueError, TypeError):
                    pass
            normalized.append(a)
        return normalized

    async def execute(self, query: str, *args) -> None:
        await self.ensure_ready()
        if self.is_postgres:
            # Convert ? to $1, $2, etc. for PostgreSQL if passed in SQLite format
            pg_query = query
            if "?" in query:
                for idx in range(1, len(args) + 1):
                    pg_query = pg_query.replace("?", f"${idx}", 1)
            pg_args = self._prepare_pg_args(args)
            async with self.pg_pool.acquire() as conn:
                await conn.execute(pg_query, *pg_args)
        else:
            async with aiosqlite.connect(self.sqlite_path) as db:
                await db.execute(query, args)
                await db.commit()

    async def fetch_all(self, query: str, *args) -> List[Dict[str, Any]]:
        await self.ensure_ready()
        if self.is_postgres:
            pg_query = query
            if "?" in query:
                for idx in range(1, len(args) + 1):
                    pg_query = pg_query.replace("?", f"${idx}", 1)
            pg_args = self._prepare_pg_args(args)
            async with self.pg_pool.acquire() as conn:
                rows = await conn.fetch(pg_query, *pg_args)
                result = []
                for r in rows:
                    d = dict(r)
                    for k, v in d.items():
                        if isinstance(v, datetime):
                            d[k] = v.isoformat()
                    result.append(d)
                return result
        else:
            async with aiosqlite.connect(self.sqlite_path) as db:
                db.row_factory = aiosqlite.Row
                async with db.execute(query, args) as cursor:
                    rows = await cursor.fetchall()
                    return [dict(r) for r in rows]

    async def fetch_one(self, query: str, *args) -> Optional[Dict[str, Any]]:
        rows = await self.fetch_all(query, *args)
        return rows[0] if rows else None

db = DatabaseManager()
