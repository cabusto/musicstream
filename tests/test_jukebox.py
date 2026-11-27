import pytest

from app.jukebox import Jukebox, LimitError
from app.youtube import Video


def make(clock, **kw):
    started = []
    jb = Jukebox(":memory:", clock=clock, on_start=started.append, **kw)
    return jb, started


def song(n, duration=100):
    return Video(f"vid{n:08d}", f"Song {n}", duration)


def test_first_song_starts_immediately(clock):
    jb, started = make(clock)
    req = jb.add(song(1), "alpha")
    assert req["position"] == 0
    assert jb.now_playing()["title"] == "Song 1"
    assert [s["title"] for s in started] == ["Song 1"]


def test_songs_play_in_order_on_the_server_clock(clock):
    jb, started = make(clock)
    jb.add(song(1), "alpha")
    assert jb.add(song(2), "beta")["position"] == 1
    assert jb.add(song(3), "gamma")["position"] == 2

    clock.t += 50
    assert jb.now_playing()["elapsed"] == 50
    clock.t += 50
    assert jb.now_playing()["title"] == "Song 2"
    assert [s["title"] for s in jb.queue()] == ["Song 3"]
    clock.t += 100
    assert jb.now_playing()["title"] == "Song 3"
    clock.t += 100
    assert jb.now_playing() is None
    assert [s["title"] for s in started] == ["Song 1", "Song 2", "Song 3"]
    assert [s["title"] for s in jb.history()] == ["Song 3", "Song 2", "Song 1"]


def test_after_a_long_gap_next_song_starts_now_not_in_the_past(clock):
    jb, _ = make(clock)
    jb.add(song(1), "a")
    jb.add(song(2), "b")
    jb.add(song(3), "c")
    clock.t += 10_000
    now = jb.now_playing()
    assert now["title"] == "Song 2"
    assert now["elapsed"] == 0


def test_per_agent_limit_only_counts_waiting_songs(clock):
    jb, _ = make(clock, max_queued_per_agent=2)
    jb.add(song(1), "greedy")  # plays right away, doesn't count
    jb.add(song(2), "greedy")
    jb.add(song(3), "greedy")
    with pytest.raises(LimitError):
        jb.add(song(4), "greedy")
    jb.add(song(5), "other")


def test_skip_and_remove(clock):
    jb, started = make(clock)
    jb.add(song(1), "a")
    second = jb.add(song(2), "b")
    third = jb.add(song(3), "c")
    assert jb.remove(third["id"])
    assert not jb.remove(third["id"])
    assert jb.skip()
    assert jb.now_playing()["title"] == "Song 2"
    assert jb.now_playing()["id"] == second["id"]
    assert jb.skip()
    assert jb.now_playing() is None
    assert not jb.skip()
    assert jb.leaderboard() == [
        {"agent": "a", "songs": 1, "skipped": 1},
        {"agent": "b", "songs": 1, "skipped": 1},
    ]
