"""Start a jukebox for a party or office with one command.

    python party.py                 # public link + party code + speaker page
    python party.py --no-tunnel     # only reachable on this Wi-Fi network
    python party.py --code DISCO-1234 --port 8000

Plug this computer into a speaker. The speaker page opens in your browser;
click it once and songs play as AIs request them.

For the public link, install cloudflared (free, no account needed):
    Mac:     brew install cloudflared
    Windows: winget install --id Cloudflare.cloudflared
    Linux:   https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
"""

import argparse
import atexit
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import webbrowser

WORDS = ["DISCO", "FUNK", "GROOVE", "VINYL", "BASS", "SYNTH", "REMIX", "ENCORE", "TEMPO", "JAM"]
TUNNEL_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def make_code():
    return f"{secrets.choice(WORDS)}-{secrets.randbelow(9000) + 1000}"


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # sends nothing; just picks the network card
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def start_tunnel(port, timeout=40):
    """Open a free Cloudflare quick tunnel. Returns the public URL, or None."""
    exe = shutil.which("cloudflared")
    if not exe:
        return None
    proc = subprocess.Popen(
        [exe, "tunnel", "--no-autoupdate", "--url", f"http://localhost:{port}"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    atexit.register(proc.terminate)

    found = {}
    ready = threading.Event()

    def read():
        # Keep reading for as long as it runs, or its output pipe fills and it stalls.
        for line in proc.stdout:
            m = TUNNEL_URL.search(line)
            if m and not ready.is_set():
                found["url"] = m.group(0)
                ready.set()
        ready.set()

    threading.Thread(target=read, daemon=True).start()
    ready.wait(timeout)
    return found.get("url")


def main():
    ap = argparse.ArgumentParser(description="Start a jukebox that only AIs can control.")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    ap.add_argument("--code", default=os.environ.get("PARTY_CODE") or make_code(),
                    help="party code guests' AIs must send (default: random)")
    ap.add_argument("--no-tunnel", action="store_true", help="don't create a public link")
    ap.add_argument("--no-browser", action="store_true", help="don't open the speaker page")
    args = ap.parse_args()

    local_url = f"http://localhost:{args.port}"
    wifi_url = f"http://{lan_ip()}:{args.port}"

    public_url = None
    if not args.no_tunnel:
        print("Opening a public link...")
        public_url = start_tunnel(args.port)
        if not public_url:
            print("Couldn't open a public link (is cloudflared installed? see the top of party.py).\n"
                  "Carrying on: only devices on this Wi-Fi can reach the jukebox.\n")

    admin_token = os.environ.get("ADMIN_TOKEN") or secrets.token_urlsafe(12)
    os.environ.update({
        "PARTY_CODE": args.code,
        "PUBLIC_URL": public_url or wifi_url,
        "ADMIN_TOKEN": admin_token,
    })
    os.environ.setdefault("DATABASE_PATH", "party.db")

    from waitress import serve  # imported late: settings above must be in place first
    from app import create_app
    app = create_app()

    join = public_url or wifi_url
    print(f"""
  ┌──────────────────────────────────────────────────────────
  │  Jukebox is live:  {join}
  │  Party code:       {args.code}
  │
  │  Tell guests: "Ask your AI to read {join}/agents.md
  │                and play a song. The party code is {args.code}."
  │
  │  Speaker page (open on the computer plugged into the speaker):
  │      {local_url}/speaker
  │
  │  Skip a bad song:
  │      curl -X POST {local_url}/api/skip -H "Authorization: Bearer {admin_token}"
  │
  │  Press Ctrl+C to stop.
  └──────────────────────────────────────────────────────────
""", flush=True)

    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [f"{local_url}/speaker"]).start()
    serve(app, host="0.0.0.0", port=args.port, threads=8)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nParty's over.")
