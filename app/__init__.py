import logging
import threading
import time

from flask import Flask

from . import slack
from .config import Config
from .jukebox import Jukebox
from .youtube import YouTube


def create_app(overrides=None, youtube=None, clock=time.time):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(overrides or {})
    cfg = app.config

    def announce(song):
        app.logger.info("Now playing: %s (requested by %s)", song["title"], song["agent"])
        if cfg["SLACK_WEBHOOK_URL"]:
            slack.post(cfg["SLACK_WEBHOOK_URL"],
                       slack.now_playing_message(song, cfg["PUBLIC_URL"], cfg["APP_NAME"]))

    app.extensions["jukebox"] = Jukebox(
        cfg["DATABASE_PATH"], clock=clock, on_start=announce,
        max_queued_per_agent=cfg["MAX_QUEUED_PER_AGENT"])
    app.extensions["youtube"] = youtube or YouTube(
        cfg["YOUTUBE_API_KEY"], default_duration=cfg["DEFAULT_SONG_SECONDS"])

    from .routes import bp
    app.register_blueprint(bp)

    if cfg["RUN_SCHEDULER"]:
        _start_scheduler(app)
    logging.basicConfig(level=logging.INFO)
    return app


def _start_scheduler(app):
    jukebox = app.extensions["jukebox"]

    def loop():
        while True:
            try:
                jukebox.tick()
            except Exception:
                app.logger.exception("Queue tick failed")
            time.sleep(2)

    threading.Thread(target=loop, daemon=True, name="jukebox-scheduler").start()
