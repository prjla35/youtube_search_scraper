# YouTube Scraper API (Production & Heroku Ready)

A high-performance, asynchronous REST API for YouTube intelligence, comments extraction, giveaways, channel tracking, subscriber growth monitoring, and competitor watch lists.

Built with **FastAPI**, **aiohttp**, **Uvicorn**, and dual-engine storage (**PostgreSQL** on Heroku, **SQLite** locally).

---

## Features

1. **Comment Scraping & Timeline Removal** (`POST /api/v1/comments`):
   - Extracts YouTube comments using InnerTube continuation pagination.
   - Automatically detects and removes timestamps (e.g. `01:23`, `12:45`, `1:04:30`) from text for clean sentiment analysis and giveaway readability.
   - Preserves both `text` (cleaned), `raw_text`, and an array of detected `timestamps`.

2. **Giveaway Winner Randomizer** (`POST /api/v1/comments/giveaway`):
   - Cryptographically fair winner selection using `secrets.SystemRandom`.
   - Selects primary winners and backup/standby winners.
   - Deduplicates participants to 1 entry per author (anti-spam).
   - Filter by keyword/hashtag (e.g., `#giveaway`, `#contest`).
   - Exclude specific usernames (e.g., the channel host/creator).

3. **Subscriber Watch (Daily Up/Down Delta)** (`POST /api/v1/subscribers/track`):
   - Scrapes channel subscriber count.
   - Records historical snapshots in the database.
   - Automatically computes daily delta (`current - previous`), direction (`up`, `down`, `unchanged`), and percentage change.
   - Historical snapshots endpoint (`GET /api/v1/subscribers/history/{channel_id}`).

4. **Competitors Watch List** (`/api/v1/competitors`):
   - Save and track rival YouTube channels.
   - Monitor their latest subscriber counts and daily up/down velocity.
   - Competitor feed endpoint (`GET /api/v1/competitors/{channel_id}/feed`) returns recent video titles, views, and thumbnails (for feed simulation & comparison).

5. **Channel Data Scraper** (`POST /api/v1/channel`):
   - Scrapes channel title, handle (`@username`), channel ID, bio, avatar, and banner images.
   - Accurately converts formatted subscriber and video counts (e.g., `21.2M subscribers` -> `21200000`, `1.8K videos` -> `1800`).
   - Retrieves recent uploads with view counts and thumbnails.

6. **Search & Metadata** (`POST /api/v1/search`, `POST /api/v1/video`):
   - Asynchronous search for YouTube video results.
   - Video metadata extractor (title, channel, views, publication date, duration, thumbnail) compatible with ThumbJudge.

7. **Future-Proof Proxy Support**:
   - Zero-code proxy integration via environment variables.
   - Supports HTTP, HTTPS, and SOCKS5 proxies.
   - Supports rotating proxy pools with round-robin or random rotation.

---

## Quick Start (Local)

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Set your `API_KEY` (e.g., `API_KEY=my_secret_token`).

### 3. Run Development Server
```bash
uvicorn app.main:app --reload --port 8000
```
Interactive Swagger API documentation will be available at:
- **API Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check**: [http://localhost:8000/health](http://localhost:8000/health)

### 4. Run Automated Tests
```bash
python test_api.py
```

---

## Deploying to Heroku

### 1. Create Heroku App
```bash
heroku create my-yt-scraper-api
```

### 2. Add Heroku Postgres (for persistent subscriber & competitor tracking)
```bash
heroku addons:create heroku-postgresql:essential-0
```
Heroku will automatically set the `DATABASE_URL` environment variable.

### 3. Set Config Vars
```bash
heroku config:set API_KEY="your-production-secret-key"
heroku config:set WEB_CONCURRENCY=2
heroku config:set MAX_CONCURRENT_SCRAPES=20
```

### 4. Deploy via Git
```bash
git add .
git commit -m "Deploy YouTube Scraper API"
git push heroku main
```

---

## Proxy Configuration (Future-Proof Setup)

When scaling up or handling large scrape volumes, you can route requests through proxies simply by setting environment variables in Heroku or your `.env` file:

### Option A: Single Rotating Proxy (e.g. BrightData, Smartproxy, Webshare)
```env
PROXY_URL=http://username:password@proxy.provider.com:8080
```
or SOCKS5:
```env
PROXY_URL=socks5://username:password@proxy.provider.com:1080
```

### Option B: Multiple Rotating Proxies
Provide a comma-separated list of proxies. The API will automatically rotate requests across them in a round-robin or random strategy:
```env
PROXY_LIST=http://user:pass@p1.provider.com:8080,http://user:pass@p2.provider.com:8080,http://user:pass@p3.provider.com:8080
PROXY_ROTATION_STRATEGY=round-robin
```

*Note: You can verify active proxy status (with passwords safely redacted) via `GET /health`.*

---

## Authentication & Paid-Only Gating

All protected endpoints require the master API key. Pass it in your HTTP request using either:
- Header: `X-API-Key: your_secret_key`
- Header: `Authorization: Bearer your_secret_key`

In your web app (e.g. ThumbJudge), verify that the user has an active subscription (`subscriptionStatus === 'ACTIVE' || subscriptionStatus === 'PAST_DUE'`). If verified, call the scraper using your server-side `YT_SCRAPER_API_KEY`.

---

## API Endpoints Reference

### 1. Health & Status
- **`GET /health`** (Public)
  - Returns service status, database type, and sanitized proxy configuration.

### 2. Comments & Giveaways
- **`POST /api/v1/comments`**
  ```json
  {
    "video_id": "84Tq-eAJIk4",
    "limit": 50,
    "remove_timeline": true
  }
  ```
- **`POST /api/v1/comments/giveaway`**
  ```json
  {
    "video_id": "84Tq-eAJIk4",
    "winner_count": 1,
    "backup_count": 2,
    "unique_users_only": true,
    "keyword_filter": "#giveaway",
    "exclude_authors": ["channel_host"]
  }
  ```

### 3. Channel Intelligence & Competitor Tracking
- **`POST /api/v1/channel`**
  ```json
  {
    "handle": "@mkbhd",
    "include_videos": true,
    "max_videos": 10
  }
  ```
- **`POST /api/v1/subscribers/track`**
  ```json
  {
    "handle": "@mkbhd"
  }
  ```
  Returns:
  ```json
  {
    "channel_id": "UCBJycsmduvYEL83R_U4JriQ",
    "channel_name": "Marques Brownlee",
    "current_subscribers": 21200000,
    "current_subscribers_text": "21.2M subscribers",
    "previous_subscribers": 21190000,
    "daily_delta": 10000,
    "direction": "up",
    "percentage_change": 0.047,
    "recorded_at": "2026-09-09T08:30:00Z"
  }
  ```
- **`GET /api/v1/subscribers/history/{channel_id}`**
  - Returns historical subscriber snapshots.

- **`POST /api/v1/competitors`**
  ```json
  {
    "handle": "@veritasium",
    "notes": "Primary science competitor"
  }
  ```
- **`GET /api/v1/competitors`**
  - Returns all watched competitors with current subscriber count and daily deltas.
- **`GET /api/v1/competitors/{channel_id}/feed`**
  - Returns competitor's latest videos, thumbnails, and views.
- **`DELETE /api/v1/competitors/{channel_id}`**
  - Deletes competitor from watch list.

### 4. Search & Video Metadata
- **`POST /api/v1/search`**
  ```json
  {
    "query": "tech review 2026",
    "limit": 20
  }
  ```
- **`POST /api/v1/video`**
  ```json
  {
    "url": "https://www.youtube.com/watch?v=84Tq-eAJIk4"
  }
  ```
