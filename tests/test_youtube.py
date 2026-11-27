import io
import json
import urllib.error

import pytest

from app.youtube import SongError, YouTube, extract_video_id, parse_iso_duration

ID = "5NV6Rdv1a3I"


@pytest.mark.parametrize("text", [
    ID,
    f"https://www.youtube.com/watch?v={ID}",
    f"https://youtube.com/watch?v={ID}&list=abc&t=30",
    f"youtube.com/watch?v={ID}",
    f"https://youtu.be/{ID}?si=xyz",
    f"https://music.youtube.com/watch?v={ID}",
    f"https://www.youtube.com/shorts/{ID}",
    f"https://www.youtube.com/embed/{ID}",
])
def test_extract_video_id(text):
    assert extract_video_id(text) == ID


@pytest.mark.parametrize("text", ["Daft Punk - Get Lucky", "https://evil.com/watch?v=" + ID, ""])
def test_extract_video_id_rejects(text):
    assert extract_video_id(text) is None


def test_parse_iso_duration():
    assert parse_iso_duration("PT4M8S") == 248
    assert parse_iso_duration("PT1H2M3S") == 3723
    assert parse_iso_duration("PT45S") == 45
    assert parse_iso_duration("nonsense") is None


def fake_fetch(pages):
    def fetch(url):
        for fragment, body in pages.items():
            if fragment in url:
                if isinstance(body, Exception):
                    raise body
                return body
        raise AssertionError(f"unexpected url {url}")
    return fetch


def http_error(code):
    return urllib.error.HTTPError("u", code, "err", {}, io.BytesIO())


def test_keyless_search_and_lookup():
    yt = YouTube(fetch=fake_fetch({
        "/results?": f'junk "videoId":"{ID}" more "videoId":"zzzzzzzzzzz"',
        "/oembed?": json.dumps({"title": "Daft Punk - Get Lucky"}),
        "/watch?": '{"lengthSeconds":"248"}',
    }))
    v = yt.resolve("daft punk get lucky")
    assert (v.id, v.title, v.duration) == (ID, "Daft Punk - Get Lucky", 248)


def test_keyless_unknown_length_uses_default():
    yt = YouTube(default_duration=200, fetch=fake_fetch({
        "/oembed?": json.dumps({"title": "x"}),
        "/watch?": "no length here",
    }))
    assert yt.resolve(ID).duration == 200


def test_keyless_not_embeddable():
    yt = YouTube(fetch=fake_fetch({"/oembed?": http_error(401)}))
    with pytest.raises(SongError, match="doesn't allow"):
        yt.resolve(ID)


def test_api_search_and_lookup():
    yt = YouTube(api_key="k", fetch=fake_fetch({
        "/search?": json.dumps({"items": [{"id": {"videoId": ID}}]}),
        "/videos?": json.dumps({"items": [{
            "snippet": {"title": "Get Lucky"},
            "contentDetails": {"duration": "PT4M8S"},
            "status": {"embeddable": True},
        }]}),
    }))
    v = yt.resolve("get lucky")
    assert (v.id, v.title, v.duration) == (ID, "Get Lucky", 248)


def test_api_not_found_and_not_embeddable():
    yt = YouTube(api_key="k", fetch=fake_fetch({"/videos?": json.dumps({"items": []})}))
    with pytest.raises(SongError, match="doesn't exist"):
        yt.resolve(ID)
    yt = YouTube(api_key="k", fetch=fake_fetch({"/videos?": json.dumps({"items": [{
        "snippet": {"title": "x"}, "contentDetails": {"duration": "PT1M"},
        "status": {"embeddable": False}}]})}))
    with pytest.raises(SongError, match="doesn't allow"):
        yt.resolve(ID)


def test_search_with_no_results():
    yt = YouTube(fetch=fake_fetch({"/results?": "nothing"}))
    with pytest.raises(SongError, match="No YouTube results"):
        yt.resolve("asdfghjkl qwerty")
