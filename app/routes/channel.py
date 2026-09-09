from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.security import verify_api_key, AuthenticatedClient
from app.schemas import ChannelRequest, ChannelResponse
from app.services.channel import scrape_channel

router = APIRouter(prefix="/api/v1/channel", tags=["Channel Data"])

@router.post("", response_model=ChannelResponse)
async def get_channel_data(
    payload: ChannelRequest,
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """
    Scrape full channel data:
    - Subscriber count (numeric & formatted)
    - Total video count (numeric & formatted)
    - Channel name, handle, description, avatar & banner
    - Latest uploaded videos
    """
    identifier = payload.channel_url or payload.handle or payload.channel_id
    if not identifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must provide 'channel_url', 'handle', or 'channel_id'."
        )
        
    try:
        data = await scrape_channel(
            identifier=identifier,
            include_videos=payload.include_videos,
            max_videos=payload.max_videos
        )
        return data
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to scrape channel data: {str(e)}"
        )

@router.get("", response_model=ChannelResponse)
async def get_channel_by_query(
    identifier: str = Query(..., description="Channel URL, @handle, or channel ID"),
    include_videos: bool = Query(True, description="Whether to include recent uploads"),
    max_videos: int = Query(10, ge=1, le=50),
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """GET variant to easily retrieve channel data via URL query parameters."""
    try:
        data = await scrape_channel(
            identifier=identifier,
            include_videos=include_videos,
            max_videos=max_videos
        )
        return data
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to scrape channel data: {str(e)}"
        )
