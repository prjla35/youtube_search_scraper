from typing import Optional, List, Dict, Any, Union
from pydantic import BaseModel, Field

# --- Health Schema ---
class HealthResponse(BaseModel):
    status: str
    timestamp: str
    proxy: Dict[str, Any]
    database: str
    version: str = "1.0.0"

# --- Video Metadata Schemas ---
class VideoMetadataRequest(BaseModel):
    url: Optional[str] = Field(None, description="YouTube video URL")
    video_id: Optional[str] = Field(None, description="YouTube 11-char video ID")

class VideoMetadataResponse(BaseModel):
    id: str
    title: Optional[str] = None
    channel: Optional[str] = None
    views: Optional[int] = None
    url: str
    published: Optional[str] = None
    duration: Optional[int] = None
    thumbnail: Optional[str] = None

# --- Search Schemas ---
class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Keyword or search phrase")
    limit: int = Field(default=20, ge=1, le=100, description="Max video results to return")

class SearchResponse(BaseModel):
    query: str
    count: int
    results: List[VideoMetadataResponse]

# --- Comments Schemas ---
class CommentsRequest(BaseModel):
    video_id: Optional[str] = Field(None, description="YouTube video ID")
    url: Optional[str] = Field(None, description="YouTube video URL")
    limit: int = Field(default=100, ge=1, le=1000, description="Max comments to scrape")
    delay: float = Field(default=0.2, ge=0.0, le=3.0, description="Polite delay between continuation pages")
    remove_timeline: bool = Field(default=True, description="Whether to strip timestamps (e.g. 01:23) from text")

class CommentItem(BaseModel):
    id: Optional[str] = None
    author: str
    text: str
    raw_text: str
    timestamps: List[str] = []
    published: str
    like_count: str
    reply_count: Union[int, str] = 0

class CommentsResponse(BaseModel):
    video_id: str
    total_scraped: int
    timeline_removed: bool
    comments: List[CommentItem]

# --- Giveaway Schemas ---
class GiveawayRequest(BaseModel):
    video_id: Optional[str] = None
    url: Optional[str] = None
    winner_count: int = Field(default=1, ge=1, le=50, description="Number of primary winners")
    backup_count: int = Field(default=0, ge=0, le=20, description="Number of standby/backup winners")
    unique_users_only: bool = Field(default=True, description="Only 1 entry per author name")
    keyword_filter: Optional[str] = Field(None, description="Optional required substring/hashtag")
    exclude_authors: List[str] = Field(default_factory=list, description="Author usernames to exclude (e.g. creator)")
    scrape_limit: int = Field(default=300, ge=1, le=2000, description="Max comments to fetch for the pool")

class GiveawayResponse(BaseModel):
    video_id: str
    total_scraped: int
    eligible_entries: int
    unique_participants: int
    filters_applied: Dict[str, Any]
    winners: List[CommentItem]
    backups: List[CommentItem]

# --- Channel Schemas ---
class ChannelVideoItem(BaseModel):
    video_id: str
    title: str
    thumbnail_url: Optional[str] = None
    views: Optional[int] = None
    views_text: Optional[str] = None
    published_text: Optional[str] = None
    duration_text: Optional[str] = None
    url: str

class ChannelRequest(BaseModel):
    channel_url: Optional[str] = None
    handle: Optional[str] = None
    channel_id: Optional[str] = None
    include_videos: bool = True
    max_videos: int = Field(default=10, ge=1, le=50)

class ChannelResponse(BaseModel):
    channel_id: str
    name: str
    handle: Optional[str] = None
    url: str
    subscribers: Optional[int] = None
    subscribers_text: Optional[str] = None
    video_count: Optional[int] = None
    video_count_text: Optional[str] = None
    description: Optional[str] = None
    avatar_url: Optional[str] = None
    banner_url: Optional[str] = None
    recent_videos: List[ChannelVideoItem] = []

# --- Subscriber Watch Schemas ---
class SubscriberTrackRequest(BaseModel):
    channel_url: Optional[str] = None
    handle: Optional[str] = None
    channel_id: Optional[str] = None

class SubscriberWatchResponse(BaseModel):
    channel_id: str
    channel_name: str
    handle: Optional[str] = None
    current_subscribers: int
    current_subscribers_text: str
    previous_subscribers: Optional[int] = None
    daily_delta: Optional[int] = None
    direction: str = "initial"  # "up", "down", "unchanged", "initial"
    percentage_change: Optional[float] = None
    last_snapshot_at: Optional[str] = None
    recorded_at: str

class SubscriberHistoryItem(BaseModel):
    subscriber_count: int
    subscriber_text: Optional[str] = None
    video_count: Optional[int] = None
    recorded_at: str

class SubscriberHistoryResponse(BaseModel):
    channel_id: str
    total_snapshots: int
    snapshots: List[SubscriberHistoryItem]

# --- Competitor Schemas ---
class CompetitorAddRequest(BaseModel):
    channel_url: Optional[str] = None
    handle: Optional[str] = None
    channel_id: Optional[str] = None
    notes: Optional[str] = None

class CompetitorItem(BaseModel):
    id: int
    channel_id: str
    channel_name: str
    handle: Optional[str] = None
    custom_url: Optional[str] = None
    avatar_url: Optional[str] = None
    current_subscribers: Optional[int] = None
    subscriber_text: Optional[str] = None
    daily_delta: Optional[int] = None
    direction: Optional[str] = None
    notes: Optional[str] = None
    created_at: str

class CompetitorListResponse(BaseModel):
    total: int
    competitors: List[CompetitorItem]

class CompetitorFeedResponse(BaseModel):
    channel_id: str
    channel_name: str
    recent_videos: List[ChannelVideoItem]
