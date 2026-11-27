import pytest

from app import create_app
from app.youtube import SongError, Video


class FakeClock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeYouTube:
    """Pretends every query is a 3-minute video."""

    def __init__(self):
        self.videos = {}

    def resolve(self, query):
        if not query:
            raise SongError("Tell us which song.")
        if query == "too long":
            return Video("LLLLLLLLLLL", "10 hour loop", 36000)
        vid = (query.replace(" ", "_") + "___________")[:11]
        return Video(vid, query.title(), 180)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def app(clock):
    return create_app(
        {"DATABASE_PATH": ":memory:", "RUN_SCHEDULER": False, "ADMIN_TOKEN": "secret",
         "SLACK_WEBHOOK_URL": "", "TESTING": True},
        youtube=FakeYouTube(), clock=clock)


@pytest.fixture
def client(app):
    return app.test_client()
