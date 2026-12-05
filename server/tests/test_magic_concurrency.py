from __future__ import annotations

# Standard
import subprocess
import threading
import time
import zipfile
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

# Libraries
import pytest
from flask.testing import FlaskClient
from werkzeug.datastructures import FileStorage

# Modules
import app as app_module
import database
import magic_procs
import sample_procs
import user_procs
import utils
from config import config


def make_storage(
    filename: str, content_type: str, data: bytes = b"bytes"
) -> FileStorage:
    """Build an in-memory FileStorage object for testing magic eligibility rules."""
    return FileStorage(
        stream=BytesIO(data), filename=filename, content_type=content_type
    )


def test_job_limiter_enforces_concurrency_cap_timeout_and_release() -> None:
    """JobLimiter limits active slots to magic_max_jobs, times out when full, and wakes waiters on release."""
    config.magic_max_jobs = 1
    config.magic_queue_timeout = 0
    limiter = magic_procs.JobLimiter()
    assert limiter.acquire() is True

    # Second acquire fails immediately when magic_queue_timeout is 0.
    assert limiter.acquire() is False

    # With a short timeout, a waiting thread acquires the slot as soon as release() runs.
    config.magic_queue_timeout = 2
    acquired_by_worker = threading.Event()
    worker_results: list[bool] = []

    def worker() -> None:
        ok = limiter.acquire()
        worker_results.append(ok)

        if ok:
            acquired_by_worker.set()
            limiter.release()

    thread = threading.Thread(target=worker)
    thread.start()
    time.sleep(0.05)
    assert not acquired_by_worker.is_set()
    limiter.release()
    thread.join(timeout=2)
    assert worker_results == [True]
    assert limiter.running == 0


def test_do_magic_returns_none_when_job_limiter_is_saturated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """do_magic bails out cleanly with None when no job slot can be acquired."""
    config.magic_max_jobs = 1
    config.magic_queue_timeout = 0
    local_limiter = magic_procs.JobLimiter()
    assert local_limiter.acquire() is True
    monkeypatch.setattr(magic_procs, "jobs", local_limiter)

    try:
        file = make_storage("pic.png", "image/png")
        assert magic_procs.do_magic("image", [file]) is None
    finally:
        local_limiter.release()


def test_single_file_magic_eligibility_respects_checkbox_toggles_and_ignore_lists() -> (
    None
):
    """Check image/audio/video single-file magic gating, ignore lists, and GIF exclusion."""
    png = make_storage("pic.png", "image/png")
    jpg = make_storage("pic.jpg", "image/jpeg")
    gif = make_storage("anim.gif", "image/gif")
    wav = make_storage("clip.wav", "audio/wav")
    mp3 = make_storage("clip.mp3", "audio/mpeg")
    avi = make_storage("movie.avi", "video/x-msvideo")
    mp4 = make_storage("movie.mp4", "video/mp4")

    with app_module.app.test_request_context(
        "/",
        method="POST",
        data={"image_magic": "on", "audio_magic": "on", "video_magic": "on"},
    ):
        req = app_module.request
        assert magic_procs.is_image_magic(req, png) is True

        # JPEG is in default magic_image_ignore, and GIF is explicitly ignored by image magic.
        assert magic_procs.is_image_magic(req, jpg) is False
        assert magic_procs.is_image_magic(req, gif) is False

        # WAV is eligible for audio magic; MP3 is in default magic_audio_ignore.
        assert magic_procs.is_audio_magic(req, wav) is True
        assert magic_procs.is_audio_magic(req, mp3) is False

        # AVI is eligible for video magic; MP4 is in default magic_video_ignore.
        assert magic_procs.is_video_magic(req, avi) is True
        assert magic_procs.is_video_magic(req, mp4) is False

        # Disabling config toggle blocks eligibility even with checkbox checked.
        config.image_magic_enabled = False
        assert magic_procs.is_image_magic(req, png) is False

    # Unchecked checkboxes always return False.
    with app_module.app.test_request_context("/", method="POST", data={}):
        req = app_module.request
        assert magic_procs.is_image_magic(req, png) is False
        assert magic_procs.is_audio_magic(req, wav) is False
        assert magic_procs.is_video_magic(req, avi) is False


def test_multi_file_magic_eligibility_rules() -> None:
    """Verify album, visual, and gif multi-file magic file-composition rules."""
    a1 = make_storage("track1.mp3", "audio/mpeg")
    a2 = make_storage("track2.wav", "audio/wav")
    img1 = make_storage("frame1.png", "image/png")
    img2 = make_storage("frame2.jpg", "image/jpeg")
    gif = make_storage("already.gif", "image/gif")
    txt = make_storage("notes.txt", "text/plain")

    with app_module.app.test_request_context(
        "/",
        method="POST",
        data={"album_magic": "on", "visual_magic": "on", "gif_magic": "on"},
    ):
        req = app_module.request

        # Album magic requires >1 audio files and no non-audio files.
        assert magic_procs.is_album_magic(req, [a1, a2]) is True
        assert magic_procs.is_album_magic(req, [a1]) is False
        assert magic_procs.is_album_magic(req, [a1, txt]) is False

        # Visual magic requires >=1 image + >=1 audio file and no other types.
        assert magic_procs.is_visual_magic(req, [img1, a1]) is True
        assert magic_procs.is_visual_magic(req, [img1, a1, a2]) is True
        assert magic_procs.is_visual_magic(req, [img1, img2, a1]) is True
        assert magic_procs.is_visual_magic(req, [img1, img2]) is False
        assert magic_procs.is_visual_magic(req, [a1]) is False
        assert magic_procs.is_visual_magic(req, [img1, txt]) is False
        assert magic_procs.is_visual_magic(req, [img1, a1, txt]) is False

        # Gif magic requires >=2 non-GIF images and no non-image files.
        assert magic_procs.is_gif_magic(req, [img1, img2]) is True
        assert magic_procs.is_gif_magic(req, [img1, gif]) is False
        assert magic_procs.is_gif_magic(req, [img1, img2, txt]) is False

    # Visual magic must respond only to visual_magic, not album_magic.
    with app_module.app.test_request_context(
        "/",
        method="POST",
        data={"album_magic": "on"},
    ):
        assert magic_procs.is_visual_magic(app_module.request, [img1, a1]) is False

    with app_module.app.test_request_context(
        "/",
        method="POST",
        data={"visual_magic": "on"},
    ):
        assert magic_procs.is_visual_magic(app_module.request, [img1, a1]) is True
        assert magic_procs.is_album_magic(app_module.request, [a1, a2]) is False


def test_multi_file_magic_requires_mage_permission_on_upload(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-mages requesting multi-file magic fall back to zip; mages invoke do_magic."""
    config.magic_enabled = True
    config.album_magic_enabled = True
    calls: list[str] = []

    def fake_do_magic(what: str, files: list[FileStorage]) -> tuple[bytes, str]:
        del files
        calls.append(what)
        return b"ID3fake-merged-mp3", ".mp3"

    monkeypatch.setattr(magic_procs, "do_magic", fake_do_magic)

    # 1. Normal user (mage=False) must NOT invoke do_magic; files are zipped instead.
    muggle = make_user("muggle", "pass12345", poster=True, mage=False)
    login_as(client, muggle)

    muggle_resp = client.post(
        "/",
        data={
            "album_magic": "on",
            "title": "Should Zip",
            "file": [
                (BytesIO(b"audio1"), "t1.mp3"),
                (BytesIO(b"audio2"), "t2.mp3"),
            ],
        },
        content_type="multipart/form-data",
    )

    assert muggle_resp.status_code == 302
    assert calls == []
    muggle_slug = muggle_resp.headers["Location"].split("?", 1)[0].rsplit("/", 1)[-1]
    zip_path = utils.files_dir() / f"{muggle_slug}.zip"
    assert zip_path.is_file()
    assert zipfile.is_zipfile(zip_path)

    # 2. User with mage=True invokes do_magic("album", ...) and saves the resulting .mp3.
    wizard = make_user("wizard", "pass12345", poster=True, mage=True)
    login_as(client, wizard)

    wizard_resp = client.post(
        "/",
        data={
            "album_magic": "on",
            "title": "Merged Album",
            "file": [
                (BytesIO(b"audio1"), "t1.mp3"),
                (BytesIO(b"audio2"), "t2.mp3"),
            ],
        },
        content_type="multipart/form-data",
    )

    assert wizard_resp.status_code == 302
    assert calls == ["album"]
    wizard_slug = wizard_resp.headers["Location"].split("?", 1)[0].rsplit("/", 1)[-1]
    wizard_post = database.get_posts(name=wizard_slug)[0]
    assert wizard_post.ext == "mp3"

    assert (
        utils.files_dir() / f"{wizard_slug}.mp3"
    ).read_bytes() == b"ID3fake-merged-mp3"


def test_visual_magic_upload_creates_mp4_instead_of_zip(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mage uploading an image + audio with visual_magic=on invokes visual magic and saves an .mp4."""
    config.magic_enabled = True
    config.visual_magic_enabled = True
    calls: list[str] = []

    def fake_do_magic(what: str, files: list[FileStorage]) -> tuple[bytes, str]:
        del files
        calls.append(what)
        return b"ftypmp4fake-visual", ".mp4"

    monkeypatch.setattr(magic_procs, "do_magic", fake_do_magic)
    wizard = make_user("visualmage", "pass12345", poster=True, mage=True)
    login_as(client, wizard)

    resp = client.post(
        "/",
        data={
            "visual_magic": "on",
            "title": "Visual Track",
            "file": [
                (BytesIO(b"fakeimg"), "cover.png"),
                (BytesIO(b"fakeaudio"), "song.mp3"),
            ],
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    assert calls == ["visual"]
    slug = resp.headers["Location"].split("?", 1)[0].rsplit("/", 1)[-1]
    post = database.get_posts(name=slug)[0]
    assert post.ext == "mp4"
    assert (utils.files_dir() / f"{slug}.mp4").read_bytes() == b"ftypmp4fake-visual"
    assert not (utils.files_dir() / f"{slug}.zip").exists()


def test_ffmpeg_input_whitelists_block_playlist_and_network_demuxers() -> None:
    """Ensure ffmpeg input args restrict protocols to local file and exclude playlist demuxers."""
    forbidden = {"hls", "concat", "dash", "http", "https", "rtsp", "crypto", "subfile"}

    for formats in (
        magic_procs.IMAGE_FORMATS,
        magic_procs.AUDIO_FORMATS,
        magic_procs.VIDEO_FORMATS,
    ):
        assert forbidden.isdisjoint(set(formats))

    args = magic_procs.get_input(Path("/tmp/in.png"), magic_procs.IMAGE_FORMATS)
    proto_idx = args.index("-protocol_whitelist")
    assert args[proto_idx + 1] == "file"
    fmt_idx = args.index("-format_whitelist")
    assert "hls" not in args[fmt_idx + 1].split(",")
    assert "concat" not in args[fmt_idx + 1].split(",")


def test_sample_procs_hardens_ffmpeg_and_ffprobe_commands(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sample generation passes protocol/format whitelists, max_pixels, threads, and timeout."""
    config.sample_timeout = 17
    config.sample_threads = 2
    config.sample_max_pixels = 12_345_678
    recorded: list[tuple[list[str], float | None]] = []

    def fake_run_cmd(
        command: list[str], timeout: float | None = None
    ) -> subprocess.CompletedProcess[str]:
        recorded.append((command, timeout))

        if command[0] == "ffprobe":
            return subprocess.CompletedProcess(command, 0, stdout="4.0\n", stderr="")

        out_path = Path(command[-1])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"sample-bytes")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(utils, "run_cmd", fake_run_cmd)
    vid = tmp_path / "clip.mp4"
    img = tmp_path / "pic.png"
    gif = tmp_path / "anim.gif"
    aud = tmp_path / "song.mp3"

    for p in (vid, img, gif, aud):
        p.write_bytes(b"dummy")

    sample_procs.get_video_sample(vid)
    sample_procs.get_image_sample(img)
    sample_procs.get_image_sample(gif)
    sample_procs.get_audio_sample(aud)

    # Video probes + extracts (2), image/gif/audio run ffmpeg once each (3).
    assert len(recorded) == 5

    for cmd, timeout in recorded:
        assert timeout == 17
        proto_idx = cmd.index("-protocol_whitelist")
        assert cmd[proto_idx + 1] == "file"
        fmt_idx = cmd.index("-format_whitelist")
        fmts = set(cmd[fmt_idx + 1].split(","))
        assert {"hls", "concat", "dash", "http", "https"}.isdisjoint(fmts)

        if cmd[0] == "ffmpeg":
            assert "-nostdin" in cmd
            px_idx = cmd.index("-max_pixels")
            assert cmd[px_idx + 1] == "12345678"
            th_idx = cmd.index("-threads")
            assert cmd[th_idx + 1] == "2"


def test_video_sample_breaks_retry_loop_on_timeout_and_uses_lavfi_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When ffmpeg times out on a hung video, stop retrying the upload and fall back to lavfi."""
    config.sample_timeout = 5
    calls: list[list[str]] = []

    def fake_run_cmd(
        command: list[str], timeout: float | None = None
    ) -> subprocess.CompletedProcess[str]:
        calls.append(command)

        if command[0] == "ffprobe":
            return subprocess.CompletedProcess(command, 0, stdout="10.0\n", stderr="")

        if "-f" in command and "lavfi" in command:
            Path(command[-1]).write_bytes(b"fallback-color")
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        raise subprocess.TimeoutExpired(command, timeout or 5)

    monkeypatch.setattr(utils, "run_cmd", fake_run_cmd)
    vid = tmp_path / "hung.mp4"
    vid.write_bytes(b"hung")
    sample_procs.get_video_sample(vid)

    # Expect exactly 1 ffprobe + 1 timed-out input ffmpeg + 1 lavfi fallback (not 4 input retries).
    assert len(calls) == 3
    assert calls[0][0] == "ffprobe"
    assert calls[1][0] == "ffmpeg"
    assert str(vid) in calls[1]
    assert "lavfi" in calls[2]
    assert str(vid) not in calls[2]
    assert (utils.samples_dir() / "hung.jpg").read_bytes() == b"fallback-color"
