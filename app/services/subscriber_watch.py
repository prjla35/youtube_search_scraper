from datetime import datetime, timezone
from typing import List, Optional
from app.database import db
from app.services.channel import scrape_channel
from app.schemas import SubscriberWatchResponse, SubscriberHistoryItem, SubscriberHistoryResponse

async def track_subscribers(identifier: str) -> SubscriberWatchResponse:
    """Scrape channel, record daily snapshot, and compute daily up/down delta."""
    channel = await scrape_channel(identifier, include_videos=False)
    
    current_subs = channel.subscribers or 0
    now_iso = datetime.now(timezone.utc).isoformat()

    # Query the most recent past snapshot for this channel
    query_last = """
    SELECT subscriber_count, subscriber_text, recorded_at 
    FROM subscriber_snapshots 
    WHERE channel_id = ? 
    ORDER BY recorded_at DESC, id DESC 
    LIMIT 1
    """
    last_row = await db.fetch_one(query_last, channel.channel_id)

    previous_subs = None
    last_snapshot_at = None
    delta = None
    direction = "initial"
    pct_change = None

    if last_row:
        previous_subs = int(last_row["subscriber_count"])
        last_snapshot_at = str(last_row["recorded_at"])
        delta = current_subs - previous_subs
        
        if delta > 0:
            direction = "up"
        elif delta < 0:
            direction = "down"
        else:
            direction = "unchanged"

        if previous_subs > 0:
            pct_change = round((delta / previous_subs) * 100, 3)
        else:
            pct_change = 0.0

    # Insert current snapshot
    insert_query = """
    INSERT INTO subscriber_snapshots (channel_id, subscriber_count, subscriber_text, video_count, recorded_at)
    VALUES (?, ?, ?, ?, ?)
    """
    await db.execute(
        insert_query,
        channel.channel_id,
        current_subs,
        channel.subscribers_text or str(current_subs),
        channel.video_count or 0,
        now_iso
    )

    return SubscriberWatchResponse(
        channel_id=channel.channel_id,
        channel_name=channel.name,
        handle=channel.handle,
        current_subscribers=current_subs,
        current_subscribers_text=channel.subscribers_text or f"{current_subs:,} subscribers",
        previous_subscribers=previous_subs,
        daily_delta=delta,
        direction=direction,
        percentage_change=pct_change,
        last_snapshot_at=last_snapshot_at,
        recorded_at=now_iso
    )

async def get_subscriber_history(channel_id: str, limit: int = 30) -> SubscriberHistoryResponse:
    """Retrieve historical subscriber count snapshots for trend analysis."""
    query = """
    SELECT subscriber_count, subscriber_text, video_count, recorded_at 
    FROM subscriber_snapshots 
    WHERE channel_id = ? 
    ORDER BY recorded_at DESC, id DESC 
    LIMIT ?
    """
    rows = await db.fetch_all(query, channel_id, limit)
    
    snapshots = [
        SubscriberHistoryItem(
            subscriber_count=r["subscriber_count"],
            subscriber_text=r.get("subscriber_text"),
            video_count=r.get("video_count"),
            recorded_at=str(r["recorded_at"])
        )
        for r in rows
    ]
    
    return SubscriberHistoryResponse(
        channel_id=channel_id,
        total_snapshots=len(snapshots),
        snapshots=snapshots
    )
