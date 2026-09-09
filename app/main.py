from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import db
from app.proxy import proxy_manager
from app.services.client import http_client
from app.schemas import HealthResponse
from app.routes import comments, channel, subscribers, competitors, search

@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- Startup ---
    await db.connect()
    await http_client.start()
    proxy_manager.reload()
    yield
    # --- Shutdown ---
    await http_client.close()
    await db.disconnect()

app = FastAPI(
    title="YouTube Scraper API",
    description="High-performance, async YouTube Scraper API supporting multi-user concurrency, proxy rotation, giveaways, subscriber watch, competitor tracking, and video search.",
    version="1.0.0",
    lifespan=lifespan
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Feature Routers
app.include_router(search.router)
app.include_router(comments.router)
app.include_router(channel.router)
app.include_router(subscribers.router)
app.include_router(competitors.router)

@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Public health check endpoint for Heroku uptime monitoring."""
    db_type = "PostgreSQL" if db.is_postgres else "SQLite"
    return HealthResponse(
        status="ok",
        timestamp=datetime.now(timezone.utc).isoformat(),
        proxy=proxy_manager.get_redacted_info(),
        database=db_type,
        version="1.0.0"
    )

@app.get("/", tags=["System"])
async def root():
    return {
        "service": "YouTube Scraper API",
        "docs": "/docs",
        "health": "/health",
        "version": "1.0.0"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.PORT, reload=True)
