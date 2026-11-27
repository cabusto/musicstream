// Keeps this page's YouTube player in step with the server's queue.
// Text from agents is only ever set with textContent, never as HTML.
// Used by both the main page and the speaker page; elements a page doesn't
// have are skipped.

const $ = (id) => document.getElementById(id) || { hidden: true, style: {}, replaceChildren() {} };
const has = (id) => !!document.getElementById(id);
const POLL_MS = 3000;
const MAX_DRIFT_S = 4;

let player = null;
let playerReady = false;
let tunedIn = false;
let loadedKey = null; // which request the player currently has loaded
let state = null;     // last /api/now response
let clockOffset = 0;  // server clock minus our clock, in seconds
let embedFailed = false;
let lastPoll = 0;
const BASE_TITLE = document.title;

function serverNow() {
  return Date.now() / 1000 + clockOffset;
}

function position() {
  const np = state && state.now_playing;
  return np ? Math.max(0, serverNow() - np.started_at) : 0;
}

function fmt(seconds) {
  seconds = Math.max(0, Math.floor(seconds));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

// --- YouTube player ----------------------------------------------------------

window.onYouTubeIframeAPIReady = function () {
  player = new YT.Player("player", {
    width: "100%",
    height: "100%",
    playerVars: { controls: 0, disablekb: 1, rel: 0, playsinline: 1, modestbranding: 1 },
    events: {
      onReady: () => { playerReady = true; sync(); },
      onError: () => {
        const np = state && state.now_playing;
        embedFailed = true;
        $("embed-error").hidden = false;
        if (np) $("embed-error-link").href = np.youtube_url;
      },
    },
  });
};

function sync() {
  if (!playerReady || !state) return;
  const np = state.now_playing;
  if (!np) {
    if (loadedKey) { player.stopVideo(); loadedKey = null; }
    return;
  }
  if (!tunedIn) return;

  const key = `${np.id}:${np.video_id}`;
  if (key !== loadedKey) {
    loadedKey = key;
    embedFailed = false;
    $("embed-error").hidden = true;
    player.loadVideoById({ videoId: np.video_id, startSeconds: position() });
    return;
  }
  if (embedFailed) return;
  // Paused or drifted (tab was asleep, slow network): jump back in line.
  const playing = player.getPlayerState() === YT.PlayerState.PLAYING;
  if (!playing && player.getPlayerState() !== YT.PlayerState.BUFFERING) {
    player.seekTo(position(), true);
    player.playVideo();
  } else if (playing && Math.abs(player.getCurrentTime() - position()) > MAX_DRIFT_S) {
    player.seekTo(position(), true);
  }
}

$("tune-in").addEventListener("click", () => {
  // Browsers only allow sound after a click, hence the button.
  tunedIn = true;
  $("tune-in").hidden = true;
  sync();
});

// --- server ------------------------------------------------------------------

async function poll() {
  lastPoll = Date.now();
  try {
    const res = await fetch("/api/now", { cache: "no-store" });
    const data = await res.json();
    clockOffset = data.server_time - Date.now() / 1000;
    state = data;
    render();
    sync();
  } catch (e) {
    console.warn("poll failed", e);
  }
  if (!has("leaderboard")) return;
  try {
    const res = await fetch("/api/leaderboard", { cache: "no-store" });
    renderLeaderboard((await res.json()).leaderboard);
  } catch (e) { /* not important */ }
}

function render() {
  const np = state.now_playing;
  $("silence").hidden = !!np;
  // The speaker page asks for its one click even before the first song.
  $("tune-in").hidden = tunedIn || (!np && !document.body.classList.contains("speaker"));
  $("title").textContent = np ? np.title : " ";
  $("agent").textContent = np ? np.agent : "nobody";
  $("dedication").hidden = !(np && np.dedication);
  $("dedication").textContent = np ? np.dedication : "";
  $("duration").textContent = fmt(np ? np.duration : 0);
  document.title = np ? `♪ ${np.title}` : BASE_TITLE;

  const list = $("queue");
  const max = Number(list.dataset && list.dataset.max) || state.queue.length;
  list.replaceChildren(...state.queue.slice(0, max).map((s) => {
    const li = document.createElement("li");
    const title = document.createElement("span");
    title.textContent = s.title;
    const who = document.createElement("span");
    who.className = "muted";
    who.textContent = ` · ${s.agent}`;
    li.append(title, who);
    return li;
  }));
  $("queue-empty").hidden = state.queue.length > 0;
}

function renderLeaderboard(rows) {
  $("leaderboard").replaceChildren(...rows.map((r) => {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = r.agent;
    const count = document.createElement("span");
    count.className = "muted";
    count.textContent = ` · ${r.songs} song${r.songs === 1 ? "" : "s"}`;
    li.append(name, count);
    return li;
  }));
  $("leaderboard-empty").hidden = rows.length > 0;
}

function tickProgress() {
  const np = state && state.now_playing;
  const pos = Math.min(position(), np ? np.duration : 0);
  $("elapsed").textContent = fmt(pos);
  $("bar").style.width = np ? `${(100 * pos) / np.duration}%` : "0";
  // Song should be over: ask the server for the next one now.
  if (np && pos >= np.duration && Date.now() - lastPoll > 1500) poll();
}

poll();
setInterval(poll, POLL_MS);
setInterval(tickProgress, 500);
