"""Script to collect 100% real live YouTube channels and videos using YOUTUBE_API_KEY."""

import os
import json
import httpx
from typing import List, Dict, Any

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

def get_api_key() -> str:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key and os.path.exists(".env.local"):
        with open(".env.local") as f:
            for line in f:
                if line.startswith("YOUTUBE_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"\'')
    if not key and os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                if line.startswith("youtube_api_key="):
                    key = line.split("=", 1)[1].strip().strip('"\'')
    return key or ""

def collect_real_youtube_data(query: str = "tech reviews", max_channels: int = 5, videos_per_channel: int = 20):
    key = get_api_key()
    if not key:
        print("Error: YOUTUBE_API_KEY missing.")
        return

    print(f"Fetching real YouTube channels for query: '{query}'...")
    url = f"{YOUTUBE_API_BASE}/search"
    params = {
        "part": "snippet",
        "q": query,
        "type": "channel",
        "maxResults": max_channels,
        "key": key
    }
    
    resp = httpx.get(url, params=params, timeout=10.0)
    resp.raise_for_status()
    items = resp.json().get("items", [])
    
    channels = []
    all_videos = []
    
    for ch_item in items:
        snippet = ch_item.get("snippet", {})
        ch_id = snippet.get("channelId")
        ch_title = snippet.get("title")
        channels.append({
            "channel_id": ch_id,
            "title": ch_title,
            "description": snippet.get("description"),
            "published_at": snippet.get("publishedAt")
        })
        print(f"  - Found Real Channel: '{ch_title}' ({ch_id})")
        
        # Fetch real videos for this channel
        v_url = f"{YOUTUBE_API_BASE}/search"
        v_params = {
            "part": "snippet",
            "channelId": ch_id,
            "type": "video",
            "order": "date",
            "maxResults": videos_per_channel,
            "key": key
        }
        v_resp = httpx.get(v_url, params=v_params, timeout=10.0)
        if v_resp.status_code == 200:
            v_items = v_resp.json().get("items", [])
            for v_item in v_items:
                v_snippet = v_item.get("snippet", {})
                vid_id = v_item.get("id", {}).get("videoId")
                if vid_id:
                    all_videos.append({
                        "video_id": vid_id,
                        "channel_id": ch_id,
                        "channel_title": ch_title,
                        "title": v_snippet.get("title"),
                        "published_at": v_snippet.get("publishedAt"),
                        "thumbnail_url": f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                    })
    
    os.makedirs("artifacts/data", exist_ok=True)
    with open("artifacts/data/real_channels.json", "w") as f:
        json.dump(channels, f, indent=2)
    with open("artifacts/data/real_videos.json", "w") as f:
        json.dump(all_videos, f, indent=2)
        
    print(f"\nSuccessfully collected {len(channels)} REAL YouTube channels and {len(all_videos)} REAL video records!")
    print("Saved to artifacts/data/real_channels.json and artifacts/data/real_videos.json.")

if __name__ == "__main__":
    collect_real_youtube_data()
