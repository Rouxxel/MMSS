"""
#############################################################################
### Phase 7 logic tests
###
### @file test_phase7_logic.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Source secrets and URL masking (INV-20), the access cookie, the latest-frame reader (health
states, stale frames), and the live sampler with a slow consumer (P-19): the backlog never
exceeds one frame and the age of processed frames stays under the limit.
"""

#Native imports
import time

#Third-party imports
import numpy as np
import pytest
from cryptography.fernet import Fernet

from src.auth import gate
from src.core_specs.configuration.settings import get_settings
from src.sources.secrets import decrypt_url, encrypt_url, host_of, mask_url, validate_scheme
from src.utils.problem_details import MmssError
from src.video.live import FakeCapture, LatestFrameReader, LiveSource

URL = "rtsp://admin:secretpass@192.168.1.20:554/stream1?token=abc123"
IMAGE = np.zeros((12, 16, 3), dtype=np.uint8)


@pytest.fixture()
def keyed(monkeypatch):
    monkeypatch.setenv("MMSS_SECRET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("MMSS_ACCESS_TOKEN", "correct-token")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_masked_url_hides_credentials_and_query(keyed):  # pylint: disable=unused-argument
    masked, has_credentials = mask_url(URL)
    assert has_credentials is True and masked == "rtsp://***@192.168.1.20:554/stream1?***"
    assert "secretpass" not in masked and "admin" not in masked and "abc123" not in masked
    assert mask_url("rtsp://192.168.1.20/s") == ("rtsp://192.168.1.20/s", False)
    assert host_of(URL) == "192.168.1.20"


def test_inv20_stored_value_is_ciphertext_and_round_trips(keyed):  # pylint: disable=unused-argument
    token = encrypt_url(URL)
    assert "secretpass" not in token and "192.168.1.20" not in token and token != URL
    assert decrypt_url(token) == URL


def test_scheme_must_fit_the_kind():
    validate_scheme("rtsp", "rtsp://h/s")
    validate_scheme("http_mjpeg", "http://h/v.mjpg")
    for kind, url in (("rtsp", "http://h/s"), ("http_mjpeg", "rtsp://h/s"), ("rtsp", "ftp://h/s")):
        with pytest.raises(MmssError):
            validate_scheme(kind, url)


def test_cookie_signature_and_expiry(keyed):  # pylint: disable=unused-argument
    value, max_age = gate.make_cookie(now=1000.0)
    assert gate.cookie_valid(value, now=1000.0 + max_age - 1)
    assert not gate.cookie_valid(value, now=1000.0 + max_age + 1)  #Expired
    raw, _, _signature = value.partition(".")
    assert not gate.cookie_valid(f"{raw}.{'0' * 64}", now=1000.0)  #Wrong signature
    assert not gate.cookie_valid("garbage") and not gate.cookie_valid(None)
    assert gate.token_matches("correct-token") and not gate.token_matches("nope")


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_health_states_follow_frame_age():
    clock = Clock()
    reader = LatestFrameReader(lambda: "x", max_frame_age=2.0, offline_after=15.0, clock=clock)
    assert reader.health() == "connecting"  #Nothing yet
    reader.offer(IMAGE, clock())
    assert reader.health() == "online" and reader.health(degraded=True) == "degraded"
    clock.now = 3.0
    assert reader.health() == "degraded" and reader.latest() is None  #Late: skipped, not processed
    clock.now = 16.0
    assert reader.health() == "offline"
    reader.offer(IMAGE, clock())
    assert reader.health() == "online" and reader.latest() is not None


def test_never_connected_source_goes_offline():
    clock = Clock()
    reader = LatestFrameReader(lambda: "x", offline_after=15.0, clock=clock)
    clock.now = 20.0
    assert reader.health() == "offline"


def test_reader_thread_reconnects_after_a_failed_connection():
    attempts = []

    def factory(_url):
        attempts.append(1)
        if len(attempts) == 1:
            return FakeCapture(IMAGE, [], opens=False)  #First connection fails
        return FakeCapture(IMAGE, ["frame", "frame"])

    reader = LatestFrameReader(lambda: "x", min_interval=0.0, capture_factory=factory)
    reader._stop_event.wait = lambda _timeout=None: False  # pylint: disable=protected-access  #No real backoff wait
    reader.start()
    deadline = time.monotonic() + 5
    while reader.frames_read < 2 and time.monotonic() < deadline:
        time.sleep(0.02)
    reader.stop()
    assert len(attempts) >= 2 and reader.frames_read >= 2


def make_live(clock: Clock, windows, consumer_delay: float, total: float = 20.0, fps: float = 5.0):
    """A LiveSource whose producer (50 Hz) runs inside the injected sleep, so no real time passes."""
    reader = LatestFrameReader(lambda: "x", max_frame_age=2.0, offline_after=8.0, clock=clock)
    produced = []

    def advance(seconds: float) -> None:
        end = clock.now + seconds
        while clock.now < end:
            clock.now = min(clock.now + 0.02, end)
            if any(a <= clock.now < b for a, b in windows):
                reader.offer(IMAGE, clock.now)
                produced.append(clock.now)

    source = LiveSource(reader, 16, 12, lambda: clock.now >= total, 3600.0, clock=clock, sleep=advance, fps=fps)
    return reader, source, advance, produced


def test_p19_slow_consumer_drops_frames_and_keeps_age_bounded():
    clock = Clock()
    reader, source, advance, produced = make_live(clock, [(0.0, 20.0)], consumer_delay=0.5)
    ages, stamps = [], []
    for frame in source.frames(5.0):
        ages.append(clock.now - reader._latest.monotonic)  # pylint: disable=protected-access
        stamps.append(frame.timestamp_seconds)
        advance(0.5)  #A consumer slower than the 5 fps sampling interval (0.2 s)
    assert ages and max(ages) <= 2.0  #Frame age stays under the limit
    assert len(stamps) < len(produced) / 5  #Frames were dropped, not queued
    assert source.dropped > 0 or len(stamps) < 20 / 0.2
    assert stamps == sorted(stamps) and len(set(stamps)) == len(stamps)  #No frame is processed twice
    assert max(b - a for a, b in zip(stamps, stamps[1:])) < 1.0  #No growing delay


def test_gap_in_the_stream_yields_no_frames_and_health_walks_through_the_states():
    clock = Clock()
    reader, source, _advance, _produced = make_live(clock, [(0.0, 5.0), (22.0, 30.0)], 0.0, total=30.0)
    seen, states = [], []
    source._on_idle = lambda: states.append(reader.health())  # pylint: disable=protected-access
    for frame in source.frames(5.0):
        seen.append(frame.timestamp_seconds)
        states.append(reader.health())  #Health is also recorded whenever a frame is processed
    assert not [t for t in seen if 5.5 < t < 21.5]  #Nothing is processed during the gap
    order = [s for i, s in enumerate(states) if i == 0 or s != states[i - 1]]
    assert order[-3:] == ["degraded", "offline", "online"], order
