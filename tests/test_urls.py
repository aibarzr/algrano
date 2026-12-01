"""Tests de algrano.urls: parseo de URLs de vídeo y canal de YouTube."""

from __future__ import annotations

import pytest

from algrano.models import ChannelRef, InvalidURLError, VideoRef
from algrano.urls import (
    canonical_video_url,
    classify_url,
    parse_channel_url,
    parse_video_url,
    timestamp_url,
)

VID = "dQw4w9WgXcQ"
UC = "UC" + "a" * 22
UC_ID = "UCabcdefghijklmnopqrstuv"  # 2 + 22 caracteres

VIDEO_URLS = [
    f"https://www.youtube.com/watch?v={VID}",
    f"https://youtube.com/watch?v={VID}",
    f"https://m.youtube.com/watch?v={VID}",
    f"https://music.youtube.com/watch?v={VID}",
    f"http://www.youtube.com/watch?v={VID}",
    f"https://youtu.be/{VID}",
    f"https://youtu.be/{VID}?si=abc123",
    f"https://www.youtube.com/watch?v={VID}&list=PLxyz&index=3",
    f"https://www.youtube.com/watch?list=PLxyz&v={VID}",
    f"https://www.youtube.com/watch?v={VID}&t=42s",
    f"https://www.youtube.com/shorts/{VID}",
    f"https://www.youtube.com/shorts/{VID}?feature=share",
    f"https://www.youtube.com/live/{VID}",
    f"https://www.youtube.com/embed/{VID}",
    f"https://m.youtube.com/embed/{VID}",
    "https://www.youtube.com/watch?v=aaaaaaaaaaa",
    "https://www.youtube.com/watch?v=-_-_-_-_-_-",
]

INVALID_VIDEO_URLS = [
    "",
    "   ",
    f"youtube.com/watch?v={VID}",  # sin esquema
    f"ftp://www.youtube.com/watch?v={VID}",
    f"javascript:alert({VID})",
    f"https://vimeo.com/watch?v={VID}",
    "https://www.youtube.com/watch",  # sin v=
    "https://www.youtube.com/watch?v=",
    "https://www.youtube.com/watch?v=short",
    "https://www.youtube.com/watch?v=" + "a" * 12,
    "https://www.youtube.com/watch?v=abc$defghij",
    "https://www.youtube.com/watch?v=dQw4w9WgXc",  # 10 chars
    "https://youtu.be/",
    "https://youtu.be/tooshort",
    "https://www.youtube.com/shorts/",
    "https://www.youtube.com/shorts/bad",
    "https://www.youtube.com/embed/",
    "https://www.youtube.com/live/",
    "https://www.youtube.com/playlist?list=PLxyz",
    "https://www.youtube.com/@handle",
    f"https://www.youtube.com/channel/{UC}",
    "https://www.youtube.com/",
    "not a url",
]

CHANNEL_URLS = [
    ("https://www.youtube.com/@midu", "midu", None),
    ("https://youtube.com/@midu", "midu", None),
    ("https://m.youtube.com/@midu", "midu", None),
    ("https://music.youtube.com/@midu", "midu", None),
    ("http://www.youtube.com/@midu", "midu", None),
    ("https://www.youtube.com/@midu/", "midu", None),
    ("https://www.youtube.com/@midu/videos", "midu", None),
    ("https://www.youtube.com/@midu/shorts", "midu", None),
    ("https://www.youtube.com/@midu/streams", "midu", None),
    ("https://www.youtube.com/@midu/featured", "midu", None),
    ("https://www.youtube.com/@midu/live", "midu", None),
    ("https://www.youtube.com/@midu/videos?view=0&sort=p", "midu", None),
    ("https://www.youtube.com/@Some.Name-1_x", "Some.Name-1_x", None),
    (f"https://www.youtube.com/channel/{UC_ID}", None, UC_ID),
    (f"https://www.youtube.com/channel/{UC_ID}/videos", None, UC_ID),
    (f"https://www.youtube.com/channel/{UC_ID}/shorts", None, UC_ID),
    (f"https://m.youtube.com/channel/{UC_ID}", None, UC_ID),
]

INVALID_CHANNEL_URLS = [
    "",
    "ftp://www.youtube.com/@midu",
    "midu",
    "https://vimeo.com/@midu",
    "https://youtu.be/@midu",
    "https://www.youtube.com/",
    "https://www.youtube.com/@",
    "https://www.youtube.com/@bad$handle",
    "https://www.youtube.com/@midu/unknowntab",
    "https://www.youtube.com/@midu/videos/extra",
    "https://www.youtube.com/channel/",
    "https://www.youtube.com/channel/UCshort",
    "https://www.youtube.com/channel/XX" + "a" * 22,
    f"https://www.youtube.com/channel/{UC_ID}/bogus",
    "https://www.youtube.com/c/midu",
    "https://www.youtube.com/user/midu",
    f"https://www.youtube.com/watch?v={VID}",
    f"https://youtu.be/{VID}",
    "https://www.youtube.com/playlist?list=PLxyz",
]


@pytest.mark.parametrize("url", VIDEO_URLS)
def test_parse_video_url_valid(url: str) -> None:
    ref = parse_video_url(url)
    assert isinstance(ref, VideoRef)
    assert len(ref.video_id) == 11
    assert ref.url == canonical_video_url(ref.video_id)
    assert ref.url.startswith("https://www.youtube.com/watch?v=")


@pytest.mark.parametrize(
    ("url", "expected_id"),
    [
        (f"https://www.youtube.com/watch?v={VID}&list=PLxyz", VID),
        (f"https://youtu.be/{VID}?si=abc123", VID),
        (f"https://www.youtube.com/shorts/{VID}?feature=share", VID),
        (f"https://www.youtube.com/live/{VID}", VID),
        (f"https://www.youtube.com/embed/{VID}", VID),
        ("https://www.youtube.com/watch?v=-_-_-_-_-_-", "-_-_-_-_-_-"),
    ],
)
def test_parse_video_url_extracts_id(url: str, expected_id: str) -> None:
    assert parse_video_url(url) == VideoRef(
        video_id=expected_id, url=canonical_video_url(expected_id)
    )


@pytest.mark.parametrize("url", INVALID_VIDEO_URLS)
def test_parse_video_url_invalid(url: str) -> None:
    with pytest.raises(InvalidURLError):
        parse_video_url(url)


@pytest.mark.parametrize(("url", "handle", "channel_id"), CHANNEL_URLS)
def test_parse_channel_url_valid(url: str, handle: str | None, channel_id: str | None) -> None:
    ref = parse_channel_url(url)
    assert isinstance(ref, ChannelRef)
    assert ref.handle == handle
    assert ref.channel_id == channel_id
    if handle is not None:
        assert ref.url == f"https://www.youtube.com/@{handle}"
    else:
        assert ref.url == f"https://www.youtube.com/channel/{channel_id}"


@pytest.mark.parametrize("url", INVALID_CHANNEL_URLS)
def test_parse_channel_url_invalid(url: str) -> None:
    with pytest.raises(InvalidURLError):
        parse_channel_url(url)


@pytest.mark.parametrize("url", VIDEO_URLS)
def test_classify_video(url: str) -> None:
    assert classify_url(url) == "video"


@pytest.mark.parametrize(("url", "_handle", "_cid"), CHANNEL_URLS)
def test_classify_channel(url: str, _handle: str | None, _cid: str | None) -> None:
    assert classify_url(url) == "channel"


def test_classify_live_suffix_on_handle_is_channel() -> None:
    assert classify_url("https://www.youtube.com/@midu/live") == "channel"


@pytest.mark.parametrize(
    "url",
    [
        "",
        "ftp://www.youtube.com/watch?v=" + VID,
        "https://www.youtube.com/playlist?list=PLxyz",
        "https://vimeo.com/123",
        "https://www.youtube.com/",
        "no es una url",
    ],
)
def test_classify_invalid_raises(url: str) -> None:
    with pytest.raises(InvalidURLError):
        classify_url(url)


def test_error_messages_are_spanish() -> None:
    with pytest.raises(InvalidURLError, match="http"):
        parse_video_url("ftp://www.youtube.com/watch?v=" + VID)
    with pytest.raises(InvalidURLError, match="listas de reproducción"):
        classify_url("https://www.youtube.com/playlist?list=PLxyz")


def test_timestamp_url() -> None:
    canonical = canonical_video_url(VID)
    assert timestamp_url(canonical, 61_999) == f"{canonical}&t=61s"
    assert timestamp_url(canonical, 0) == f"{canonical}&t=0s"
    assert timestamp_url(canonical, -5) == f"{canonical}&t=0s"
