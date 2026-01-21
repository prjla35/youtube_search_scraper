import json
import re
import time
import requests

VIDEO_ID = "84Tq-eAJIk4"
LIMIT = 200

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
YOUTUBE_URL = "https://www.youtube.com/watch?v={}"

YT_CFG_RE = r"ytcfg\.set\s*\(\s*({.+?})\s*\)\s*;"
YT_INITIAL_DATA_RE = r'(?:window\s*\[\s*["\']ytInitialData["\']\s*\]|ytInitialData)\s*=\s*({.+?})\s*;\s*(?:var\s+meta|</script|\n)'


def search_dict(partial, search_key):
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


session = requests.Session()
session.headers["User-Agent"] = USER_AGENT
session.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")

resp = session.get(YOUTUBE_URL.format(VIDEO_ID))
html = resp.text

ytcfg = json.loads(re.search(YT_CFG_RE, html).group(1))
data = json.loads(re.search(YT_INITIAL_DATA_RE, html).group(1))

token = None
sort_menu = next(search_dict(data, "sortFilterSubMenuRenderer"), {}).get("subMenuItems", [])
if len(sort_menu) > 1:
    token = sort_menu[1].get("serviceEndpoint", {}).get("continuationCommand", {}).get("token")

if not token:
    for ep in search_dict(data, "continuationEndpoint"):
        if ep.get("continuationCommand", {}).get("token"):
            token = ep["continuationCommand"]["token"]
            break

comments = []

while token and len(comments) < LIMIT:
    payload = {
        "context": ytcfg["INNERTUBE_CONTEXT"],
        "continuation": token
    }

    r = session.post(
        "https://www.youtube.com/youtubei/v1/next",
        params={"key": ytcfg["INNERTUBE_API_KEY"]},
        json=payload
    )

    data = r.json()
    token = None

    for c in search_dict(data, "commentRenderer"):
        if len(comments) >= LIMIT:
            break
        comments.append({
            "id": c.get("commentId"),
            "author": c.get("authorText", {}).get("simpleText", ""),
            "text": "".join(x["text"] for x in c.get("contentText", {}).get("runs", [])),
            "published": c.get("publishedTimeText", {}).get("runs", [{}])[0].get("text", ""),
            "like_count": c.get("voteCount", {}).get("simpleText", "0"),
            "reply_count": c.get("replyCount", 0),
        })

    for p in search_dict(data, "commentEntityPayload"):
        if len(comments) >= LIMIT:
            break
        props = p.get("properties", {})
        author = p.get("author", {})
        toolbar = p.get("toolbar", {})
        
        comments.append({
            "id": props.get("commentId"),
            "author": author.get("displayName", ""),
            "text": props.get("content", {}).get("content", ""),
            "published": props.get("publishedTime", ""),
            "like_count": toolbar.get("likeCountNotliked", "0"),
            "reply_count": toolbar.get("replyCount", "0"),
        })

    for ep in search_dict(data, "continuationEndpoint"):
        cmd = ep.get("continuationCommand", {})
        if cmd.get("token") and cmd.get("request") == "CONTINUATION_REQUEST_TYPE_WATCH_NEXT":
            token = cmd["token"]
            break

    time.sleep(0.5)

seen = set()
out = []
for c in comments:
    cid = c.get("id")
    if cid and cid in seen:
        continue
    seen.add(cid)
    out.append(c)

print(f"Fetched {len(out)} comments")

with open(f"comments_{VIDEO_ID}.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)