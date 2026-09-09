import re
import json
import asyncio
from typing import List, Optional, Dict, Any
from app.services.client import http_client
from app.services.comments import extract_video_id
from app.schemas import VideoMetadataResponse

SEARCH_URL = "https://www.youtube.com/results?search_query={}"
WATCH_URL = "https://www.youtube.com/watch?v={}"
SEARCH_API_URL = "https://www.youtube.com/youtubei/v1/search"

async def get_video_details(video_id_or_url: str) -> Optional[VideoMetadataResponse]:
    """Fetch video metadata and player response details."""
    video_id = extract_video_id(video_id_or_url)
    try:
        url = WATCH_URL.format(video_id)
        text = await http_client.get_text(url, params={"hl": "en", "gl": "US"})

        match = re.search(r'ytInitialPlayerResponse\s*=\s*({.+?})\s*;', text, re.DOTALL)
        if not match:
            # Fallback: search ytInitialData
            data_match = re.search(r'ytInitialData\s*=\s*(\{.*?\});', text, re.DOTALL)
            if not data_match:
                return None
            data = json.loads(data_match.group(1))
            return VideoMetadataResponse(id=video_id, url=url)

        data = json.loads(match.group(1))
        details = data.get('videoDetails', {})
        micro = data.get('microformat', {}).get('playerMicroformatRenderer', {})
        thumbnails = details.get('thumbnail', {}).get('thumbnails', [])
        thumb_url = thumbnails[-1].get('url') if thumbnails else f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"

        return VideoMetadataResponse(
            id=video_id,
            title=details.get("title"),
            channel=details.get("author"),
            views=int(details.get("viewCount", 0)) if details.get("viewCount") else None,
            url=url,
            published=micro.get("publishDate"),
            duration=int(details.get("lengthSeconds", 0)) if details.get("lengthSeconds") else None,
            thumbnail=thumb_url
        )
    except Exception:
        return None

async def search_youtube(query: str, limit: int = 20) -> List[VideoMetadataResponse]:
    """Asynchronously search YouTube and fetch rich metadata for results."""
    encoded_query = query.replace(' ', '+')
    url = SEARCH_URL.format(encoded_query)
    text = await http_client.get_text(url, params={"hl": "en", "gl": "US"})

    match = re.search(r"ytInitialData\s*=\s*(\{.*?\});", text, re.DOTALL)
    if not match:
        return []
    data = json.loads(match.group(1))

    api_key_match = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', text)
    client_ver_match = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', text)
    api_key = api_key_match.group(1) if api_key_match else None
    client_ver = client_ver_match.group(1) if client_ver_match else "2.20240101.00.00"

    video_ids: List[str] = []
    token: Optional[str] = None

    try:
        tabs = data["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"]
        for item in tabs:
            if "itemSectionRenderer" in item:
                for v in item["itemSectionRenderer"]["contents"]:
                    if "videoRenderer" in v:
                        vid = v["videoRenderer"].get("videoId")
                        if vid and vid not in video_ids:
                            video_ids.append(vid)
            elif "continuationItemRenderer" in item:
                token = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
    except Exception:
        # Fallback regex for video IDs in search page
        vids = re.findall(r'"videoId":"([a-zA-Z0-9_-]{11})"', text)
        for vid in vids:
            if vid not in video_ids:
                video_ids.append(vid)

    # Continue with InnerTube search if limit not reached
    while token and len(video_ids) < limit and api_key:
        post_url = f"{SEARCH_API_URL}?key={api_key}"
        payload = {
            "context": {
                "client": {
                    "clientName": "WEB",
                    "clientVersion": client_ver,
                    "hl": "en",
                    "gl": "US"
                }
            },
            "continuation": token
        }
        try:
            next_data = await http_client.post_json(post_url, json_data=payload)
            token = None
            for cmd in next_data.get("onResponseReceivedCommands", []):
                items = cmd.get("appendContinuationItemsAction", {}).get("continuationItems", [])
                for item in items:
                    if "itemSectionRenderer" in item:
                        for v in item["itemSectionRenderer"]["contents"]:
                            if "videoRenderer" in v:
                                vid = v["videoRenderer"].get("videoId")
                                if vid and vid not in video_ids:
                                    video_ids.append(vid)
                    elif "continuationItemRenderer" in item:
                        token = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
        except Exception:
            break

    # Gather enriched video details in parallel
    targets = video_ids[:limit]
    tasks = [get_video_details(vid) for vid in targets]
    details = await asyncio.gather(*tasks, return_exceptions=True)

    results = []
    for item in details:
        if isinstance(item, VideoMetadataResponse):
            results.append(item)
    return results
