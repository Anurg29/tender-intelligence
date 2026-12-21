import re
import shutil
from pathlib import Path
from typing import Protocol
from urllib.parse import quote
from uuid import UUID

import httpx

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name.strip() or "document.pdf"
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return (cleaned or "document.pdf")[:120]


def build_pdf_object_key(
    *,
    organization_id: UUID,
    tender_id: UUID,
    sha256: str,
    filename: str,
) -> str:
    safe_name = sanitize_filename(filename)
    return f"{organization_id}/{tender_id}/{sha256[:16]}_{safe_name}"


class ObjectStorageProtocol(Protocol):
    def store_file(self, *, object_key: str, file_path: Path, content_type: str) -> str: ...

    def create_signed_upload_url(
        self, *, object_key: str, expires_in: int = 3600
    ) -> dict[str, str]: ...

    def create_signed_download_url(
        self, *, storage_path: str, expires_in: int = 3600
    ) -> str | None: ...

    def resolve_local_file(self, *, storage_path: str) -> Path | None: ...


class SupabaseObjectStorage:
    """Streams large PDFs to Supabase Storage private buckets (for multi-100MB/10k-page files)."""

    def __init__(
        self,
        *,
        supabase_url: str,
        service_role_key: str,
        bucket: str = "tender-documents",
        timeout_seconds: float = 120.0,
    ) -> None:
        self._base = supabase_url.rstrip("/")
        self._key = service_role_key
        self._bucket = bucket
        self._timeout = timeout_seconds

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._key}",
            "apikey": self._key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def store_file(self, *, object_key: str, file_path: Path, content_type: str) -> str:
        encoded_key = quote(object_key, safe="/")
        url = f"{self._base}/storage/v1/object/{self._bucket}/{encoded_key}"
        headers = {**self._headers(content_type), "x-upsert": "true"}

        def _file_iter() -> object:
            with file_path.open("rb") as fh:
                while chunk := fh.read(1024 * 1024):
                    yield chunk

        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(url, headers=headers, content=_file_iter())  # type: ignore[arg-type]
        if resp.status_code >= 400:
            raise RuntimeError(f"Supabase Storage upload failed ({resp.status_code}): {resp.text}")
        return f"supabase://{self._bucket}/{object_key}"

    def create_signed_upload_url(
        self, *, object_key: str, expires_in: int = 3600
    ) -> dict[str, str]:
        encoded_key = quote(object_key, safe="/")
        url = f"{self._base}/storage/v1/object/upload/sign/{self._bucket}/{encoded_key}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, headers=self._headers("application/json"), json={})
        if resp.status_code >= 400:
            raise RuntimeError(f"Signed upload URL failed ({resp.status_code}): {resp.text}")
        payload = resp.json()
        signed_rel = str(payload.get("url", ""))
        signed_full = signed_rel if signed_rel.startswith("http") else f"{self._base}{signed_rel}"
        return {
            "bucket": self._bucket,
            "object_key": object_key,
            "storage_path": f"supabase://{self._bucket}/{object_key}",
            "signed_url": signed_full,
            "token": str(payload.get("token", "")),
            "expires_in": str(expires_in),
        }

    def create_signed_download_url(
        self, *, storage_path: str, expires_in: int = 3600
    ) -> str | None:
        prefix = f"supabase://{self._bucket}/"
        if not storage_path.startswith(prefix):
            return None
        object_key = quote(storage_path[len(prefix) :], safe="/")
        url = f"{self._base}/storage/v1/object/sign/{self._bucket}/{object_key}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                url,
                headers=self._headers("application/json"),
                json={"expiresIn": expires_in},
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"Signed download URL failed ({resp.status_code}): {resp.text}")
        rel = str(resp.json().get("signedURL", ""))
        return rel if rel.startswith("http") else f"{self._base}/storage/v1{rel}"

    def resolve_local_file(self, *, storage_path: str) -> Path | None:
        _ = storage_path
        return None


class LocalDiskObjectStorage:
    """Native local disk fallback when Supabase Storage credentials are omitted in dev/test."""

    def __init__(self, root_dir: Path, bucket: str = "tender-documents") -> None:
        self._root = root_dir.resolve()
        self._bucket = bucket

    def _resolve_target(self, object_key: str) -> Path:
        base = (self._root / self._bucket).resolve()
        target = (base / object_key).resolve()
        if base not in target.parents:
            raise ValueError("Invalid object_key traversal.")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def store_file(self, *, object_key: str, file_path: Path, content_type: str) -> str:
        _ = content_type
        target = self._resolve_target(object_key)
        if file_path.resolve() != target.resolve():
            shutil.copyfile(file_path, target)
        return f"local://{self._bucket}/{object_key}"

    def create_signed_upload_url(
        self, *, object_key: str, expires_in: int = 3600
    ) -> dict[str, str]:
        return {
            "bucket": self._bucket,
            "object_key": object_key,
            "storage_path": f"local://{self._bucket}/{object_key}",
            "signed_url": f"/api/v1/documents/upload?object_key={quote(object_key, safe='/')}",
            "token": "local-dev",
            "expires_in": str(expires_in),
        }

    def create_signed_download_url(
        self, *, storage_path: str, expires_in: int = 3600
    ) -> str | None:
        _ = (storage_path, expires_in)
        return None

    def resolve_local_file(self, *, storage_path: str) -> Path | None:
        prefix = f"local://{self._bucket}/"
        if not storage_path.startswith(prefix):
            return None
        return self._resolve_target(storage_path[len(prefix) :])
