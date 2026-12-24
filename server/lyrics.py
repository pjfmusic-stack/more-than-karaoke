"""LRCLIB lyrics lookup and LRC normalization (stdlib only)."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from typing import Any


LRC_TIME = re.compile(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]")
USER_AGENT = "MoreThanKaraoke/1.0 (+https://lrclib.net)"


def parse_lrc(lrc_text: str) -> list[dict[str, Any]]:
    """Parse timestamped LRC lines, including repeated timestamps on one line."""
    lines: list[dict[str, Any]] = []
    for raw in lrc_text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        matches = list(LRC_TIME.finditer(raw))
        if not matches:
            continue
        text = LRC_TIME.sub("", raw).strip()
        for match in matches:
            minutes, seconds = int(match.group(1)), int(match.group(2))
            fraction = float("0." + (match.group(3) or "0").ljust(3, "0"))
            lines.append({"time": minutes * 60 + seconds + fraction, "text": text})
    lines.sort(key=lambda line: line["time"])
    return lines


# Backwards-compatible name used by the legacy implementation.
_parse_lrc = parse_lrc


def plain_lines(text: str) -> list[dict[str, Any]]:
    return [{"time": None, "text": line} for line in text.splitlines() if line.strip()]


def _result(track: dict[str, Any], title: str, artist: str) -> dict[str, Any] | None:
    synced = track.get("syncedLyrics") or ""
    lines = parse_lrc(synced) if synced else []
    has_sync = bool(lines)
    if not lines:
        lines = plain_lines(track.get("plainLyrics") or "")
    if not lines:
        return None
    return {
        "source": "lrclib",
        "title": track.get("trackName") or title,
        "artist": track.get("artistName") or artist,
        "has_sync": has_sync,
        "lines": lines,
    }


def fetch_lrclib(title: str, artist: str = "", duration: float | None = None) -> dict[str, Any] | None:
    if not title.strip():
        return None
    query = f"{title} {artist}".strip()
    url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": query})
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            results = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    if not isinstance(results, list):
        return None

    candidates: list[tuple[tuple[int, float], dict[str, Any]]] = []
    for track in results:
        if not isinstance(track, dict) or not track.get("trackName"):
            continue
        normalized = _result(track, title, artist)
        if normalized is None:
            continue
        distance = 0.0
        if duration is not None and isinstance(track.get("duration"), (int, float)):
            distance = abs(float(track["duration"]) - duration)
        candidates.append(((1 if normalized["has_sync"] else 0, -distance), normalized))
    if not candidates:
        return None
    return max(candidates, key=lambda candidate: candidate[0])[1]


def fetch_lyrics(title: str, artist: str = "", duration: float | None = None) -> dict[str, Any] | None:
    return fetch_lrclib(title, artist, duration)
