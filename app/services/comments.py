import re
import json
import asyncio
from typing import List, Dict, Any, Tuple, Optional
from app.services.client import http_client
from app.schemas import CommentItem

WATCH_URL = "https://www.youtube.com/watch?v={}"
COMMENTS_API_URL = "https://www.youtube.com/youtubei/v1/next"

YT_CFG_RE = r"ytcfg\.set\s*\(\s*({.+?})\s*\)\s*;"
YT_INITIAL_DATA_RE = r'(?:window\s*\[\s*["\']ytInitialData["\']\s*\]|ytInitialData)\s*=\s*({.+?})\s*;\s*(?:var\s+meta|</script|\n)'
TIMELINE_REGEX = re.compile(r'\b(?:[0-9]{1,2}:)?[0-5]?[0-9]:[0-5][0-9]\b')

def extract_video_id(video_input: str) -> str:
    """Extract YouTube video ID from various URL formats or direct ID."""
    video_input = video_input.strip()
    if len(video_input) == 11 and not ("/" in video_input or "?" in video_input):
        return video_input
        
    patterns = [
        r'(?:v=|\/v\/|youtu\.be\/|\/embed\/|\/shorts\/)([a-zA-Z0-9_-]{11})',
        r'([a-zA-Z0-9_-]{11})'
    ]
    for pattern in patterns:
        match = re.search(pattern, video_input)
        if match:
            return match.group(1)
    return video_input

def clean_timeline(text: str) -> Tuple[str, List[str]]:
    """Remove video timeline timestamps (e.g. 01:23, 1:02:45) and normalize whitespace."""
    timestamps = TIMELINE_REGEX.findall(text)
    cleaned = TIMELINE_REGEX.sub('', text)
    # Collapse multiple consecutive spaces and fix trailing punctuation spaces
    cleaned = re.sub(r'[ \t]{2,}', ' ', cleaned)
    cleaned = re.sub(r' \n', '\n', cleaned)
    cleaned = cleaned.strip()
    return cleaned, timestamps

def search_dict(partial: Any, search_key: str):
    stack = [partial]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                if k == search_key:
                    yield v
                else:
                    stack.append(v)
        elif isinstance(cur, list):
            stack.extend(cur)

def _read_initial_data(html: str) -> Tuple[dict, dict]:
    config_match = re.search(YT_CFG_RE, html)
    data_match = re.search(YT_INITIAL_DATA_RE, html)
    if not config_match or not data_match:
        raise ValueError("Could not find YouTube page configuration or initial data.")
    return json.loads(config_match.group(1)), json.loads(data_match.group(1))

def _get_initial_token(data: dict) -> Optional[str]:
    sort_menu = next(search_dict(data, "sortFilterSubMenuRenderer"), {})
    menu_items = sort_menu.get("subMenuItems", [])
    if len(menu_items) > 1:
        token = menu_items[1].get("serviceEndpoint", {}).get("continuationCommand", {}).get("token")
        if token:
            return token

    for endpoint in search_dict(data, "continuationEndpoint"):
        token = endpoint.get("continuationCommand", {}).get("token")
        if token:
            return token
    return None

def _get_next_token(data: dict) -> Optional[str]:
    for endpoint in search_dict(data, "continuationEndpoint"):
        command = endpoint.get("continuationCommand", {})
        if command.get("request") == "CONTINUATION_REQUEST_TYPE_WATCH_NEXT":
            return command.get("token")
    return None

def _extract_comment_from_renderer(comment: dict, remove_timeline: bool) -> CommentItem:
    raw_text = "".join(run.get("text", "") for run in comment.get("contentText", {}).get("runs", []))
    cleaned_text, timestamps = clean_timeline(raw_text)
    return CommentItem(
        id=comment.get("commentId"),
        author=comment.get("authorText", {}).get("simpleText", ""),
        text=cleaned_text if remove_timeline else raw_text,
        raw_text=raw_text,
        timestamps=timestamps,
        published=comment.get("publishedTimeText", {}).get("runs", [{}])[0].get("text", "") if comment.get("publishedTimeText", {}).get("runs") else "",
        like_count=str(comment.get("voteCount", {}).get("simpleText", "0")),
        reply_count=comment.get("replyCount", 0)
    )

def _extract_comment_from_entity(entity: dict, remove_timeline: bool) -> CommentItem:
    properties = entity.get("properties", {})
    author = entity.get("author", {})
    toolbar = entity.get("toolbar", {})
    raw_text = properties.get("content", {}).get("content", "")
    cleaned_text, timestamps = clean_timeline(raw_text)
    return CommentItem(
        id=properties.get("commentId"),
        author=author.get("displayName", ""),
        text=cleaned_text if remove_timeline else raw_text,
        raw_text=raw_text,
        timestamps=timestamps,
        published=properties.get("publishedTime", ""),
        like_count=str(toolbar.get("likeCountNotliked", "0")),
        reply_count=str(toolbar.get("replyCount", "0"))
    )

def _get_comments_from_data(data: dict, remove_timeline: bool) -> List[CommentItem]:
    comments = []
    for c in search_dict(data, "commentRenderer"):
        comments.append(_extract_comment_from_renderer(c, remove_timeline))
    for e in search_dict(data, "commentEntityPayload"):
        comments.append(_extract_comment_from_entity(e, remove_timeline))
    return comments

async def scrape_comments(video_id: str, limit: int = 100, delay: float = 0.2, remove_timeline: bool = True) -> List[CommentItem]:
    """Asynchronously scrape YouTube video comments up to the requested limit."""
    html = await http_client.get_text(WATCH_URL.format(video_id))
    ytcfg, data = _read_initial_data(html)
    token = _get_initial_token(data)
    
    comments: List[CommentItem] = []
    seen_ids = set()

    def add_unique(new_comments: List[CommentItem]):
        for c in new_comments:
            if c.id and c.id in seen_ids:
                continue
            if c.id:
                seen_ids.add(c.id)
            comments.append(c)

    # First page comments
    initial_comments = _get_comments_from_data(data, remove_timeline)
    add_unique(initial_comments)

    api_key = ytcfg.get("INNERTUBE_API_KEY")
    innertube_context = ytcfg.get("INNERTUBE_CONTEXT", {})

    while token and len(comments) < limit:
        if delay > 0:
            await asyncio.sleep(delay)
            
        payload = {
            "context": innertube_context,
            "continuation": token
        }
        
        post_url = f"{COMMENTS_API_URL}?key={api_key}"
        try:
            next_data = await http_client.post_json(post_url, json_data=payload)
            page_comments = _get_comments_from_data(next_data, remove_timeline)
            add_unique(page_comments)
            token = _get_next_token(next_data)
        except Exception:
            break

    return comments[:limit]
