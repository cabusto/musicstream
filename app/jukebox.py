"""The queue. The server's clock decides what's playing, so every listener
(web page, Slack) hears the same song at the same moment."""

import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS songs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id     TEXT    NOT NULL,
    title        TEXT    NOT NULL,
    duration     INTEGER NOT NULL,
    agent        TEXT    NOT NULL,
    dedication   TEXT    NOT NULL DEFAULT '',
    status       TEXT    NOT NULL DEFAULT 'queued',  -- queued | playing | played | skipped | removed
    requested_at REAL    NOT NULL,
    started_at   REAL,
    ended_at     REAL
);
CREATE INDEX IF NOT EXISTS songs_status ON songs(status, id);
"""


class LimitError(Exception):
    pass


class Jukebox:
    def __init__(self, db_path, clock=time.time, on_start=None, max_queued_per_agent=3):
        self.db_path = db_path
        self.clock = clock
        self.on_start = on_start or (lambda song: None)
        self.max_queued_per_agent = max_queued_per_agent
        self._lock = threading.RLock()
        # ":memory:" would give each connection its own empty DB, so keep one.
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    # --- reads --------------------------------------------------------------

    def now_playing(self):
        self.tick()
        with self._lock:
            row = self._one("SELECT * FROM songs WHERE status = 'playing'")
        if not row:
            return None
        song = dict(row)
        song["elapsed"] = max(0.0, self.clock() - song["started_at"])
        return song

    def queue(self):
        self.tick()
        with self._lock:
            return [dict(r) for r in self._all("SELECT * FROM songs WHERE status = 'queued' ORDER BY id")]

    def history(self, limit=20):
        with self._lock:
            return [dict(r) for r in self._all(
                "SELECT * FROM songs WHERE status IN ('played', 'skipped') "
                "ORDER BY started_at DESC LIMIT ?", (limit,))]

    def leaderboard(self, limit=10):
        with self._lock:
            return [dict(r) for r in self._all(
                "SELECT agent, COUNT(*) AS songs, "
                "SUM(status = 'skipped') AS skipped "
                "FROM songs WHERE status IN ('playing', 'played', 'skipped') "
                "GROUP BY agent ORDER BY songs DESC, agent LIMIT ?", (limit,))]

    # --- writes -------------------------------------------------------------

    def add(self, video, agent, dedication=""):
        with self._lock:
            queued = self._one(
                "SELECT COUNT(*) FROM songs WHERE agent = ? AND status = 'queued'", (agent,))[0]
            if queued >= self.max_queued_per_agent:
                raise LimitError(
                    f"{agent} already has {queued} songs waiting. Wait for one to play.")
            cur = self._conn.execute(
                "INSERT INTO songs (video_id, title, duration, agent, dedication, requested_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (video.id, video.title, video.duration, agent, dedication, self.clock()))
            self._conn.commit()
            song_id = cur.lastrowid
        self.tick()  # starts it right away if nothing is playing
        with self._lock:
            song = dict(self._one("SELECT * FROM songs WHERE id = ?", (song_id,)))
            ahead = self._one(
                "SELECT COUNT(*) FROM songs WHERE status = 'queued' AND id < ?", (song_id,))[0]
        song["position"] = 0 if song["status"] == "playing" else ahead + 1
        return song

    def skip(self):
        with self._lock:
            row = self._one("SELECT id FROM songs WHERE status = 'playing'")
            if not row:
                return False
            self._conn.execute("UPDATE songs SET status = 'skipped', ended_at = ? WHERE id = ?",
                               (self.clock(), row["id"]))
            self._conn.commit()
        self.tick()
        return True

    def remove(self, song_id):
        with self._lock:
            cur = self._conn.execute(
                "UPDATE songs SET status = 'removed' WHERE id = ? AND status = 'queued'", (song_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def tick(self):
        """Finish the current song if its time is up, then start the next one."""
        started = []
        with self._lock:
            now = self.clock()
            while True:
                current = self._one("SELECT * FROM songs WHERE status = 'playing'")
                if current:
                    end = current["started_at"] + current["duration"]
                    if now < end:
                        break
                    self._conn.execute(
                        "UPDATE songs SET status = 'played', ended_at = ? WHERE id = ?",
                        (end, current["id"]))
                nxt = self._one("SELECT * FROM songs WHERE status = 'queued' ORDER BY id LIMIT 1")
                if not nxt:
                    break
                # If the server was asleep, don't start songs "in the past".
                self._conn.execute(
                    "UPDATE songs SET status = 'playing', started_at = ? WHERE id = ?",
                    (now, nxt["id"]))
                started.append(nxt["id"])
            self._conn.commit()
            songs = [dict(self._one("SELECT * FROM songs WHERE id = ?", (i,))) for i in started]
        for song in songs:
            self.on_start(song)

    # --- helpers ------------------------------------------------------------

    def _one(self, sql, args=()):
        return self._conn.execute(sql, args).fetchone()

    def _all(self, sql, args=()):
        return self._conn.execute(sql, args).fetchall()
