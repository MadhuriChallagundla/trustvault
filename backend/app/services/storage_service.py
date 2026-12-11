"""Private Supabase Storage client (server-side only; never exposed to clients)."""

from dataclasses import dataclass
from typing import Protocol

import httpx
from flask import current_app


class StorageError(Exception):
    """Raised when private object storage operations fail."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class StorageBackend(Protocol):
    """Protocol for private document storage backends."""

    def upload(self, storage_key: str, data: bytes, content_type: str) -> None: ...

    def download(self, storage_key: str) -> tuple[bytes, str]: ...

    def delete(self, storage_key: str) -> None: ...


@dataclass
class SupabaseStorageService:
    """Interact with a private Supabase Storage bucket using the service role key."""

    supabase_url: str
    service_role_key: str
    bucket: str
    timeout: float = 20.0

    def _validate_configured(self) -> None:
        if (
            not self.supabase_url
            or "your-project" in self.supabase_url
            or not self.service_role_key
            or "your-supabase" in self.service_role_key
        ):
            raise StorageError(
                "Supabase private storage is not configured on the server.", 500
            )

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }
        if extra:
            headers.update(extra)
        return headers

    def upload(self, storage_key: str, data: bytes, content_type: str) -> None:
        """Upload raw document bytes into the private bucket under a UUID key."""
        self._validate_configured()
        url = f"{self.supabase_url}/storage/v1/object/{self.bucket}/{storage_key}"
        headers = self._headers(
            {
                "Content-Type": content_type,
                "x-upsert": "false",
            }
        )
        try:
            resp = httpx.post(url, content=data, headers=headers, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise StorageError("Failed to upload file to private storage.", 502) from exc

        if resp.status_code not in (200, 201):
            raise StorageError(
                f"Private storage upload failed (HTTP {resp.status_code}).", 502
            )

    def download(self, storage_key: str) -> tuple[bytes, str]:
        """Download document bytes directly from the private bucket via authenticated API."""
        self._validate_configured()
        url = f"{self.supabase_url}/storage/v1/object/authenticated/{self.bucket}/{storage_key}"
        try:
            resp = httpx.get(url, headers=self._headers(), timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise StorageError("Failed to retrieve file from private storage.", 502) from exc

        if resp.status_code == 404:
            raise StorageError("Document file not found in private storage.", 404)
        if resp.status_code != 200:
            raise StorageError(
                f"Private storage retrieval failed (HTTP {resp.status_code}).", 502
            )
        content_type = resp.headers.get("content-type", "application/octet-stream")
        return resp.content, content_type

    def delete(self, storage_key: str) -> None:
        """Delete an object from the private bucket."""
        self._validate_configured()
        url = f"{self.supabase_url}/storage/v1/object/{self.bucket}"
        try:
            resp = httpx.request(
                "DELETE",
                url,
                headers=self._headers({"Content-Type": "application/json"}),
                json={"prefixes": [storage_key]},
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise StorageError("Failed to delete file from private storage.", 502) from exc

        if resp.status_code not in (200, 204):
            raise StorageError(
                f"Private storage deletion failed (HTTP {resp.status_code}).", 502
            )


def get_storage_service() -> StorageBackend:
    """Resolve the active storage backend from Flask app extensions or config."""
    custom = current_app.extensions.get("storage_backend")
    if custom is not None:
        return custom

    return SupabaseStorageService(
        supabase_url=current_app.config.get("SUPABASE_URL", ""),
        service_role_key=current_app.config.get("SUPABASE_SERVICE_ROLE_KEY", ""),
        bucket=current_app.config.get("SUPABASE_BUCKET", "trustvault-documents"),
    )
