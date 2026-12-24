"""Small stdlib client for the Gaudio upload and job APIs."""

from __future__ import annotations

import json
import mimetypes
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable


GAUDIO_BASE = "https://restapi.gaudiolab.io/developers/api/v1"
MODEL_INSTRUMENTAL = "gsep_dme_mtrack_v1"
MODEL_VOCAL = "gsep_dme_dtrack_v1"
MODEL_LYRICS = "gts_lyrics_line_v1"


def api_key_from_environment() -> str:
    key = os.environ.get("GAUDIO_API_KEY", "").strip()
    if key:
        return key
    key_file = os.environ.get("GAUDIO_API_KEY_FILE", "").strip()
    if key_file:
        try:
            return Path(key_file).expanduser().read_text(encoding="utf-8").strip()
        except OSError:
            return ""
    return ""


class GaudioError(RuntimeError):
    pass


class GaudioClient:
    def __init__(self, api_key: str, poll_interval: float = 8.0, poll_attempts: int = 180):
        self.api_key = api_key
        self.poll_interval = poll_interval
        self.poll_attempts = poll_attempts

    def call(self, path: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.api_key:
            raise GaudioError("Gaudio API key is not configured")
        body = None if data is None else json.dumps(data).encode("utf-8")
        request = urllib.request.Request(
            GAUDIO_BASE + path,
            data=body,
            method="GET" if data is None else "POST",
            headers={
                "x-ga-apikey": self.api_key,
                "Content-Type": "application/json",
                "User-Agent": "MoreThanKaraoke/1.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise GaudioError(f"Gaudio HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise GaudioError(f"Gaudio request failed: {exc}") from exc
        try:
            result = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise GaudioError(f"Gaudio returned invalid JSON: {raw[:200]}") from exc
        if not isinstance(result, dict):
            raise GaudioError("Gaudio returned an unexpected response")
        if result.get("resultCode") not in (1000, None):
            raise GaudioError(f"Gaudio API error: {str(result)[:300]}")
        return result

    @staticmethod
    def _result_data(response: dict[str, Any]) -> dict[str, Any]:
        data = response.get("resultData", response)
        if not isinstance(data, dict):
            raise GaudioError("Gaudio returned invalid result data")
        return data

    def upload(self, local: str | Path) -> str:
        local = Path(local)
        size = local.stat().st_size
        created = self._result_data(
            self.call(
                "/files/upload-multipart/create",
                {"fileName": local.name, "fileSize": size},
            )
        )
        upload_id = created.get("uploadId")
        urls = created.get("preSignedUrl") or []
        if not upload_id or not isinstance(urls, list) or not urls:
            raise GaudioError("Gaudio upload-create returned no upload URL")
        chunk_size = int(created.get("chunkSize") or size or 1)
        content_type = mimetypes.guess_type(local.name)[0] or "application/octet-stream"
        parts = []
        with local.open("rb") as source:
            for part_number in range((size + chunk_size - 1) // chunk_size):
                chunk = source.read(chunk_size)
                url = urls[min(part_number, len(urls) - 1)]
                request = urllib.request.Request(
                    url,
                    data=chunk,
                    method="PUT",
                    headers={"Content-Type": content_type},
                )
                try:
                    with urllib.request.urlopen(request, timeout=120) as response:
                        etag = response.headers.get("ETag", "")
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    raise GaudioError(f"Gaudio upload failed: {exc}") from exc
                parts.append({"partNumber": part_number + 1, "awsETag": etag})
        self.call(
            "/files/upload-multipart/complete",
            {"uploadId": upload_id, "parts": parts},
        )
        return str(upload_id)

    def run_job(
        self,
        model: str,
        payload: dict[str, Any],
        progress: Callable[[str], None] | None = None,
    ) -> str:
        response = self._result_data(self.call(f"/{model}/jobs", payload))
        job_id = response.get("jobId") or response.get("id")
        if not job_id:
            raise GaudioError(f"Gaudio job create failed ({model})")
        for _ in range(self.poll_attempts):
            time.sleep(self.poll_interval)
            status_data = self._result_data(self.call(f"/{model}/jobs/{job_id}"))
            status = str(status_data.get("status", "")).lower()
            if progress:
                progress(status)
            if status == "success":
                download_url = status_data.get("downloadUrl")
                if not download_url:
                    raise GaudioError(f"Gaudio job succeeded without a download URL ({model})")
                return str(download_url)
            if status in ("failed", "error", "cancelled", "canceled"):
                reason = status_data.get("errorMessage") or status
                raise GaudioError(f"Gaudio job {status} ({model}): {reason}")
        raise GaudioError(f"Gaudio job timed out ({model})")
