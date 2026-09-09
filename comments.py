import json
import re
import time

import requests

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
WATCH_URL = "https://www.youtube.com/watch?v={}"
COMMENTS_API_URL = "https://www.youtube.com/youtubei/v1/next"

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

def get_session():
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    session.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")
    return session


def _read_initial_data(html):
    config_match = re.search(YT_CFG_RE, html)
    data_match = re.search(YT_INITIAL_DATA_RE, html)
    if not config_match or not data_match:
        raise ValueError("Could not find YouTube page configuration")
    return json.loads(config_match.group(1)), json.loads(data_match.group(1))


def _get_initial_token(data):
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


def _comment_from_renderer(comment):
    return {
        "id": comment.get("commentId"),
        "author": comment.get("authorText", {}).get("simpleText", ""),
        "text": "".join(run.get("text", "") for run in comment.get("contentText", {}).get("runs", [])),
        "published": comment.get("publishedTimeText", {}).get("runs", [{}])[0].get("text", ""),
        "like_count": comment.get("voteCount", {}).get("simpleText", "0"),
        "reply_count": comment.get("replyCount", 0),
    }


def _comment_from_entity(entity):
    properties = entity.get("properties", {})
    author = entity.get("author", {})
    toolbar = entity.get("toolbar", {})
    return {
        "id": properties.get("commentId"),
        "author": author.get("displayName", ""),
        "text": properties.get("content", {}).get("content", ""),
        "published": properties.get("publishedTime", ""),
        "like_count": toolbar.get("likeCountNotliked", "0"),
        "reply_count": toolbar.get("replyCount", "0"),
    }


def _get_comments(data):
    comments = [_comment_from_renderer(comment) for comment in search_dict(data, "commentRenderer")]
    comments.extend(_comment_from_entity(entity) for entity in search_dict(data, "commentEntityPayload"))
    return comments


def _get_next_token(data):
    for endpoint in search_dict(data, "continuationEndpoint"):
        command = endpoint.get("continuationCommand", {})
        if command.get("request") == "CONTINUATION_REQUEST_TYPE_WATCH_NEXT":
            return command.get("token")
    return None


def _deduplicate_comments(comments):
    seen = set()
    unique_comments = []
    for comment in comments:
        comment_id = comment.get("id")
        if comment_id and comment_id in seen:
            continue
        if comment_id:
            seen.add(comment_id)
        unique_comments.append(comment)
    return unique_comments


def get_comments(video_id, limit=200, delay=0.5, session=None):
    session = session or get_session()
    response = session.get(WATCH_URL.format(video_id))
    response.raise_for_status()
    ytcfg, data = _read_initial_data(response.text)
    token = _get_initial_token(data)
    comments = []

    while token and len(comments) < limit:
        payload = {
            "context": ytcfg["INNERTUBE_CONTEXT"],
            "continuation": token
        }

        response = session.post(
            COMMENTS_API_URL,
            params={"key": ytcfg["INNERTUBE_API_KEY"]},
            json=payload
        )
        response.raise_for_status()
        data = response.json()
        comments.extend(_get_comments(data))
        token = _get_next_token(data)
        time.sleep(delay)

    return _deduplicate_comments(comments)[:limit]


if __name__ == "__main__":
    video_id = "NQaBnoqNEUs"
    comments = get_comments(video_id)
    print(f"Fetched {len(comments)} comments")
    with open(f"comments_{video_id}.json", "w", encoding="utf-8") as output_file:
        json.dump(comments, output_file, ensure_ascii=False, indent=2)