# More Than Karaoke backend

Python 3.11+ standard-library HTTP server with SQLite-persistent media assets and background Gaudio stem jobs. No Python packages are required for direct media URLs. Install `yt-dlp` to resolve YouTube, Vimeo, SoundCloud, generic pages, and other extractor-supported links.

## Run

From the `more-than-karaoke` directory:

```sh
python3 -m server --host 127.0.0.1 --port 8902
```

For non-direct media links, create the project environment:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m server --host 127.0.0.1 --port 8902
```

The server uses the sibling `web/` directory for `/` and static files. Media, stems, lyrics, and the SQLite database live under `~/.local/share/more-than-karaoke` by default. Each asset has its own directory.

## Environment variables

- `GAUDIO_API_KEY`: Gaudio API key. Required for stem separation and Gaudio lyric synchronization.
- `GAUDIO_API_KEY_FILE`: optional path to a UTF-8 file containing the key. `GAUDIO_API_KEY` takes precedence.
- `MTKA_DATA_DIR`: persistent database and per-asset file directory. Overrides the default above.
- `MTKA_MAX_MEDIA_BYTES`: maximum downloaded media size; default is 2 GiB.
- `YT_DLP_COOKIES_FILE`: optional Netscape-format cookies file for yt-dlp.
- `YT_DLP_PROXY`: optional proxy URL passed to yt-dlp. Legacy `YT_PROXY` is also accepted.
- `MTKA_WEB_ROOT`: optional static web root used by `python -m server`.
- `MTKA_HTTP_LOG`: set to a nonempty value to enable HTTP request logs.
- `HOST`, `PORT`: listen address defaults; command-line flags take precedence.

If no cookie path is set, yt-dlp also checks `web/../cookies.txt` (the project-level `cookies.txt`) and `~/.config/yt-dlp/cookies.txt`.

## API

- `GET /api/health`
- `POST /api/media/resolve` with `{"url":"https://…"}`
- `GET /api/media/{asset_id}`
- `GET /api/assets/{asset_id}/source`
- `GET /api/assets/{asset_id}/stems/instrumental`
- `GET /api/assets/{asset_id}/stems/vocal`
- `POST /api/media/{asset_id}/stems`
- `GET /api/jobs/{job_id}`

Source and stem responses support single HTTP byte ranges. Stem requests return a durable queued job; poll the job until it is `ready` or `failed`. Completed and active duplicate stem jobs are reused. Queued and interrupted jobs are recovered when the server restarts.

## Tests

From the `more-than-karaoke` directory:

```sh
python3 -m unittest discover -s tests -v
```

Tests use temporary directories, local HTTP servers, and mocks. They do not require Gaudio credentials, yt-dlp, or internet access.
