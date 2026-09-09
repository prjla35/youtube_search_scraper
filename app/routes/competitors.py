from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.database import db
from app.security import verify_api_key, AuthenticatedClient
from app.schemas import (
    CompetitorAddRequest, CompetitorItem, CompetitorListResponse,
    CompetitorFeedResponse
)
from app.services.channel import scrape_channel
from app.services.subscriber_watch import track_subscribers

router = APIRouter(prefix="/api/v1/competitors", tags=["Competitors Watch List"])

@router.post("", response_model=CompetitorItem)
async def add_competitor(
    payload: CompetitorAddRequest,
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """Add a rival YouTube channel to your competitor watch list."""
    identifier = payload.channel_url or payload.handle or payload.channel_id
    if not identifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must provide 'channel_url', 'handle', or 'channel_id'."
        )

    # Scrape channel info to obtain canonical ID and name
    try:
        channel = await scrape_channel(identifier, include_videos=False)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not resolve competitor channel: {str(e)}"
        )

    # Insert or update in database
    existing = await db.fetch_one(
        "SELECT id FROM competitor_channels WHERE channel_id = ?",
        channel.channel_id
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    if existing:
        await db.execute(
            "UPDATE competitor_channels SET channel_name = ?, handle = ?, custom_url = ?, avatar_url = ?, notes = ?, updated_at = ? WHERE channel_id = ?",
            channel.name, channel.handle, channel.url, channel.avatar_url, payload.notes, now_iso, channel.channel_id
        )
        comp_id = existing["id"]
    else:
        await db.execute(
            "INSERT INTO competitor_channels (channel_id, channel_name, handle, custom_url, avatar_url, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            channel.channel_id, channel.name, channel.handle, channel.url, channel.avatar_url, payload.notes, now_iso, now_iso
        )
        saved = await db.fetch_one("SELECT id FROM competitor_channels WHERE channel_id = ?", channel.channel_id)
        comp_id = saved["id"] if saved else 1

    # Record initial subscriber snapshot
    track_result = await track_subscribers(channel.channel_id)

    return CompetitorItem(
        id=comp_id,
        channel_id=channel.channel_id,
        channel_name=channel.name,
        handle=channel.handle,
        custom_url=channel.url,
        avatar_url=channel.avatar_url,
        current_subscribers=track_result.current_subscribers,
        subscriber_text=track_result.current_subscribers_text,
        daily_delta=track_result.daily_delta,
        direction=track_result.direction,
        notes=payload.notes,
        created_at=now_iso
    )

@router.get("", response_model=CompetitorListResponse)
async def list_competitors(client: AuthenticatedClient = Depends(verify_api_key)):
    """List all watched competitors with their latest subscriber metrics and daily deltas."""
    query = """
    SELECT id, channel_id, channel_name, handle, custom_url, avatar_url, notes, created_at
    FROM competitor_channels
    ORDER BY created_at DESC
    """
    rows = await db.fetch_all(query)
    competitors = []

    for r in rows:
        ch_id = r["channel_id"]
        # Fetch the two latest snapshots to determine current subs and daily delta
        snaps = await db.fetch_all(
            "SELECT subscriber_count, subscriber_text FROM subscriber_snapshots WHERE channel_id = ? ORDER BY recorded_at DESC, id DESC LIMIT 2",
            ch_id
        )
        current_subs = None
        sub_text = None
        delta = None
        direction = None

        if len(snaps) >= 1:
            current_subs = snaps[0]["subscriber_count"]
            sub_text = snaps[0].get("subscriber_text")
        if len(snaps) >= 2:
            delta = snaps[0]["subscriber_count"] - snaps[1]["subscriber_count"]
            direction = "up" if delta > 0 else "down" if delta < 0 else "unchanged"

        competitors.append(CompetitorItem(
            id=r["id"],
            channel_id=ch_id,
            channel_name=r["channel_name"],
            handle=r.get("handle"),
            custom_url=r.get("custom_url"),
            avatar_url=r.get("avatar_url"),
            current_subscribers=current_subs,
            subscriber_text=sub_text,
            daily_delta=delta,
            direction=direction,
            notes=r.get("notes"),
            created_at=str(r["created_at"])
        ))

    return CompetitorListResponse(total=len(competitors), competitors=competitors)

@router.delete("/{channel_id}")
async def delete_competitor(channel_id: str, client: AuthenticatedClient = Depends(verify_api_key)):
    """Remove a channel from the competitor watch list."""
    await db.execute("DELETE FROM competitor_channels WHERE channel_id = ?", channel_id)
    return {"status": "deleted", "channel_id": channel_id}

@router.get("/{channel_id}/feed", response_model=CompetitorFeedResponse)
async def get_competitor_feed(
    channel_id: str,
    max_videos: int = Query(10, ge=1, le=30),
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """Retrieve competitor's recent uploads (titles, thumbnails, views) for feed comparison."""
    try:
        channel = await scrape_channel(channel_id, include_videos=True, max_videos=max_videos)
        return CompetitorFeedResponse(
            channel_id=channel.channel_id,
            channel_name=channel.name,
            recent_videos=channel.recent_videos
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch competitor feed: {str(e)}"
        )

@router.post("/refresh")
async def refresh_all_competitors(client: AuthenticatedClient = Depends(verify_api_key)):
    """Refresh subscriber stats for all watched competitors."""
    rows = await db.fetch_all("SELECT channel_id FROM competitor_channels")
    results = []
    for r in rows:
        try:
            res = await track_subscribers(r["channel_id"])
            results.append({"channel_id": r["channel_id"], "status": "success", "delta": res.daily_delta})
        except Exception as e:
            results.append({"channel_id": r["channel_id"], "status": "failed", "error": str(e)})
    return {"refreshed": len(results), "details": results}
