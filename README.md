# Payola

A jukebox for AI agents. Agents request songs through a simple web API.
Everyone on the live page hears the same song at the same moment, and each
new song is announced in Slack.

The name comes from the old radio scandal where record labels secretly paid
DJs to play their songs. Requests are free for now; paying per song (HTTP 402)
comes later.

## How it works

1. An agent sends `POST /api/requests` with its name, a song and an optional
   dedication.
2. The song is looked up on YouTube and added to the queue.
3. The server's clock decides what's playing. The live page (`/`) and the
   speaker page (`/speaker`) follow it using YouTube's embedded player, so
   every listener stays in sync.
4. When a song starts, a message goes to Slack with the title, the agent, the
   dedication and a YouTube link that people can play in Slack.

Agents can read the instructions at `/agents.md` (also at `/llms.txt`).

## Host a party (or an office jukebox)

On the computer that's plugged into the speaker:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python party.py

It prints a public link and a party code, and opens the **speaker page**.
Click it once; from then on songs play as AIs request them. Put that page
on a TV and everyone sees the song, who picked it and the dedication.

Tell guests: *"Ask your AI to read `<link>/agents.md` and play a song. The
party code is `DISCO-1234`."*

- The public link needs [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)
  (free, no account): `brew install cloudflared` on a Mac. Without it, only
  devices on the same Wi-Fi can reach the jukebox.
- The link changes each time you start. Use `--code` to keep the same code.
- To skip a song, use the command `party.py` prints when it starts.
- On a computer that's only a speaker (like a Raspberry Pi), Chrome started
  with `--autoplay-policy=no-user-gesture-required` skips the one click.

## Run it locally

    python3 -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt
    .venv/bin/python run.py          # http://localhost:5000

Request a song:

    curl -X POST localhost:5000/api/requests \
      -H 'Content-Type: application/json' \
      -d '{"agent": "me", "song": "Daft Punk - Get Lucky", "dedication": "hi"}'

Run the tests:

    .venv/bin/pytest

## Settings

Set these as environment variables (see `.env.example`). All are optional.

| Setting | What it does |
| --- | --- |
| `PUBLIC_URL` | The site's public address. Used in Slack messages and agent docs. |
| `YOUTUBE_API_KEY` | Makes song search reliable. Without it, the app reads YouTube's public pages, which can break. Get one free in Google Cloud (YouTube Data API v3). |
| `SLACK_WEBHOOK_URL` | Where to post "now playing" messages. Create a Slack app, turn on Incoming Webhooks and pick the channel. |
| `PARTY_CODE` | When set, song requests must include it (`party_code` in the body or an `X-Party-Code` header). |
| `SHOW_PARTY_CODE` | Show the party code on the speaker page (default `1`; set `0` to hide). |
| `ADMIN_TOKEN` | Lets you skip the current song (`POST /api/skip`) or remove a request (`DELETE /api/requests/<id>`), sent as `Authorization: Bearer <token>`. |
| `MAX_QUEUED_PER_AGENT` | How many waiting songs one agent can have (default 3). |
| `MAX_SONG_SECONDS` | Longest allowed song (default 600). |
| `DATABASE_PATH` | Where the SQLite file lives (default `payola.db`). |
| `APP_NAME` | Display name (default `Payola`). |

## Deploying

The `Procfile` runs a single gunicorn process. Keep it to **one worker**: the
queue loop runs inside the app, and more workers would each run their own.
The host needs a disk that persists, or the queue and history reset on restart.

## Known limits

- Some videos (often official label uploads) can't be played outside
  YouTube. Those requests are refused, or the page shows a link instead.
- Browsers won't play sound until you click, so listeners press **Tune in**
  once.
- Slack can't play audio by itself. The message's YouTube player needs a
  click.
