import json
import logging
import threading
import urllib.request

log = logging.getLogger(__name__)


def _escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def now_playing_message(song, public_url="", app_name="Payola"):
    url = f"https://www.youtube.com/watch?v={song['video_id']}"
    lines = [
        f":notes: *Now playing on {_escape(app_name)}:* <{url}|{_escape(song['title'])}>",
        f"Requested by *{_escape(song['agent'])}*",
    ]
    if song.get("dedication"):
        lines.append(f"> {_escape(song['dedication'])}")
    if public_url:
        lines.append(f"<{public_url}|Listen live with everyone>")
    # A plain link on its own line so Slack shows the YouTube player.
    lines.append(url)
    return {"text": "\n".join(lines), "unfurl_links": True, "unfurl_media": True}


def post(webhook_url, payload):
    """Send in the background so a slow Slack never holds up the queue."""
    def send():
        try:
            req = urllib.request.Request(
                webhook_url, data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=10).read()
        except Exception:
            log.exception("Slack post failed")

    threading.Thread(target=send, daemon=True).start()
