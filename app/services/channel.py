import re
import json
from typing import Optional, List, Dict, Any, Tuple
from app.services.client import http_client
from app.schemas import ChannelResponse, ChannelVideoItem

YT_INITIAL_DATA_RE = r'(?:window\s*\[\s*["\']ytInitialData["\']\s*\]|ytInitialData)\s*=\s*({.+?})\s*;\s*(?:var\s+meta|</script|\n)'

def normalize_channel_url(identifier: str) -> str:
    """Resolve an identifier into a canonical YouTube channel URL."""
    ident = identifier.strip()
    if ident.startswith("http://") or ident.startswith("https://"):
        return ident
    if ident.startswith("@"):
        return f"https://www.youtube.com/{ident}"
    if ident.startswith("UC") and len(ident) >= 20:
        return f"https://www.youtube.com/channel/{ident}"
    return f"https://www.youtube.com/@{ident}"

def parse_youtube_count(text: Optional[str]) -> Optional[int]:
    """Parse subscriber, video, or view strings like '21.2M subscribers' or '1.8K videos' into integers."""
    if not text:
        return None
    try:
        first_token = text.split()[0].replace(",", "").strip()
        multiplier = 1
        if first_token.endswith(("M", "m")):
            multiplier = 1_000_000
            first_token = first_token[:-1]
        elif first_token.endswith(("K", "k")):
            multiplier = 1_000
            first_token = first_token[:-1]
        elif first_token.endswith(("B", "b")):
            multiplier = 1_000_000_000
            first_token = first_token[:-1]
        return int(float(first_token) * multiplier)
    except Exception:
        return None

from collections import deque

def search_dict(partial: Any, search_key: str):
    queue = deque([partial])
    while queue:
        cur = queue.popleft()
        if isinstance(cur, dict):
            for k, v in cur.items():
                if k == search_key:
                    yield v
                else:
                    queue.append(v)
        elif isinstance(cur, list):
            queue.extend(cur)

def _extract_recent_videos(data: dict, max_videos: int = 10) -> List[ChannelVideoItem]:
    videos = []
    seen = set()
    queue = deque([data])

    while queue and len(videos) < max_videos:
        cur = queue.popleft()
        if isinstance(cur, dict):
            # 1. Classic videoRenderer
            if "videoRenderer" in cur:
                v = cur["videoRenderer"]
                vid_id = v.get("videoId")
                if vid_id and vid_id not in seen:
                    seen.add(vid_id)
                    title = v.get("title", {}).get("runs", [{}])[0].get("text") or v.get("title", {}).get("simpleText", "Untitled")
                    thumbs = v.get("thumbnail", {}).get("thumbnails", [])
                    thumb_url = thumbs[-1].get("url") if thumbs else f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                    views_text = v.get("viewCountText", {}).get("simpleText")
                    published_text = v.get("publishedTimeText", {}).get("simpleText")
                    duration_text = v.get("lengthText", {}).get("simpleText")

                    videos.append(ChannelVideoItem(
                        video_id=vid_id,
                        title=title,
                        thumbnail_url=thumb_url,
                        views=parse_youtube_count(views_text),
                        views_text=views_text,
                        published_text=published_text,
                        duration_text=duration_text,
                        url=f"https://www.youtube.com/watch?v={vid_id}"
                    ))
                    if len(videos) >= max_videos:
                        break

            # 2. Modern lockupViewModel (YouTube 2024/2026 format)
            if "lockupViewModel" in cur:
                lockup = cur["lockupViewModel"]
                if lockup.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
                    vid_id = lockup.get("contentId")
                    if vid_id and vid_id not in seen:
                        seen.add(vid_id)
                        meta = lockup.get("metadata", {}).get("lockupMetadataViewModel", {})
                        title = meta.get("title", {}).get("content", "Untitled")

                        views_text = None
                        published_text = None
                        rows = meta.get("metadata", {}).get("contentMetadataViewModel", {}).get("metadataRows", [])
                        for r in rows:
                            parts = [p.get("text", {}).get("content") for p in r.get("metadataParts", []) if p.get("text", {}).get("content")]
                            for part in parts:
                                if "view" in part.lower():
                                    views_text = part
                                elif "ago" in part.lower() or "streamed" in part.lower():
                                    published_text = part

                        image_sources = lockup.get("contentImage", {}).get("thumbnailViewModel", {}).get("image", {}).get("sources", [])
                        thumb_url = image_sources[-1].get("url") if image_sources else f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"

                        duration_text = None
                        overlays = lockup.get("contentImage", {}).get("thumbnailViewModel", {}).get("overlays", [])
                        for ov in overlays:
                            badges = ov.get("thumbnailBottomOverlayViewModel", {}).get("badges", [])
                            for b in badges:
                                badge_text = b.get("thumbnailBadgeViewModel", {}).get("text")
                                if badge_text and ":" in badge_text:
                                    duration_text = badge_text

                        videos.append(ChannelVideoItem(
                            video_id=vid_id,
                            title=title,
                            thumbnail_url=thumb_url,
                            views=parse_youtube_count(views_text),
                            views_text=views_text,
                            published_text=published_text,
                            duration_text=duration_text,
                            url=f"https://www.youtube.com/watch?v={vid_id}"
                        ))
                        if len(videos) >= max_videos:
                            break

            for v in cur.values():
                if isinstance(v, (dict, list)):
                    queue.append(v)
        elif isinstance(cur, list):
            queue.extend(cur)

    return videos

async def scrape_channel(identifier: str, include_videos: bool = True, max_videos: int = 10) -> ChannelResponse:
    """Scrape full channel metadata and recent uploads."""
    channel_url = normalize_channel_url(identifier)
    html = await http_client.get_text(channel_url)
    
    match = re.search(YT_INITIAL_DATA_RE, html, re.DOTALL)
    if not match:
        raise ValueError("Could not parse YouTube channel data.")
    
    data = json.loads(match.group(1))
    meta = data.get("metadata", {}).get("channelMetadataRenderer", {})
    header = data.get("header", {})
    
    channel_id = meta.get("externalId") or ""
    channel_name = meta.get("title") or ""
    description = meta.get("description")
    vanity_url = meta.get("vanityChannelUrl") or channel_url

    # Avatar & Banner
    avatar_list = meta.get("avatar", {}).get("thumbnails", [])
    avatar_url = avatar_list[-1].get("url") if avatar_list else None
    banner_renderer = header.get("c4TabbedHeaderRenderer", {}).get("banner", {})
    banner_thumbs = banner_renderer.get("thumbnails", [])
    banner_url = banner_thumbs[-1].get("url") if banner_thumbs else None

    # Handle, Subscribers, Video count from pageHeaderRenderer
    handle = None
    subscribers_text = None
    video_count_text = None

    p_header = header.get("pageHeaderRenderer", {})
    if p_header:
        content = p_header.get("content", {}).get("pageHeaderViewModel", {})
        metadata_rows = content.get("metadata", {}).get("contentMetadataViewModel", {}).get("metadataRows", [])
        for row in metadata_rows:
            parts = [p.get("text", {}).get("content") for p in row.get("metadataParts", []) if p.get("text", {}).get("content")]
            for part in parts:
                if part.startswith("@"):
                    handle = part
                elif "subscriber" in part.lower():
                    subscribers_text = part
                elif "video" in part.lower():
                    video_count_text = part

    # Fallback to c4TabbedHeaderRenderer if needed
    if not subscribers_text:
        c4 = header.get("c4TabbedHeaderRenderer", {})
        subscribers_text = c4.get("subscriberCountText", {}).get("simpleText")
        if not channel_name:
            channel_name = c4.get("title", "")

    # Fallback regex for subscriber count from raw page if not in header
    if not subscribers_text:
        sub_match = re.search(r'([\d\.]+[KMB]?\s+subscribers)', html, re.IGNORECASE)
        if sub_match:
            subscribers_text = sub_match.group(1)

    recent_videos: List[ChannelVideoItem] = []
    if include_videos:
        # Prioritize /videos tab to guarantee reverse-chronological latest uploads (Home tab features old/popular videos)
        tab_urls = []
        base_url = (vanity_url or channel_url).rstrip("/")
        if base_url.endswith("/videos"):
            tab_urls.append(base_url)
        else:
            tab_urls.append(f"{base_url}/videos")

        if channel_id:
            ch_videos_url = f"https://www.youtube.com/channel/{channel_id}/videos"
            if ch_videos_url not in tab_urls:
                tab_urls.append(ch_videos_url)

        for v_url in tab_urls:
            try:
                tab_html = await http_client.get_text(v_url)
                tab_match = re.search(YT_INITIAL_DATA_RE, tab_html, re.DOTALL)
                if tab_match:
                    tab_data = json.loads(tab_match.group(1))
                    recent_videos = _extract_recent_videos(tab_data, max_videos=max_videos)
                    if recent_videos:
                        break
            except Exception:
                continue

        # Fallback to main page if /videos tab returned no videos
        if not recent_videos:
            recent_videos = _extract_recent_videos(data, max_videos=max_videos)

    return ChannelResponse(
        channel_id=channel_id,
        name=channel_name,
        handle=handle,
        url=vanity_url,
        subscribers=parse_youtube_count(subscribers_text),
        subscribers_text=subscribers_text,
        video_count=parse_youtube_count(video_count_text),
        video_count_text=video_count_text,
        description=description,
        avatar_url=avatar_url,
        banner_url=banner_url,
        recent_videos=recent_videos
    )
