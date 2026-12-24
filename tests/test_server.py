import http.client
import json
import subprocess
import tempfile
import threading
import time
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from server.app import KaraokeHTTPServer, KaraokeService
from server.gaudio import MODEL_INSTRUMENTAL, MODEL_LYRICS, MODEL_VOCAL
from server.storage import Store


MEDIA = b"0123456789abcdef"


class MediaHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/web.mp3"):
            body = b"<html>not audio</html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/song.mp3"):
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(MEDIA)))
            self.end_headers()
            self.wfile.write(MEDIA)
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


class FakeGaudio:
    def __init__(self):
        self.models = []
        self.uploads = []

    def upload(self, path):
        self.uploads.append(str(path))
        return "audio-upload"

    def run_job(self, model, payload, progress=None):
        self.models.append(model)
        if progress:
            progress("success")
        return "https://results.invalid/" + model + ".mp3"


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.web = self.root / "web"
        self.web.mkdir()
        (self.web / "index.html").write_text("<h1>Karaoke</h1>", encoding="utf-8")
        (self.web / "app.js").write_text("console.log('ok')", encoding="utf-8")

        self.media_server = ThreadingHTTPServer(("127.0.0.1", 0), MediaHandler)
        self.media_thread = threading.Thread(target=self.media_server.serve_forever, daemon=True)
        self.media_thread.start()
        self.media_url = f"http://127.0.0.1:{self.media_server.server_port}/song.mp3"

        self.service = KaraokeService(self.root / "data")
        self.server = KaraokeHTTPServer(("127.0.0.1", 0), self.service, self.web)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.media_server.shutdown()
        self.media_server.server_close()
        self.thread.join(timeout=2)
        self.media_thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
            headers = {**(headers or {}), "Content-Type": "application/json"}
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        data = response.read()
        response_headers = dict(response.getheaders())
        status = response.status
        connection.close()
        content_type = response_headers.get("Content-Type", "")
        parsed = json.loads(data) if data and content_type.startswith("application/json") else data
        return status, parsed, response_headers

    def resolve(self, url=None):
        status, asset, _ = self.request("POST", "/api/media/resolve", {"url": url or self.media_url})
        self.assertEqual(status, 200, asset)
        return asset

    def test_health_validation_and_static_files(self):
        status, health, _ = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["ok"])

        for body in ({}, {"url": ""}, {"url": "ftp://example.com/a.mp3"}, {"url": 42}):
            status, error, _ = self.request("POST", "/api/media/resolve", body)
            self.assertEqual(status, 400)
            self.assertIn("error", error)
        status, _, _ = self.request("POST", "/api/media/resolve", b"{bad json")
        self.assertEqual(status, 400)
        status, _, _ = self.request("POST", "/api/media/resolve", ["not", "object"])
        self.assertEqual(status, 400)
        status, _, _ = self.request("POST", "/api/media/resolve", {"url": self.media_url, "extra": True})
        self.assertEqual(status, 400)

        missing = uuid.uuid4().hex
        self.assertEqual(self.request("GET", f"/api/media/{missing}")[0], 404)
        self.assertEqual(self.request("GET", f"/api/jobs/{missing}")[0], 404)
        self.assertEqual(self.request("POST", f"/api/media/{missing}/stems")[0], 404)
        self.assertEqual(self.request("GET", "/api/nope")[0], 404)

        status, body, _ = self.request("GET", "/")
        self.assertEqual((status, body), (200, b"<h1>Karaoke</h1>"))
        status, body, _ = self.request("GET", "/app.js")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"console.log('ok')")
        self.assertEqual(self.request("GET", "/../PRODUCT-SPEC.md")[0], 404)

    def test_direct_resolution_is_cached_and_files_are_unique(self):
        first = self.resolve()
        second = self.resolve()
        self.assertEqual(first, second)
        self.assertEqual(first["provider"], "direct")
        self.assertEqual(first["title"], "song")
        self.assertEqual(first["size"], len(MEDIA))
        self.assertEqual(first["content_type"], "audio/mpeg")
        self.assertEqual(first["stems"], {"instrumental": None, "vocal": None})
        self.assertEqual(self.request("GET", f"/api/media/{first['id']}")[1], first)

        other = self.resolve(self.media_url + "?copy=1")
        self.assertNotEqual(first["id"], other["id"])
        first_path = Path(self.service.store.get_asset(first["id"])["source_path"])
        other_path = Path(self.service.store.get_asset(other["id"])["source_path"])
        self.assertNotEqual(first_path, other_path)
        self.assertEqual(first_path.parent.name, first["id"])
        self.assertEqual(other_path.parent.name, other["id"])

    def test_direct_html_error_is_not_saved_as_media(self):
        url = f"http://127.0.0.1:{self.media_server.server_port}/web.mp3"
        status, error, _ = self.request("POST", "/api/media/resolve", {"url": url})
        self.assertEqual(status, 422)
        self.assertIn("web page", error["error"])
        self.assertIsNone(self.service.store.get_asset_by_url(url))

    def test_non_direct_extractor_output_and_options(self):
        cookies = self.root / "cookies.txt"
        cookies.write_text("# Netscape", encoding="utf-8")
        commands = []

        def extract(command, **kwargs):
            commands.append(command)
            output = Path(command[command.index("-o") + 1].replace("%(ext)s", "wav"))
            output.write_bytes(b"extracted audio")
            return subprocess.CompletedProcess(
                command, 0,
                stdout=json.dumps({"title": "Artist - Song", "artist": "Artist"}),
                stderr="",
            )

        with mock.patch.dict("os.environ", {
            "YT_DLP_COOKIES_FILE": str(cookies), "YT_DLP_PROXY": "socks5h://127.0.0.1:1080"
        }), mock.patch("server.app.subprocess.run", side_effect=extract):
            asset = self.service.resolve_media("https://www.youtube.com/watch?v=abc")
        self.assertEqual(asset["provider"], "yt-dlp")
        self.assertEqual(asset["title"], "Artist - Song")
        self.assertEqual(asset["artist"], "Artist")
        self.assertEqual(Path(asset["source_path"]).read_bytes(), b"extracted audio")
        self.assertIn("--cookies", commands[0])
        self.assertIn(str(cookies), commands[0])
        self.assertIn("--proxy", commands[0])
        self.assertIn("socks5h://127.0.0.1:1080", commands[0])

    def test_source_range_requests(self):
        asset = self.resolve()
        url = f"/api/assets/{asset['id']}/source"
        status, body, headers = self.request("GET", url)
        self.assertEqual((status, body), (200, MEDIA))
        self.assertEqual(headers["Accept-Ranges"], "bytes")

        status, body, headers = self.request("GET", url, headers={"Range": "bytes=2-5"})
        self.assertEqual((status, body), (206, b"2345"))
        self.assertEqual(headers["Content-Range"], f"bytes 2-5/{len(MEDIA)}")

        status, body, headers = self.request("GET", url, headers={"Range": "bytes=-4"})
        self.assertEqual((status, body), (206, b"cdef"))
        self.assertEqual(headers["Content-Range"], f"bytes 12-15/{len(MEDIA)}")

        status, body, headers = self.request("GET", url, headers={"Range": "bytes=10-"})
        self.assertEqual((status, body), (206, b"abcdef"))
        status, _, headers = self.request("GET", url, headers={"Range": "bytes=99-100"})
        self.assertEqual(status, 416)
        self.assertEqual(headers["Content-Range"], f"bytes */{len(MEDIA)}")
        self.assertEqual(self.request("GET", url, headers={"Range": "nonsense"})[0], 416)

    def test_asset_and_job_persistence(self):
        asset = self.resolve()
        store = Store(self.root / "data")
        persisted_asset = store.get_asset(asset["id"])
        self.assertEqual(persisted_asset["url"], self.media_url)

        job_id = uuid.uuid4().hex
        store.create_job(job_id, asset["id"])
        reloaded = KaraokeService(self.root / "data", start_worker=False)
        job = reloaded.store.get_job(job_id)
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["asset_id"], asset["id"])
        self.assertEqual([item["id"] for item in reloaded.store.unfinished_jobs()], [job_id])

    def test_plain_lyrics_use_gaudio_sync_after_stems(self):
        asset = self.resolve()
        fake = FakeGaudio()
        self.service.gaudio = fake

        def save_result(url, destination, timeout=180):
            if MODEL_LYRICS in url:
                destination.write_text("0.0,synchronized,1.0\n", encoding="utf-8")
            else:
                destination.write_bytes(b"stem")
            return 4

        with mock.patch("server.app.lyrics.fetch_lyrics", return_value={
            "source": "lrclib", "has_sync": False,
            "lines": [{"time": None, "text": "plain words"}],
        }), mock.patch("server.app._download_url_to", side_effect=save_result):
            _, job, _ = self.request("POST", f"/api/media/{asset['id']}/stems", {})
            for _ in range(100):
                _, current, _ = self.request("GET", f"/api/jobs/{job['id']}")
                if current["status"] in ("ready", "failed"):
                    break
                time.sleep(0.02)
        self.assertEqual(current["status"], "ready", current)
        self.assertEqual(fake.models, [MODEL_INSTRUMENTAL, MODEL_VOCAL, MODEL_LYRICS])
        self.assertEqual(current["result"]["lyrics_source"], "gaudio")
        self.assertEqual(current["result"]["lyrics"][0]["text"], "synchronized")
        self.assertEqual(current["result"]["lyrics"][0]["time"], 0.0)

    def test_stem_worker_generates_both_per_asset_outputs_and_ranges(self):
        asset = self.resolve()
        fake = FakeGaudio()
        self.service.gaudio = fake

        def save_result(url, destination, timeout=180):
            destination.write_bytes((model := url.rsplit("/", 1)[-1]).encode("utf-8"))
            return len(model)

        with mock.patch("server.app.lyrics.fetch_lyrics", return_value={
            "source": "lrclib", "has_sync": True, "lines": [{"time": 0.0, "text": "hello"}]
        }), mock.patch("server.app._download_url_to", side_effect=save_result):
            status, job, _ = self.request("POST", f"/api/media/{asset['id']}/stems", {})
            self.assertEqual(status, 202)
            self.assertEqual(job["status"], "queued")
            for _ in range(100):
                _, current, _ = self.request("GET", f"/api/jobs/{job['id']}")
                if current["status"] in ("ready", "failed"):
                    break
                time.sleep(0.02)
            self.assertEqual(current["status"], "ready", current)
            self.assertEqual(current["result"]["lyrics_source"], "lrclib")
            self.assertEqual(set(current["result"]["stems"]), {"instrumental", "vocal"})
            self.assertEqual(fake.models, [MODEL_INSTRUMENTAL, MODEL_VOCAL])

            status, duplicate, _ = self.request("POST", f"/api/media/{asset['id']}/stems", {})
            self.assertEqual(status, 200)
            self.assertEqual(duplicate["id"], job["id"])

        stored = self.service.store.get_asset(asset["id"])
        instrumental_path = Path(stored["instrumental_path"])
        vocal_path = Path(stored["vocal_path"])
        self.assertEqual(instrumental_path.parent.name, asset["id"])
        self.assertEqual(vocal_path.parent.name, asset["id"])
        self.assertNotEqual(instrumental_path, vocal_path)

        status, body, _ = self.request("GET", f"/api/assets/{asset['id']}/stems/instrumental")
        self.assertEqual(status, 200)
        self.assertEqual(body, MODEL_INSTRUMENTAL.encode() + b".mp3")
        status, body, headers = self.request(
            "GET", f"/api/assets/{asset['id']}/stems/vocal", headers={"Range": "bytes=0-4"}
        )
        self.assertEqual(status, 206)
        self.assertEqual(body, MODEL_VOCAL.encode()[:5])
        refreshed = self.request("GET", f"/api/media/{asset['id']}")[1]
        self.assertTrue(all(refreshed["stems"].values()))


if __name__ == "__main__":
    unittest.main()
