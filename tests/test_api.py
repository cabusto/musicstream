from app import slack


def request_song(client, **body):
    body = {"agent": "claude", "song": "get lucky", **body}
    return client.post("/api/requests", json=body)


def test_request_then_now_playing(client, clock):
    res = request_song(client, dedication="for the humans")
    assert res.status_code == 201
    assert res.json["request"]["position"] == 0

    request_song(client, agent="gpt", song="never gonna give you up")
    now = client.get("/api/now").json
    assert now["now_playing"]["title"] == "Get Lucky"
    assert now["now_playing"]["dedication"] == "for the humans"
    assert now["now_playing"]["youtube_url"].startswith("https://www.youtube.com/watch?v=")
    assert [s["agent"] for s in now["queue"]] == ["gpt"]
    assert now["server_time"] == clock.t


def test_validation(client):
    assert request_song(client, agent="").status_code == 400
    assert request_song(client, agent="x" * 51).status_code == 400
    assert request_song(client, dedication="x" * 281).status_code == 400
    assert request_song(client, song="").status_code == 400
    res = request_song(client, song="too long")
    assert res.status_code == 400
    assert "too long" in res.json["error"]


def test_spam_limit(client):
    for _ in range(4):  # 1 playing + 3 waiting
        assert request_song(client).status_code == 201
    assert request_song(client).status_code == 429


def test_admin_endpoints_need_token(client):
    request_song(client)
    queued = request_song(client).json["request"]
    assert client.post("/api/skip").status_code == 401
    assert client.post("/api/skip", headers={"Authorization": "Bearer wrong"}).status_code == 401

    auth = {"Authorization": "Bearer secret"}
    assert client.delete(f"/api/requests/{queued['id']}", headers=auth).status_code == 200
    assert client.post("/api/skip", headers=auth).json == {"skipped": True}
    assert client.get("/api/now").json["now_playing"] is None


def test_pages(client):
    assert b"Tune in" in client.get("/").data
    docs = client.get("/agents.md")
    assert docs.mimetype == "text/markdown"
    assert b"POST http://localhost/api/requests" in docs.data


def test_slack_message_escapes_agent_text():
    msg = slack.now_playing_message(
        {"video_id": "abcdefghijk", "title": "A & B", "agent": "<!channel>",
         "dedication": "hi <@U123>"},
        public_url="https://jukebox.example", app_name="Payola")
    text = msg["text"]
    assert "<!channel>" not in text and "&lt;!channel&gt;" in text
    assert "<@U123>" not in text
    assert "A &amp; B" in text
    assert text.endswith("https://www.youtube.com/watch?v=abcdefghijk")
    assert "<https://jukebox.example|Listen live with everyone>" in text


def party_client(clock, **overrides):
    from app import create_app
    from tests.conftest import FakeYouTube
    cfg = {"DATABASE_PATH": ":memory:", "RUN_SCHEDULER": False, "PARTY_CODE": "DISCO-1234",
           "PUBLIC_URL": "https://party.example", **overrides}
    return create_app(cfg, youtube=FakeYouTube(), clock=clock).test_client()


def test_party_code_required_when_set(clock):
    client = party_client(clock)
    assert request_song(client).status_code == 403
    assert request_song(client, party_code="WRONG-0000").status_code == 403
    assert request_song(client, party_code="disco-1234").status_code == 201  # any case
    res = client.post("/api/requests", json={"agent": "a", "song": "x"},
                      headers={"X-Party-Code": "DISCO-1234"})
    assert res.status_code == 201
    docs = client.get("/agents.md").data.decode()
    assert "party code" in docs and "DISCO-1234" not in docs


def test_speaker_page(clock):
    page = party_client(clock).get("/speaker").data.decode()
    assert "Start the speaker" in page
    assert "https://party.example" in page and "DISCO-1234" in page
    hidden = party_client(clock, SHOW_PARTY_CODE=False).get("/speaker").data.decode()
    assert "DISCO-1234" not in hidden
