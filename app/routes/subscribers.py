from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.security import verify_api_key, AuthenticatedClient
from app.schemas import SubscriberTrackRequest, SubscriberWatchResponse, SubscriberHistoryResponse
from app.services.subscriber_watch import track_subscribers, get_subscriber_history

router = APIRouter(prefix="/api/v1/subscribers", tags=["Subscriber Watch"])

@router.post("/track", response_model=SubscriberWatchResponse)
async def track_channel_subscribers(
    payload: SubscriberTrackRequest,
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """
    Check channel subscriber count, store daily snapshot, and compute daily up/down delta:
    - Returns daily_delta (e.g. +10,000 or -5,000)
    - Returns direction ('up', 'down', 'unchanged', or 'initial')
    - Returns percentage_change
    """
    identifier = payload.channel_url or payload.handle or payload.channel_id
    if not identifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must provide 'channel_url', 'handle', or 'channel_id'."
        )
        
    try:
        return await track_subscribers(identifier)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to track subscribers: {str(e)}"
        )

@router.get("/history/{channel_id}", response_model=SubscriberHistoryResponse)
async def get_history(
    channel_id: str,
    limit: int = Query(30, ge=1, le=365, description="Max historical snapshots"),
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """Retrieve historical subscriber count snapshots for graphing trends."""
    try:
        return await get_subscriber_history(channel_id, limit=limit)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch subscriber history: {str(e)}"
        )
