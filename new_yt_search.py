import aiohttp
import asyncio
import re
import json

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9"
}

async def get_video_details(session, video_id):
    try:
        url = f"https://www.youtube.com/watch?v={video_id}"
        async with session.get(url, params={"hl": "en", "gl": "US"}) as resp:
            text = await resp.text()

        match = re.search(r'ytInitialPlayerResponse\s*=\s*({.+?})\s*;', text, re.DOTALL)
        if not match:
            return None
            
        data = json.loads(match.group(1))
        details = data.get('videoDetails', {})
        micro = data.get('microformat', {}).get('playerMicroformatRenderer', {})
        
        return {
            "id": video_id,
            "title": details.get("title"),
            "channel": details.get("author"),
            "views": int(details.get("viewCount", 0)),
            "url": url,
            "published": micro.get("publishDate"),
            "duration": int(details.get("lengthSeconds", 0)),
            "thumbnail": details.get("thumbnail", {}).get("thumbnails", [{}])[-1].get("url")
        }
    except:
        return None

async def search_youtube(query, limit=50):
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
        async with session.get(url, params={"hl": "en", "gl": "US"}) as resp:
            text = await resp.text()
            
        match = re.search(r"ytInitialData\s*=\s*(\{.*?\});", text, re.DOTALL)
        if not match: return []
        data = json.loads(match.group(1))
        
        api_key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', text).group(1)
        client_ver = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', text).group(1)
        
        tabs = data["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"]
        video_ids = []
        token = None
        
        for item in tabs:
            if "itemSectionRenderer" in item:
                for v in item["itemSectionRenderer"]["contents"]:
                    if "videoRenderer" in v:
                        video_ids.append(v["videoRenderer"]["videoId"])
            elif "continuationItemRenderer" in item:
                token = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
        
        while token and len(video_ids) < limit:
            post_url = f"https://www.youtube.com/youtubei/v1/search?key={api_key}"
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
            
            async with session.post(post_url, json=payload) as resp:
                next_data = await resp.json()
                
            token = None
            for cmd in next_data.get("onResponseReceivedCommands", []):
                items = cmd.get("appendContinuationItemsAction", {}).get("continuationItems", [])
                for item in items:
                    if "itemSectionRenderer" in item:
                        for v in item["itemSectionRenderer"]["contents"]:
                            if "videoRenderer" in v:
                                video_ids.append(v["videoRenderer"]["videoId"])
                    elif "continuationItemRenderer" in item:
                        token = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
                        
        tasks = [get_video_details(session, vid) for vid in video_ids[:limit]]
        results = await asyncio.gather(*tasks)
        return [r for r in results if r]

if __name__ == "__main__":
    keyword = "pink floyd"
    results = asyncio.run(search_youtube(keyword, limit=50))
    print(f" {len(results)} videos found and processed")
    
    with open(f"{keyword}_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
