from fastapi import APIRouter, Depends, HTTPException, status
from app.security import verify_api_key, AuthenticatedClient
from app.schemas import CommentsRequest, CommentsResponse, GiveawayRequest, GiveawayResponse
from app.services.comments import scrape_comments, extract_video_id
from app.services.giveaway import pick_giveaway_winners

router = APIRouter(prefix="/api/v1/comments", tags=["Comments & Giveaways"])

@router.post("", response_model=CommentsResponse)
async def get_comments(
    payload: CommentsRequest,
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """
    Scrape YouTube video comments with automatic timeline/timestamp removal.
    - Strips timestamps (e.g. 01:23) into clean text if remove_timeline=True.
    - Preserves raw_text and extracted timestamps in the response.
    """
    target = payload.video_id or payload.url
    if not target:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'video_id' or 'url' must be provided."
        )
        
    video_id = extract_video_id(target)
    try:
        comments = await scrape_comments(
            video_id=video_id,
            limit=payload.limit,
            delay=payload.delay,
            remove_timeline=payload.remove_timeline
        )
        return CommentsResponse(
            video_id=video_id,
            total_scraped=len(comments),
            timeline_removed=payload.remove_timeline,
            comments=comments
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to scrape comments: {str(e)}"
        )

@router.post("/giveaway", response_model=GiveawayResponse)
async def run_giveaway(
    payload: GiveawayRequest,
    client: AuthenticatedClient = Depends(verify_api_key)
):
    """
    Pick randomized giveaway winners from YouTube comments.
    - Uses cryptographically secure random selection.
    - Deduplicates participants to 1 entry per author.
    - Supports keyword/hashtag filtering and creator exclusion.
    """
    target = payload.video_id or payload.url
    if not target:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'video_id' or 'url' must be provided."
        )
        
    video_id = extract_video_id(target)
    try:
        # Fetch the comment pool
        comments = await scrape_comments(
            video_id=video_id,
            limit=payload.scrape_limit,
            delay=0.15,
            remove_timeline=True
        )
        
        # Run fair randomized winner selection
        result = pick_giveaway_winners(
            video_id=video_id,
            comments=comments,
            winner_count=payload.winner_count,
            backup_count=payload.backup_count,
            unique_users_only=payload.unique_users_only,
            keyword_filter=payload.keyword_filter,
            exclude_authors=payload.exclude_authors
        )
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run giveaway selector: {str(e)}"
        )
