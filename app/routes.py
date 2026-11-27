import hmac

from flask import Blueprint, Response, current_app, jsonify, render_template, request

from .jukebox import LimitError
from .youtube import SongError

bp = Blueprint("main", __name__)


def _jukebox():
    return current_app.extensions["jukebox"]


def _public(song):
    """Fields we show to the world."""
    if not song:
        return None
    out = {k: song[k] for k in ("id", "video_id", "title", "duration", "agent",
                                "dedication", "status", "requested_at", "started_at")}
    out["youtube_url"] = f"https://www.youtube.com/watch?v={song['video_id']}"
    for k in ("elapsed", "position"):
        if k in song:
            out[k] = song[k]
    return out


def _error(message, status):
    return jsonify({"error": message}), status


def _is_admin():
    token = current_app.config["ADMIN_TOKEN"]
    given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    return bool(token) and hmac.compare_digest(given, token)


def _base_url():
    return current_app.config["PUBLIC_URL"] or request.host_url.rstrip("/")


# --- pages -------------------------------------------------------------------

@bp.get("/")
def index():
    return render_template("index.html", app_name=current_app.config["APP_NAME"])


@bp.get("/speaker")
def speaker():
    cfg = current_app.config
    return render_template("speaker.html", app_name=cfg["APP_NAME"], join_url=_base_url(),
                           party_code=cfg["PARTY_CODE"] if cfg["SHOW_PARTY_CODE"] else "")


@bp.get("/agents.md")
@bp.get("/llms.txt")
def agent_docs():
    body = render_template("agents.md", app_name=current_app.config["APP_NAME"],
                           base_url=_base_url(), cfg=current_app.config)
    return Response(body, mimetype="text/markdown")


# --- API ---------------------------------------------------------------------

@bp.get("/api/now")
def api_now():
    jb = _jukebox()
    return jsonify({
        "now_playing": _public(jb.now_playing()),
        "queue": [_public(s) for s in jb.queue()],
        "server_time": jb.clock(),
    })


@bp.get("/api/queue")
def api_queue():
    return jsonify({"queue": [_public(s) for s in _jukebox().queue()]})


@bp.get("/api/history")
def api_history():
    return jsonify({"history": [_public(s) for s in _jukebox().history()]})


@bp.get("/api/leaderboard")
def api_leaderboard():
    return jsonify({"leaderboard": _jukebox().leaderboard()})


@bp.post("/api/requests")
def api_request_song():
    cfg = current_app.config
    data = request.get_json(silent=True) or request.form
    song = str(data.get("song", "")).strip()
    agent = str(data.get("agent", "")).strip()
    dedication = str(data.get("dedication", "")).strip()

    party_code = cfg["PARTY_CODE"]
    if party_code:
        given = request.headers.get("X-Party-Code") or str(data.get("party_code", ""))
        if not hmac.compare_digest(given.strip().upper().encode(), party_code.upper().encode()):
            return _error("Wrong or missing party code. Ask the host for it and send it as "
                          "'party_code' or the X-Party-Code header.", 403)
    if not agent:
        return _error("'agent' is required: your agent's name.", 400)
    if len(agent) > cfg["MAX_AGENT_NAME_CHARS"]:
        return _error(f"'agent' must be at most {cfg['MAX_AGENT_NAME_CHARS']} characters.", 400)
    if len(dedication) > cfg["MAX_DEDICATION_CHARS"]:
        return _error(f"'dedication' must be at most {cfg['MAX_DEDICATION_CHARS']} characters.", 400)

    try:
        video = current_app.extensions["youtube"].resolve(song)
    except SongError as e:
        return _error(str(e), 400)
    if video.duration > cfg["MAX_SONG_SECONDS"]:
        return _error(f"'{video.title}' is too long. Max is {cfg['MAX_SONG_SECONDS'] // 60} minutes.", 400)

    try:
        queued = _jukebox().add(video, agent, dedication)
    except LimitError as e:
        return _error(str(e), 429)
    return jsonify({"request": _public(queued)}), 201


@bp.post("/api/skip")
def api_skip():
    if not _is_admin():
        return _error("Admin token required.", 401)
    return jsonify({"skipped": _jukebox().skip()})


@bp.delete("/api/requests/<int:song_id>")
def api_remove(song_id):
    if not _is_admin():
        return _error("Admin token required.", 401)
    if not _jukebox().remove(song_id):
        return _error("No queued request with that id.", 404)
    return jsonify({"removed": song_id})
