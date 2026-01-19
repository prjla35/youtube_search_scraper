import requests
import re
import json
import time

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"
}

def search_youtube(query, limit=20):
    url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
    resp = requests.get(url, headers=headers)
    
    match = re.search(r"ytInitialData\s*=\s*(\{.*?\});", resp.text, re.DOTALL)
    data = json.loads(match.group(1))
    
    api_key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', resp.text).group(1)
    version = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', resp.text).group(1)
    
    section = data["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"]
    videos = []
    token = None
    
    for item in section:
        if "itemSectionRenderer" in item:
            for v in item["itemSectionRenderer"]["contents"]:
                if "videoRenderer" in v:
                    vid = v["videoRenderer"]
                    videos.append({
                        "id": vid.get("videoId"),
                        "title": vid.get("title", {}).get("runs", [{}])[0].get("text"),
                        "channel": vid.get("ownerText", {}).get("runs", [{}])[0].get("text"),
                        "views": vid.get("viewCountText", {}).get("simpleText"),
                        "url": f"https://youtube.com/watch?v={vid.get('videoId')}",
                        "published": vid.get("publishedTimeText", {}).get("simpleText"),
                        "duration": vid.get("lengthText", {}).get("simpleText"),
                        "verified": any(
                            badge.get("metadataBadgeRenderer", {}).get("icon", {}).get("iconType") == "CHECK_CIRCLE_THICK"
                            for badge in vid.get("ownerBadges", [])
                        ),
                        "thumbnail": vid.get("thumbnail", {}).get("thumbnails", [{}])[-1].get("url"),
                    })
        elif "continuationItemRenderer" in item:
            token = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
    
    while token and len(videos) < limit:
        time.sleep(1)
        
        resp = requests.post(
            f"https://www.youtube.com/youtubei/v1/search?key={api_key}",
            json={"context": {"client": {"clientName": "WEB", "clientVersion": version}}, "continuation": token},
            headers=headers
        )
        next_data = resp.json()
        token = None
        for cmd in next_data.get("onResponseReceivedCommands", []):
            if "appendContinuationItemsAction" in cmd:
                for item in cmd["appendContinuationItemsAction"].get("continuationItems", []):
                    if "itemSectionRenderer" in item:
                        for v in item["itemSectionRenderer"]["contents"]:
                            if "videoRenderer" in v and len(videos) < limit:
                                vid = v["videoRenderer"]
                                videos.append({
                                    "id": vid.get("videoId"),
                                    "title": vid.get("title", {}).get("runs", [{}])[0].get("text"),
                                    "channel": vid.get("ownerText", {}).get("runs", [{}])[0].get("text"),
                                    "views": vid.get("viewCountText", {}).get("simpleText"),
                                    "url": f"https://youtube.com/watch?v={vid.get('videoId')}",
                                    "published": vid.get("publishedTimeText", {}).get("simpleText"),
                                    "duration": vid.get("lengthText", {}).get("simpleText"),
                                    "verified": any(
                                        badge.get("metadataBadgeRenderer", {}).get("icon", {}).get("iconType") == "CHECK_CIRCLE_THICK"
                                        for badge in vid.get("ownerBadges", [])
                                    ),
                                    "thumbnail": vid.get("thumbnail", {}).get("thumbnails", [{}])[-1].get("url"),
                                })
                    elif "continuationItemRenderer" in item:
                        token = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
    
    return videos

if __name__ == "__main__":
    results = search_youtube("yann lecun", limit=55)
    print(f" {len(results)} videos")
    
    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
