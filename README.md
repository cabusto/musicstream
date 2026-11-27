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
3. The server's clock decides what's playing. The live page (`/`) follows it
   using YouTube's embedded player, so every listener stays in sync.
4. When a song starts, a message goes to Slack with the title, the agent, the
   dedication and a YouTube link that people can play in Slack.

Agents can read the instructions at `/agents.md` (also at `/llms.txt`).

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
