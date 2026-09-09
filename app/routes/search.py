from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.security import verify_api_key, AuthenticatedClient
from app.schemas import SearchRequest, SearchResponse, VideoMetadataRequest, VideoMetadataResponse
from app.services.search import search_youtube, get_video_details

router = APIRouter(prefix="/api/v1", tags=["Search & Metadata"])

@router.post("/search", response_model=SearchResponse)
async def search(
    payload: SearchRequest,
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """Search YouTube videos asynchronously by keyword."""
    try:
        results = await search_youtube(query=payload.query, limit=payload.limit)
        return SearchResponse(query=payload.query, count=len(results), results=results)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"YouTube search failed: {str(e)}"
        )

@router.post("/video", response_model=VideoMetadataResponse)
async def get_video(
    payload: VideoMetadataRequest,
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """
    Get detailed video metadata (title, channel, views, published date, duration, thumbnail).
    Compatible with ThumbJudge youtube-metadata requirements.
    """
    target = payload.video_id or payload.url
    if not target:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'url' or 'video_id' must be provided."
        )
        
    result = await get_video_details(target)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Video not found or could not parse player details."
        )
    return result

@router.get("/video", response_model=VideoMetadataResponse)
async def get_video_by_query(
    url: str = Query(None, description="YouTube video URL or 11-char ID"),
    video_id: str = Query(None, description="11-char video ID"),
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """GET variant for retrieving video metadata."""
    target = video_id or url
    if not target:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'url' or 'video_id' query parameter must be provided."
        )
    result = await get_video_details(target)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Video not found or could not parse player details."
        )
    return result
