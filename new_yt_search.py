import requests
import re
import json
import time
from concurrent.futures import ThreadPoolExecutor

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"
}

def get_video_details(video_id):
    try:
        url = f"https://www.youtube.com/watch?v={video_id}"
        resp = requests.get(url, headers=headers, params={"hl": "en"}, timeout=10)
        
        match = re.search(r'ytInitialPlayerResponse\s*=\s*({.+?})\s*;', resp.text, re.DOTALL)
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

def search_youtube(query, limit=50):
    url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
    resp = requests.get(url, headers=headers)
    
    match = re.search(r"ytInitialData\s*=\s*(\{.*?\});", resp.text, re.DOTALL)
    data = json.loads(match.group(1))
    
    api_key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', resp.text).group(1)
    version = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', resp.text).group(1)
    
    section = data["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"]
    
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(section, f, indent=2, ensure_ascii=False)
        
    video_ids = []
    token = None
    
    for item in section:
        if "itemSectionRenderer" in item:
            for v in item["itemSectionRenderer"]["contents"]:
                if "videoRenderer" in v:
                    video_ids.append(v["videoRenderer"].get("videoId"))
        elif "continuationItemRenderer" in item:
            token = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
    
    while token and len(video_ids) < limit:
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
                            if "videoRenderer" in v and len(video_ids) < limit:
                                video_ids.append(v["videoRenderer"].get("videoId"))
                    elif "continuationItemRenderer" in item:
                        token = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
    
    video_ids = [vid for vid in video_ids if vid]
    results = []
    
    with ThreadPoolExecutor(max_workers=4) as executor:
        for info in executor.map(get_video_details, video_ids):
            if info:
                results.append(info)
                
    return results

if __name__ == "__main__":
    keyword = "pink floyd"
    results = search_youtube(keyword, limit=50)
    print(f" {len(results)} videos found and processed")
    
    with open(f"{keyword}_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)