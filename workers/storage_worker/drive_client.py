"""Google Drive v3 integration with folder hierarchy, resumable uploads, and mock fallback."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import get_settings


class DriveClientBase:
    async def ensure_project_folders(self, project_id: str) -> Dict[str, str]:
        raise NotImplementedError

    async def upload_file(self, local_path: str, folder_id: str, mime_type: str = "application/octet-stream") -> Dict[str, Any]:
        raise NotImplementedError

    async def get_storage_quota(self) -> Dict[str, Any]:
        raise NotImplementedError


class MockDriveClient(DriveClientBase):
    """Local filesystem mirror of Google Drive folder structure for zero-credential testing."""

    def __init__(self, root_dir: str = "./data/mock_drive") -> None:
        self.root = Path(root_dir) / "AI_Video_Factory"
        self.root.mkdir(parents=True, exist_ok=True)

    async def ensure_project_folders(self, project_id: str) -> Dict[str, str]:
        now = datetime.now(timezone.utc)
        base = self.root / "02_Projects" / now.strftime("%Y") / now.strftime("%m") / project_id
        subfolders = [
            "01_Script", "02_Scenes", "03_Raw_Video", "04_Audio",
            "05_Processed", "06_Thumbnails", "07_Final", "08_Metadata", "09_Logs",
        ]
        mapping: Dict[str, str] = {"project_root": str(base)}
        for sf in subfolders:
            p = base / sf
            p.mkdir(parents=True, exist_ok=True)
            mapping[sf] = str(p)
        return mapping

    async def upload_file(self, local_path: str, folder_id: str, mime_type: str = "application/octet-stream") -> Dict[str, Any]:
        src = Path(local_path)
        dest_dir = Path(folder_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        shutil.copy2(src, dest)
        return {
            "drive_file_id": f"mock-drive-{src.stem}",
            "name": src.name,
            "size": dest.stat().st_size,
            "mock": True,
        }

    async def get_storage_quota(self) -> Dict[str, Any]:
        return {"limit_gb": 15.0, "used_gb": 0.1, "used_percent": 0.67, "mock": True}


class GoogleDriveClient(DriveClientBase):
    """Official Google Drive API v3 client using OAuth credentials."""

    def __init__(self, credentials_json_path: str) -> None:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_authorized_user_file(
            credentials_json_path,
            scopes=["https://www.googleapis.com/auth/drive.file"],
        )
        self.service = build("drive", "v3", credentials=creds, cache_discovery=False)

    def _find_or_create_folder(self, name: str, parent_id: Optional[str] = None) -> str:
        q = f"name='{name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        if parent_id:
            q += f" and '{parent_id}' in parents"
        res = self.service.files().list(q=q, fields="files(id, name)", spaces="drive").execute()
        files = res.get("files", [])
        if files:
            return files[0]["id"]
        meta: Dict[str, Any] = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
        if parent_id:
            meta["parents"] = [parent_id]
        created = self.service.files().create(body=meta, fields="id").execute()
        return created["id"]

    async def ensure_project_folders(self, project_id: str) -> Dict[str, str]:
        cfg = get_settings()
        now = datetime.now(timezone.utc)
        root_id = self._find_or_create_folder(cfg.GOOGLE_DRIVE_ROOT_FOLDER)
        projects_id = self._find_or_create_folder("02_Projects", root_id)
        year_id = self._find_or_create_folder(now.strftime("%Y"), projects_id)
        month_id = self._find_or_create_folder(now.strftime("%m"), year_id)
        proj_id = self._find_or_create_folder(project_id, month_id)
        mapping = {"project_root": proj_id}
        for sf in ["01_Script", "02_Scenes", "03_Raw_Video", "04_Audio", "05_Processed", "06_Thumbnails", "07_Final", "08_Metadata", "09_Logs"]:
            mapping[sf] = self._find_or_create_folder(sf, proj_id)
        return mapping

    async def upload_file(self, local_path: str, folder_id: str, mime_type: str = "application/octet-stream") -> Dict[str, Any]:
        from googleapiclient.http import MediaFileUpload

        src = Path(local_path)
        media = MediaFileUpload(str(src), mimetype=mime_type, chunksize=5 * 1024 * 1024, resumable=True)
        req = self.service.files().create(
            body={"name": src.name, "parents": [folder_id]},
            media_body=media,
            fields="id, name, size, md5Checksum",
        )
        response = None
        while response is None:
            _, response = req.next_chunk()
        return {
            "drive_file_id": response["id"],
            "name": response["name"],
            "size": int(response.get("size", src.stat().st_size)),
            "mock": False,
        }

    async def get_storage_quota(self) -> Dict[str, Any]:
        about = self.service.about().get(fields="storageQuota").execute()
        q = about.get("storageQuota", {})
        limit = int(q.get("limit", 1))
        usage = int(q.get("usage", 0))
        return {
            "limit_gb": round(limit / (1024**3), 2),
            "used_gb": round(usage / (1024**3), 2),
            "used_percent": round((usage / limit) * 100, 2) if limit else 0.0,
            "mock": False,
        }


def get_drive_client() -> DriveClientBase:
    cfg = get_settings()
    token_path = cfg.data_path / "google_drive_token.json"
    # Auto-detect from gdrive env if no explicit token file
    if not token_path.exists():
        import os
        gcli_token = os.environ.get("GCLI_ACCESS_TOKEN")
        if gcli_token:
            # Write token from env so GoogleDriveClient can read it
            token_path = cfg.data_path / "google_drive_token.json"
            token_path.parent.mkdir(parents=True, exist_ok=True)
            token_path.write_text(json.dumps({"access_token": gcli_token}))
        elif shutil.which("gdrive"):
            # Try running gdrive config to get current token context
            # (gdrive stores its own auth in ~/.config/gdrive/... which it reads internally)
            pass
    if token_path.exists():
        return GoogleDriveClient(str(token_path))
    return MockDriveClient(str(cfg.data_path / "mock_drive"))
