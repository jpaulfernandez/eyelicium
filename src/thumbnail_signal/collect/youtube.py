"""Live YouTube Data API v3 collector module."""

import os
import httpx
from typing import Dict, Any, List

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

def get_api_key() -> str:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key and os.path.exists(".env.local"):
        with open(".env.local") as f:
            for line in f:
                if line.startswith("YOUTUBE_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"\'')
    if not key:
        raise ValueError("YOUTUBE_API_KEY missing")
    return key

def search_channels(query: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Real live call to YouTube search API."""
    key = get_api_key()
    url = f"{YOUTUBE_API_BASE}/search"
    params = {
        "part": "snippet",
        "q": query,
        "type": "channel",
        "maxResults": max_results,
        "key": key
    }
    resp = httpx.get(url, params=params, timeout=10.0)
    resp.raise_for_status()
    data = resp.json()
    
    channels = []
    for item in data.get("items", []):
        snippet = item.get("snippet", {})
        channels.append({
            "channel_id": snippet.get("channelId"),
            "title": snippet.get("title"),
            "description": snippet.get("description"),
            "published_at": snippet.get("publishedAt")
        })
    return channels

def get_channel_videos(channel_id: str, max_results: int = 50) -> List[Dict[str, Any]]:
    """Real live call to YouTube search for channel videos."""
    key = get_api_key()
    url = f"{YOUTUBE_API_BASE}/search"
    params = {
        "part": "snippet",
        "channelId": channel_id,
        "type": "video",
        "order": "date",
        "maxResults": max_results,
        "key": key
    }
    resp = httpx.get(url, params=params, timeout=10.0)
    resp.raise_for_status()
    data = resp.json()
    
    videos = []
    for item in data.get("items", []):
        snippet = item.get("snippet", {})
        vid_id = item.get("id", {}).get("videoId")
        if vid_id:
            videos.append({
                "video_id": vid_id,
                "channel_id": channel_id,
                "title": snippet.get("title"),
                "published_at": snippet.get("publishedAt"),
                "thumbnail_url": snippet.get("thumbnails", {}).get("high", {}).get("url")
            })
    return videos
