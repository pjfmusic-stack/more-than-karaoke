"""More Than Karaoke stdlib HTTP service."""

from __future__ import annotations

import csv
import json
import mimetypes
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import lyrics
from .gaudio import (
    MODEL_INSTRUMENTAL,
    MODEL_LYRICS,
    MODEL_VOCAL,
    GaudioClient,
    api_key_from_environment,
)
from .storage import Store


VERSION = "1.0.0"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WEB_ROOT = PROJECT_ROOT / "web"
MEDIA_EXTENSIONS = {
    ".aac", ".aif", ".aiff", ".flac", ".m4a", ".m4v", ".mov",
    ".mp3", ".mp4", ".oga", ".ogg", ".opus", ".wav", ".webm",
}
USER_AGENT = "Mozilla/5.0 (compatible; MoreThanKaraoke/1.0)"
MAX_JSON_BODY = 1024 * 1024
MAX_MEDIA_BYTES = int(os.environ.get("MTKA_MAX_MEDIA_BYTES", str(2 * 1024 * 1024 * 1024)))


class MediaError(RuntimeError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _new_id() -> str:
    return uuid.uuid4().hex


def _safe_suffix(url: str, fallback: str = "") -> str:
    suffix = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).suffix.lower()
    if re.fullmatch(r"\.[a-z0-9]{1,8}", suffix):
        return suffix
    return fallback


def _title_from_url(url: str) -> str:
    name = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).name
    title = Path(name).stem if name else urllib.parse.urlparse(url).hostname or "media"
    return title or "media"


def _download_response_to(response: Any, destination: Path, max_bytes: int = MAX_MEDIA_BYTES) -> int:
    size = 0
    with destination.open("wb") as output:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise MediaError("media exceeds the configured size limit", 413)
            output.write(chunk)
    return size


def _download_url_to(url: str, destination: Path, timeout: int = 180) -> int:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return _download_response_to(response, destination)
    except MediaError:
        raise
    except urllib.error.HTTPError as exc:
        raise MediaError(f"download returned HTTP {exc.code}", 502) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MediaError(f"download failed: {exc}", 502) from exc


def _parse_lyrics_csv(path: Path) -> list[dict[str, Any]]:
    rows = []
    try:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as source:
            for row in csv.reader(source):
                if len(row) < 2:
                    continue
                try:
                    timestamp: float | None = float(row[0].strip())
                except ValueError:
                    timestamp = None
                rows.append({
                    "time": timestamp,
                    "text": row[1].strip(),
                    "confidence": row[2].strip() if len(row) > 2 else "",
                })
    except OSError:
        pass
    return rows


class KaraokeService:
    def __init__(self, data_dir: str | Path, start_worker: bool = True):
        self.store = Store(data_dir)
        self.data_dir = Path(data_dir)
        self.assets_dir = self.data_dir / "assets"
        self.assets_dir.mkdir(parents=True, exist_ok=True)
        self.gaudio = GaudioClient(api_key_from_environment())
        self._jobs: queue.Queue[str] = queue.Queue()
        self._job_lock = threading.Lock()
        self._worker_started = False
        if start_worker:
            self.start_worker()

    def start_worker(self) -> None:
        if self._worker_started:
            return
        self._worker_started = True
        threading.Thread(target=self._worker_loop, name="karaoke-jobs", daemon=True).start()
        for job in self.store.unfinished_jobs():
            self.store.update_job(job["id"], status="queued", message="recovered after restart")
            self._jobs.put(job["id"])

    def public_asset(self, asset: dict[str, Any]) -> dict[str, Any]:
        asset_id = asset["id"]
        stems = {}
        for stem in ("instrumental", "vocal"):
            path = asset.get(f"{stem}_path")
            stems[stem] = (
                f"/api/assets/{asset_id}/stems/{stem}"
                if path and Path(path).is_file()
                else None
            )
        return {
            "id": asset_id,
            "url": asset["url"],
            "provider": asset["provider"],
            "title": asset["title"],
            "artist": asset["artist"],
            "size": asset["size"],
            "content_type": asset["content_type"],
            "created_at": asset["created_at"],
            "source_url": f"/api/assets/{asset_id}/source",
            "stems": stems,
        }

    @staticmethod
    def public_job(job: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in job.items() if key != "provider_upload_id"}

    def _asset_folder(self, asset_id: str) -> Path:
        folder = self.assets_dir / asset_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _persist_asset(
        self,
        *,
        asset_id: str,
        url: str,
        provider: str,
        title: str,
        artist: str,
        source_path: Path,
        content_type: str,
    ) -> dict[str, Any]:
        asset = {
            "id": asset_id,
            "url": url,
            "provider": provider,
            "title": title,
            "artist": artist,
            "source_path": str(source_path),
            "content_type": content_type,
            "size": source_path.stat().st_size,
            "instrumental_path": None,
            "vocal_path": None,
            "created_at": time.time(),
        }
        self.store.create_asset(asset)
        return asset

    @staticmethod
    def _validated_url(url: Any) -> str:
        if not isinstance(url, str) or not url.strip():
            raise MediaError("url is required")
        url = url.strip()
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise MediaError("url must be an absolute HTTP or HTTPS URL")
        return url

    def resolve_media(self, raw_url: Any) -> dict[str, Any]:
        url = self._validated_url(raw_url)
        cached = self.store.get_asset_by_url(url)
        if cached and Path(cached["source_path"]).is_file():
            return cached
        if cached:
            self.store.delete_asset(cached["id"])

        parsed = urllib.parse.urlparse(url)
        is_dropbox = (parsed.hostname or "").lower() in {"dropbox.com", "www.dropbox.com", "dl.dropboxusercontent.com"}
        is_direct = Path(parsed.path).suffix.lower() in MEDIA_EXTENSIONS or is_dropbox
        asset_id = _new_id()
        try:
            if is_direct:
                return self._resolve_direct(asset_id, url, is_dropbox)
            return self._resolve_ytdlp(asset_id, url)
        except Exception:
            shutil.rmtree(self.assets_dir / asset_id, ignore_errors=True)
            raise

    def _resolve_direct(self, asset_id: str, original_url: str, is_dropbox: bool) -> dict[str, Any]:
        url = original_url
        if is_dropbox:
            parsed = urllib.parse.urlparse(url)
            query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
            query = [(key, value) for key, value in query if key not in ("dl", "raw")]
            query.append(("dl", "1"))
            url = urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(query)))
        folder = self._asset_folder(asset_id)
        temporary = folder / "source.download"
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                content_type = response.headers.get_content_type()
                if content_type in ("text/html", "application/xhtml+xml"):
                    raise MediaError("URL returned a web page instead of a media file", 422)
                size = _download_response_to(response, temporary)
                if size == 0:
                    raise MediaError("URL returned an empty media file", 422)
        except MediaError:
            raise
        except urllib.error.HTTPError as exc:
            raise MediaError(f"media download returned HTTP {exc.code}", 502) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise MediaError(f"media download failed: {exc}", 502) from exc
        suffix = _safe_suffix(url)
        if not suffix:
            suffix = mimetypes.guess_extension(content_type) or ".media"
        source = folder / ("source" + suffix)
        temporary.replace(source)
        if content_type == "application/octet-stream":
            content_type = mimetypes.guess_type(source.name)[0] or content_type
        provider = "dropbox" if is_dropbox else "direct"
        return self._persist_asset(
            asset_id=asset_id,
            url=original_url,
            provider=provider,
            title=_title_from_url(original_url),
            artist="",
            source_path=source,
            content_type=content_type,
        )

    @staticmethod
    def _ytdlp_options() -> list[str]:
        options: list[str] = []
        cookie_file = next((os.environ.get(name, "") for name in (
            "YT_DLP_COOKIES_FILE", "YTDLP_COOKIES_FILE", "YT_COOKIES_FILE",
            "YT_DLP_COOKIES", "YTDLP_COOKIES", "YT_COOKIES",
        ) if os.environ.get(name)), None)
        if not cookie_file:
            for candidate in (
                PROJECT_ROOT / "cookies.txt",
                Path.home() / ".config" / "yt-dlp" / "cookies.txt",
            ):
                if candidate.is_file():
                    cookie_file = str(candidate)
                    break
        if cookie_file and Path(cookie_file).expanduser().is_file():
            options += ["--cookies", str(Path(cookie_file).expanduser())]
        proxy = os.environ.get("YT_DLP_PROXY") or os.environ.get("YT_PROXY")
        if proxy:
            options += ["--proxy", proxy]
        return options

    def _resolve_ytdlp(self, asset_id: str, url: str) -> dict[str, Any]:
        folder = self._asset_folder(asset_id)
        output_template = str(folder / "source.%(ext)s")
        command = [
            sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-warnings",
            "-f", "bestaudio/best", "-o", output_template,
            *self._ytdlp_options(), "--print-json", url,
        ]
        try:
            completed = subprocess.run(command, capture_output=True, text=True, timeout=240)
        except subprocess.TimeoutExpired as exc:
            raise MediaError("link resolution timed out", 504) from exc
        except OSError as exc:
            raise MediaError(f"yt-dlp could not be started: {exc}", 502) from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout)[-500:].strip()
            raise MediaError(f"link resolution failed: {detail}", 422)
        candidates = [
            path for path in folder.glob("source.*")
            if path.is_file() and path.suffix not in (".part", ".json")
        ]
        if len(candidates) != 1:
            raise MediaError("yt-dlp did not produce one playable media file", 502)
        source = candidates[0]
        metadata: dict[str, Any] = {}
        for line in reversed(completed.stdout.splitlines()):
            try:
                candidate = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(candidate, dict):
                metadata = candidate
                break
        title = str(metadata.get("track") or metadata.get("title") or _title_from_url(url))
        artist = str(metadata.get("artist") or metadata.get("creator") or metadata.get("uploader") or "")
        content_type = mimetypes.guess_type(source.name)[0] or "audio/wav"
        return self._persist_asset(
            asset_id=asset_id,
            url=url,
            provider="yt-dlp",
            title=title,
            artist=artist,
            source_path=source,
            content_type=content_type,
        )

    def request_stems(self, asset_id: str) -> tuple[dict[str, Any], bool]:
        asset = self.store.get_asset(asset_id)
        if asset is None:
            raise KeyError(asset_id)
        with self._job_lock:
            reusable = self.store.find_reusable_job(asset_id)
            if reusable:
                if reusable["status"] != "ready" or self._both_stems_exist(asset):
                    return reusable, False
            job = self.store.create_job(_new_id(), asset_id)
            self._jobs.put(job["id"])
            return job, True

    @staticmethod
    def _both_stems_exist(asset: dict[str, Any]) -> bool:
        return all(
            asset.get(f"{stem}_path") and Path(asset[f"{stem}_path"]).is_file()
            for stem in ("instrumental", "vocal")
        )

    def _worker_loop(self) -> None:
        while True:
            job_id = self._jobs.get()
            try:
                self._process_job(job_id)
            except Exception as exc:
                self.store.update_job(
                    job_id,
                    status="failed",
                    message=str(exc)[:300],
                    error=str(exc)[:1000],
                )
            finally:
                self._jobs.task_done()

    @staticmethod
    def _lyrics_query(asset: dict[str, Any]) -> tuple[str, str]:
        title, artist = asset["title"], asset["artist"]
        if not artist and " - " in title:
            possible_artist, possible_title = title.split(" - ", 1)
            if possible_artist.strip() and possible_title.strip():
                return possible_title.strip(), possible_artist.strip()
        return title, artist

    def _process_job(self, job_id: str) -> None:
        job = self.store.get_job(job_id)
        if job is None:
            return
        asset = self.store.get_asset(job["asset_id"])
        if asset is None or not Path(asset["source_path"]).is_file():
            raise RuntimeError("source media is no longer available")

        title, artist = self._lyrics_query(asset)
        lyric_document = lyrics.fetch_lyrics(title, artist)
        lyric_text = ""
        if lyric_document:
            self.store.merge_job_result(job_id, {
                "lyrics": lyric_document["lines"],
                "lyrics_source": "lrclib",
            })
            if not lyric_document["has_sync"]:
                lyric_text = "\n".join(line["text"] for line in lyric_document["lines"])

        upload_id = job.get("provider_upload_id")
        for index, (stem, model) in enumerate((("instrumental", MODEL_INSTRUMENTAL), ("vocal", MODEL_VOCAL))):
            existing = asset.get(f"{stem}_path")
            if existing and Path(existing).is_file():
                continue
            if not upload_id:
                self.store.update_job(job_id, status="uploading", progress=10, message="uploading source to Gaudio")
                upload_id = self.gaudio.upload(asset["source_path"])
                self.store.update_job(job_id, provider_upload_id=upload_id)
            progress = 25 + index * 35
            self.store.update_job(job_id, status="processing", progress=progress, message=f"Gaudio {stem}")
            download_url = self.gaudio.run_job(
                model,
                {"audioUploadId": upload_id},
                lambda status, stem=stem: self.store.update_job(job_id, message=f"Gaudio {stem}: {status}"),
            )
            suffix = _safe_suffix(download_url, ".mp3")
            destination = self._asset_folder(asset["id"]) / (stem + suffix)
            temporary = destination.with_name(destination.name + f".{job_id}.part")
            try:
                _download_url_to(download_url, temporary)
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
            self.store.set_stem(asset["id"], stem, str(destination))
            asset[f"{stem}_path"] = str(destination)
            stem_urls = {
                name: f"/api/assets/{asset['id']}/stems/{name}"
                for name in ("instrumental", "vocal")
                if asset.get(f"{name}_path") and Path(asset[f"{name}_path"]).is_file()
            }
            self.store.merge_job_result(job_id, {"stems": stem_urls})

        if lyric_text:
            if not upload_id:
                self.store.update_job(job_id, status="uploading", progress=75, message="uploading source to Gaudio")
                upload_id = self.gaudio.upload(asset["source_path"])
                self.store.update_job(job_id, provider_upload_id=upload_id)
            self.store.update_job(job_id, status="processing", progress=90, message="synchronizing lyrics with Gaudio")
            text_path = self._asset_folder(asset["id"]) / "lyrics.txt"
            text_path.write_text(lyric_text, encoding="utf-8")
            text_upload_id = self.gaudio.upload(text_path)
            download_url = self.gaudio.run_job(MODEL_LYRICS, {
                "audioUploadId": upload_id,
                "textUploadId": text_upload_id,
                "language": "en",
            })
            lyrics_path = self._asset_folder(asset["id"]) / "lyrics.csv"
            temporary = lyrics_path.with_name(lyrics_path.name + f".{job_id}.part")
            try:
                _download_url_to(download_url, temporary)
                temporary.replace(lyrics_path)
            finally:
                temporary.unlink(missing_ok=True)
            self.store.merge_job_result(job_id, {
                "lyrics": _parse_lyrics_csv(lyrics_path),
                "lyrics_source": "gaudio",
            })

        self.store.update_job(job_id, status="ready", progress=100, message="complete")


class KaraokeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], service: KaraokeService, web_root: Path):
        self.service = service
        self.web_root = web_root.resolve()
        super().__init__(address, KaraokeHandler)


class KaraokeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: KaraokeHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("MTKA_HTTP_LOG"):
            super().log_message(format, *args)

    def _json(self, value: Any, status: int = 200) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"error": message}, status)

    def _body_json(self, required: bool = True) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError as exc:
            raise MediaError("invalid Content-Length") from exc
        if length < 0 or length > MAX_JSON_BODY:
            raise MediaError("JSON body is too large", 413)
        if not length:
            if required:
                raise MediaError("JSON body required")
            return {}
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MediaError("invalid JSON body") from exc
        if not isinstance(body, dict):
            raise MediaError("JSON body must be an object")
        return body

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        service = self.server.service
        if path == "/api/health":
            return self._json({"ok": True, "version": VERSION, "jobs": service.store.job_count()})
        match = re.fullmatch(r"/api/media/([a-f0-9]{32})", path)
        if match:
            asset = service.store.get_asset(match.group(1))
            if not asset:
                return self._error("asset not found", 404)
            return self._json(service.public_asset(asset))
        match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})", path)
        if match:
            job = service.store.get_job(match.group(1))
            if not job:
                return self._error("job not found", 404)
            return self._json(service.public_job(job))
        match = re.fullmatch(r"/api/assets/([a-f0-9]{32})/(source|stems/(?:instrumental|vocal))", path)
        if match:
            asset = service.store.get_asset(match.group(1))
            if not asset:
                return self._error("asset not found", 404)
            kind = match.group(2)
            column = "source_path" if kind == "source" else kind.rsplit("/", 1)[-1] + "_path"
            media_path = asset.get(column)
            if not media_path or not Path(media_path).is_file():
                return self._error("media not found", 404)
            content_type = asset["content_type"] if kind == "source" else mimetypes.guess_type(media_path)[0]
            return self._send_file(Path(media_path), content_type or "application/octet-stream")
        if path.startswith("/api/"):
            return self._error("not found", 404)
        return self._static(path)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        service = self.server.service
        try:
            if path == "/api/media/resolve":
                body = self._body_json()
                if set(body) - {"url"}:
                    raise MediaError("only url is accepted")
                asset = service.resolve_media(body.get("url"))
                return self._json(service.public_asset(asset))
            match = re.fullmatch(r"/api/media/([a-f0-9]{32})/stems", path)
            if match:
                self._body_json(required=False)
                try:
                    job, created = service.request_stems(match.group(1))
                except KeyError:
                    return self._error("asset not found", 404)
                return self._json(service.public_job(job), 202 if created else 200)
            return self._error("not found", 404)
        except MediaError as exc:
            return self._error(str(exc), exc.status)
        except Exception as exc:
            return self._error(f"internal error: {exc}", 500)

    @staticmethod
    def _byte_range(header: str | None, size: int) -> tuple[int, int] | None:
        if not header:
            return None
        if not header.startswith("bytes=") or "," in header:
            raise ValueError("unsupported range")
        value = header[6:].strip()
        if "-" not in value:
            raise ValueError("invalid range")
        first, last = value.split("-", 1)
        if not first:
            if not last.isdigit() or int(last) <= 0:
                raise ValueError("invalid suffix range")
            start = max(0, size - int(last))
            end = size - 1
        else:
            if not first.isdigit() or (last and not last.isdigit()):
                raise ValueError("invalid range")
            start = int(first)
            end = min(int(last), size - 1) if last else size - 1
        if start >= size or end < start:
            raise ValueError("unsatisfiable range")
        return start, end

    def _send_file(self, path: Path, content_type: str) -> None:
        try:
            source = path.open("rb")
        except OSError:
            return self._error("file not found", 404)
        with source:
            size = path.stat().st_size
            try:
                byte_range = self._byte_range(self.headers.get("Range"), size)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                return
            start, end = byte_range if byte_range is not None else (0, size - 1)
            length = max(0, end - start + 1) if size else 0
            self.send_response(206 if byte_range is not None else 200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            if byte_range is not None:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD" or not length:
                return
            source.seek(start)
            remaining = length
            try:
                while remaining:
                    chunk = source.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _static(self, request_path: str) -> None:
        try:
            relative = urllib.parse.unquote(request_path).lstrip("/") or "index.html"
            target = (self.server.web_root / relative).resolve()
            target.relative_to(self.server.web_root)
        except (ValueError, OSError):
            return self._error("not found", 404)
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            return self._error("not found", 404)
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        return self._send_file(target, content_type)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8902,
    data_dir: str | Path | None = None,
    web_root: str | Path | None = None,
) -> KaraokeHTTPServer:
    if data_dir is None:
        data_dir = os.environ.get("MTKA_DATA_DIR", str(Path.home() / ".local" / "share" / "more-than-karaoke"))
    service = KaraokeService(data_dir)
    return KaraokeHTTPServer((host, port), service, Path(web_root or DEFAULT_WEB_ROOT))
