"""Turn whatever an agent sends ("Get Lucky Daft Punk", a YouTube link, an ID)
into a playable YouTube video with a title and length."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}


class SongError(Exception):
    """A problem with the requested song, safe to show to the agent."""


@dataclass
class Video:
    id: str
    title: str
    duration: int  # seconds

    @property
    def url(self):
        return f"https://www.youtube.com/watch?v={self.id}"


def extract_video_id(text):
    """Return the video ID if `text` is a YouTube link or bare ID, else None."""
    text = text.strip()
    if ID_RE.match(text):
        return text
    try:
        parsed = urllib.parse.urlparse(text if "://" in text else "https://" + text)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    candidate = None
    if host == "youtu.be":
        candidate = parsed.path.lstrip("/").split("/")[0]
    elif host in YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            candidate = urllib.parse.parse_qs(parsed.query).get("v", [None])[0]
        else:
            parts = parsed.path.strip("/").split("/")
            if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
                candidate = parts[1]
    return candidate if candidate and ID_RE.match(candidate) else None


def parse_iso_duration(value):
    """'PT1H2M3S' -> 3723"""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _http_get(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; jukebox-bot)",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.read().decode("utf-8", "replace")


class YouTube:
    API = "https://www.googleapis.com/youtube/v3"

    def __init__(self, api_key="", default_duration=240, fetch=_http_get):
        self.api_key = api_key
        self.default_duration = default_duration
        self.fetch = fetch

    def resolve(self, query):
        query = (query or "").strip()
        if not query:
            raise SongError("Tell us which song: a YouTube link or 'artist - title'.")
        video_id = extract_video_id(query) or self.search(query)
        return self.lookup(video_id)

    # --- search -------------------------------------------------------------

    def search(self, query):
        try:
            if self.api_key:
                data = json.loads(self.fetch(self._api_url("search", {
                    "part": "snippet", "type": "video", "videoEmbeddable": "true",
                    "maxResults": 1, "q": query,
                })))
                items = data.get("items") or []
                video_id = items[0]["id"]["videoId"] if items else None
            else:
                page = self.fetch("https://www.youtube.com/results?" +
                                  urllib.parse.urlencode({"search_query": query}))
                m = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', page)
                video_id = m.group(1) if m else None
        except (urllib.error.URLError, ValueError, KeyError) as e:
            raise SongError(f"Couldn't search YouTube right now ({e}). Try a YouTube link.")
        if not video_id:
            raise SongError(f"No YouTube results for '{query}'.")
        return video_id

    # --- lookup -------------------------------------------------------------

    def lookup(self, video_id):
        if self.api_key:
            return self._lookup_api(video_id)
        return self._lookup_keyless(video_id)

    def _lookup_api(self, video_id):
        try:
            data = json.loads(self.fetch(self._api_url("videos", {
                "part": "snippet,contentDetails,status", "id": video_id,
            })))
        except (urllib.error.URLError, ValueError) as e:
            raise SongError(f"Couldn't reach YouTube right now ({e}).")
        items = data.get("items") or []
        if not items:
            raise SongError(f"YouTube video {video_id} doesn't exist.")
        item = items[0]
        if not item.get("status", {}).get("embeddable", True):
            raise SongError("That video's owner doesn't allow it to play outside YouTube. Try another version.")
        duration = parse_iso_duration(item.get("contentDetails", {}).get("duration"))
        return Video(video_id, item["snippet"]["title"], duration or self.default_duration)

    def _lookup_keyless(self, video_id):
        watch_url = f"https://www.youtube.com/watch?v={video_id}"
        try:
            # oEmbed refuses (401/403) videos that can't be embedded.
            meta = json.loads(self.fetch("https://www.youtube.com/oembed?" +
                                         urllib.parse.urlencode({"url": watch_url, "format": "json"})))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SongError("That video's owner doesn't allow it to play outside YouTube. Try another version.")
            raise SongError(f"YouTube video {video_id} doesn't exist.")
        except (urllib.error.URLError, ValueError) as e:
            raise SongError(f"Couldn't reach YouTube right now ({e}).")

        duration = None
        try:
            m = re.search(r'"lengthSeconds":"(\d+)"', self.fetch(watch_url))
            duration = int(m.group(1)) if m else None
        except urllib.error.URLError:
            pass
        return Video(video_id, meta.get("title") or video_id, duration or self.default_duration)

    def _api_url(self, endpoint, params):
        return f"{self.API}/{endpoint}?" + urllib.parse.urlencode({**params, "key": self.api_key})
