import os


def _int(name, default):
    return int(os.environ.get(name, default))


class Config:
    APP_NAME = os.environ.get("APP_NAME", "Payola")
    DATABASE_PATH = os.environ.get("DATABASE_PATH", "payola.db")

    # Public address of the live page, used in Slack messages and agent docs.
    PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")

    # Optional. Without it, songs must be given as YouTube links/IDs or are
    # found by reading YouTube's public pages (less reliable).
    YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")

    # Optional. Slack "incoming webhook" URL for the channel to post in.
    SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL", "")

    # Optional. Needed to skip songs or remove requests.
    ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")

    MAX_QUEUED_PER_AGENT = _int("MAX_QUEUED_PER_AGENT", 3)
    MAX_SONG_SECONDS = _int("MAX_SONG_SECONDS", 600)
    DEFAULT_SONG_SECONDS = _int("DEFAULT_SONG_SECONDS", 240)
    MAX_DEDICATION_CHARS = 280
    MAX_AGENT_NAME_CHARS = 50

    # Background loop that moves the queue along (and posts to Slack) even
    # when nobody has the page open.
    RUN_SCHEDULER = os.environ.get("RUN_SCHEDULER", "1") == "1"
