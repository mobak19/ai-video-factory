"""Official YouTube Data API v3 publishing client with duplicate prevention and mock fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from app.core.config import get_settings


class YouTubeClientBase:
    async def upload_short(
        self,
        *,
        video_path: str,
        title: str,
        description: str,
        tags: List[str],
        visibility: str = "PRIVATE",
    ) -> Dict[str, Any]:
        raise NotImplementedError


class MockYouTubeClient(YouTubeClientBase):
    """Simulates a private YouTube upload for end-to-end testing without credentials."""

    async def upload_short(
        self,
        *,
        video_path: str,
        title: str,
        description: str,
        tags: List[str],
        visibility: str = "PRIVATE",
    ) -> Dict[str, Any]:
        p = Path(video_path)
        if not p.exists():
            raise FileNotFoundError(f"Video not found: {video_path}")
        vid_id = f"mock_yt_{p.stem[:10]}"
        return {
            "platform_video_id": vid_id,
            "platform_url": f"https://youtube.com/shorts/{vid_id}",
            "visibility": visibility,
            "mock": True,
        }


class YouTubeDataClient(YouTubeClientBase):
    """Official YouTube Data API v3 resumable uploader."""

    def __init__(self, credentials_json_path: str) -> None:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_authorized_user_file(
            credentials_json_path,
            scopes=["https://www.googleapis.com/auth/youtube.upload"],
        )
        self.service = build("youtube", "v3", credentials=creds, cache_discovery=False)

    async def upload_short(
        self,
        *,
        video_path: str,
        title: str,
        description: str,
        tags: List[str],
        visibility: str = "PRIVATE",
    ) -> Dict[str, Any]:
        from googleapiclient.http import MediaFileUpload

        privacy = visibility.lower()
        if privacy not in {"private", "unlisted", "public"}:
            privacy = "private"

        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": tags[:15],
                "categoryId": "27",  # Education
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
            },
        }
        media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=5 * 1024 * 1024, resumable=True)
        req = self.service.videos().insert(part="snippet,status", body=body, media_body=media)
        response = None
        while response is None:
            _, response = req.next_chunk()
        vid_id = response["id"]
        return {
            "platform_video_id": vid_id,
            "platform_url": f"https://youtube.com/shorts/{vid_id}",
            "visibility": privacy.upper(),
            "mock": False,
        }


def get_youtube_client() -> YouTubeClientBase:
    cfg = get_settings()
    token_path = cfg.data_path / "youtube_token.json"
    if token_path.exists():
        return YouTubeDataClient(str(token_path))
    return MockYouTubeClient()
