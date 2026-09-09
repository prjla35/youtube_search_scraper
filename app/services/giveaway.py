import secrets
from typing import List, Optional, Set
from app.schemas import CommentItem, GiveawayResponse

def pick_giveaway_winners(
    video_id: str,
    comments: List[CommentItem],
    winner_count: int = 1,
    backup_count: int = 0,
    unique_users_only: bool = True,
    keyword_filter: Optional[str] = None,
    exclude_authors: Optional[List[str]] = None
) -> GiveawayResponse:
    """Fairly select giveaway winners from comments using cryptographically secure randomization."""
    excluded = {a.strip().lower() for a in (exclude_authors or []) if a.strip()}
    
    # Filter by author exclusions
    pool = [c for c in comments if c.author.strip().lower() not in excluded]

    # Filter by keyword if specified
    if keyword_filter and keyword_filter.strip():
        kw = keyword_filter.strip().lower()
        pool = [c for c in pool if kw in c.raw_text.lower()]

    unique_participants_set: Set[str] = set()
    eligible_comments: List[CommentItem] = []

    if unique_users_only:
        seen_users: Set[str] = set()
        for c in pool:
            author_key = c.author.strip().lower()
            unique_participants_set.add(author_key)
            if author_key not in seen_users:
                seen_users.add(author_key)
                eligible_comments.append(c)
    else:
        for c in pool:
            unique_participants_set.add(c.author.strip().lower())
            eligible_comments.append(c)

    total_needed = winner_count + backup_count
    rng = secrets.SystemRandom()
    
    # Secure shuffle
    shuffled = eligible_comments.copy()
    rng.shuffle(shuffled)

    winners = shuffled[:min(winner_count, len(shuffled))]
    backups = shuffled[len(winners):min(total_needed, len(shuffled))]

    return GiveawayResponse(
        video_id=video_id,
        total_scraped=len(comments),
        eligible_entries=len(eligible_comments),
        unique_participants=len(unique_participants_set),
        filters_applied={
            "winner_count": winner_count,
            "backup_count": backup_count,
            "unique_users_only": unique_users_only,
            "keyword_filter": keyword_filter,
            "excluded_authors": list(excluded)
        },
        winners=winners,
        backups=backups
    )
