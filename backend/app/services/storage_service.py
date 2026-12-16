import json
from pathlib import Path
from typing import Any, Optional
import uuid
from fastapi import HTTPException, UploadFile, status
from supabase import Client, create_client

from app.core.config import get_settings

ALLOWED_MIME_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/tiff": ".tif",
    "application/pdf": ".pdf",
    "application/geo+json": ".geojson",
    "application/json": ".json",
}


def _validate_magic_bytes(content_type: str, data: bytes) -> None:
    """Validates actual file header/signature against declared MIME type."""
    valid = False
    if content_type == "image/jpeg":
        valid = data.startswith(b"\xff\xd8\xff")
    elif content_type == "image/png":
        valid = data.startswith(b"\x89PNG\r\n\x1a\n")
    elif content_type == "image/webp":
        valid = len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    elif content_type == "image/tiff":
        valid = data.startswith(b"II*\x00") or data.startswith(b"MM\x00*")
    elif content_type == "application/pdf":
        valid = data.lstrip().startswith(b"%PDF-")
    elif content_type in ("application/geo+json", "application/json"):
        try:
            parsed = json.loads(data.decode("utf-8"))
            valid = isinstance(parsed, (dict, list))
        except Exception:
            valid = False
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file content signature does not match declared MIME type ({content_type}).",
        )


def get_supabase_client() -> Optional[Client]:
    settings = get_settings()
    url = (settings.SUPABASE_URL or "").strip()
    key = settings.effective_supabase_service_key
    if not url or not key:
        return None
    return create_client(url, key)


def test_supabase_storage() -> dict[str, Any]:
    settings = get_settings()
    url = (settings.SUPABASE_URL or "").strip()
    key = settings.effective_supabase_service_key
    bucket = (settings.SUPABASE_BUCKET or "treeguard-evidence").strip()

    if not url or not key:
        return {
            "status": "NOT CONFIGURED",
            "configured": False,
            "bucket": bucket,
            "message": "Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend/.env to enable private Supabase bucket storage.",
        }
    try:
        client = create_client(url, key)
        # Verify private bucket existence / accessibility
        buckets = client.storage.list_buckets()
        bucket_names = [getattr(b, "name", None) or (b.get("name") if isinstance(b, dict) else None) for b in buckets]
        if bucket not in bucket_names:
            return {
                "status": "PERMISSION REQUIRED",
                "configured": True,
                "bucket": bucket,
                "message": f"Connected to Supabase project, but private bucket '{bucket}' does not exist or is inaccessible.",
            }
        return {
            "status": "CONNECTED",
            "configured": True,
            "bucket": bucket,
            "message": f"Supabase Storage private bucket '{bucket}' is accessible.",
        }
    except Exception as exc:
        msg = str(exc)
        lowered = msg.lower()
        st = "PERMISSION REQUIRED" if ("401" in lowered or "403" in lowered or "unauthorized" in lowered) else "CONNECTION FAILED"
        return {
            "status": st,
            "configured": True,
            "bucket": bucket,
            "message": f"{type(exc).__name__}: {msg[:220]}",
        }


def _verify_magic_bytes(data: bytes, content_type: str) -> None:
    if content_type == "image/jpeg":
        if not data.startswith(b"\xff\xd8\xff"):
            raise HTTPException(status_code=400, detail="File signature does not match JPEG format.")
    elif content_type == "image/png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(status_code=400, detail="File signature does not match PNG format.")
    elif content_type == "image/webp":
        if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
            raise HTTPException(status_code=400, detail="File signature does not match WEBP format.")
    elif content_type == "image/tiff":
        if not (data.startswith(b"II*\x00") or data.startswith(b"MM\x00*")):
            raise HTTPException(status_code=400, detail="File signature does not match TIFF format.")
    elif content_type == "application/pdf":
        if not data.lstrip().startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="File signature does not match PDF format.")
    elif content_type in ("application/json", "application/geo+json"):
        import json

        try:
            parsed = json.loads(data.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Uploaded GeoJSON/JSON file is not valid UTF-8 JSON.") from exc
        if not isinstance(parsed, (dict, list)):
            raise HTTPException(status_code=400, detail="Uploaded GeoJSON/JSON must be a JSON object or array.")


async def save_upload_file(file: UploadFile, subfolder: str) -> dict[str, Any]:
    settings = get_settings()
    content_type = (file.content_type or "").lower().split(";")[0].strip()
    if content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type: {content_type or 'unknown'}. Allowed: JPEG, PNG, WEBP, TIFF, PDF, GeoJSON.",
        )

    data = await file.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )
    _verify_magic_bytes(data, content_type)

    _validate_magic_bytes(content_type, data)

    safe_sub = "".join(c for c in subfolder if c.isalnum() or c in ("_", "-")) or "misc"
    target_dir = (settings.upload_root / safe_sub).resolve()
    if not target_dir.is_relative_to(settings.upload_root):
        raise HTTPException(status_code=400, detail="Invalid storage path.")
    target_dir.mkdir(parents=True, exist_ok=True)

    ext = ALLOWED_MIME_TYPES[content_type]
    stored_name = f"{uuid.uuid4().hex}{ext}"
    dest = (target_dir / stored_name).resolve()
    if not dest.is_relative_to(settings.upload_root):
        raise HTTPException(status_code=400, detail="Invalid destination path.")

    # Always write local private fallback copy (used for OpenCV/EXIF/Rasterio and offline fallback)
    dest.write_bytes(data)
    rel_path = f"{safe_sub}/{stored_name}"

    storage_provider = "LOCAL"
    storage_bucket: Optional[str] = None
    client = get_supabase_client()
    if client is not None:
        bucket = (settings.SUPABASE_BUCKET or "treeguard-evidence").strip()
        try:
            client.storage.from_(bucket).upload(
                path=rel_path,
                file=data,
                file_options={"content-type": content_type, "upsert": "true"},
            )
            storage_provider = "SUPABASE"
            storage_bucket = bucket
        except Exception:
            # Keep local RBAC-protected storage fallback intact without breaking upload
            storage_provider = "LOCAL"
            storage_bucket = None

    return {
        "relative_path": rel_path,
        "absolute_path": dest,
        "original_filename": Path(file.filename or stored_name).name[:255],
        "mime_type": content_type,
        "size_bytes": len(data),
        "storage_provider": storage_provider,
        "storage_bucket": storage_bucket,
    }


def resolve_private_file(relative_path: str) -> Path:
    settings = get_settings()
    candidate = (settings.upload_root / relative_path).resolve()
    if not candidate.is_relative_to(settings.upload_root) or not candidate.exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return candidate


def read_private_file_bytes(
    relative_path: str,
    storage_provider: str = "LOCAL",
    storage_bucket: Optional[str] = None,
) -> tuple[bytes, str]:
    """
    Reads file bytes securely from Supabase private bucket (when stored there and configured)
    with fallback to local RBAC-protected upload directory.
    """
    settings = get_settings()
    if storage_provider == "SUPABASE":
        client = get_supabase_client()
        bucket = storage_bucket or settings.SUPABASE_BUCKET
        if client is not None and bucket:
            try:
                content = client.storage.from_(bucket).download(relative_path)
                if content:
                    return bytes(content), "SUPABASE"
            except Exception:
                pass

    local_path = resolve_private_file(relative_path)
    return local_path.read_bytes(), "LOCAL"


def delete_stored_file(
    relative_path: str,
    storage_provider: str = "LOCAL",
    storage_bucket: Optional[str] = None,
) -> dict[str, bool]:
    """
    Safely deletes object from Supabase private bucket (if applicable) and local storage.
    """
    settings = get_settings()
    deleted_supabase = False
    deleted_local = False

    if storage_provider == "SUPABASE":
        client = get_supabase_client()
        bucket = storage_bucket or settings.SUPABASE_BUCKET
        if client is not None and bucket:
            try:
                client.storage.from_(bucket).remove([relative_path])
                deleted_supabase = True
            except Exception:
                deleted_supabase = False

    candidate = (settings.upload_root / relative_path).resolve()
    if candidate.is_relative_to(settings.upload_root) and candidate.exists() and candidate.is_file():
        candidate.unlink()
        deleted_local = True

    return {"deleted_supabase": deleted_supabase, "deleted_local": deleted_local}
