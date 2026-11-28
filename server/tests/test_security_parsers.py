from __future__ import annotations

# Standard
import socket
import zipfile
from io import BytesIO
from typing import Any

# Libraries
import pytest
from flask.testing import FlaskClient

# Modules
import post_procs
import utils
from config import config


def build_zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    """Create an in-memory ZIP archive from (filename, content) pairs."""
    buf = BytesIO()

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)

    return buf.getvalue()


@pytest.mark.parametrize(
    ("url", "resolved_ip", "expected"),
    [
        ("http://127.0.0.1/admin", "127.0.0.1", False),
        ("http://[::1]/secret", "::1", False),
        ("http://169.254.169.254/latest/meta-data/", "169.254.169.254", False),
        ("http://10.0.0.5/internal", "10.0.0.5", False),
        ("http://192.168.1.1/router", "192.168.1.1", False),
        ("http://0.0.0.0/", "0.0.0.0", False),
        ("file:///etc/passwd", "93.184.216.34", False),
        ("ftp://example.com/file", "93.184.216.34", False),
        ("https://example.com/page", "93.184.216.34", True),
    ],
)
def test_is_public_url_blocks_ssrf_targets(
    monkeypatch: pytest.MonkeyPatch,
    url: str,
    resolved_ip: str,
    expected: bool,
) -> None:
    """Block loopback, RFC1918 private, link-local, unspecified, and non-HTTP(S) URLs."""

    def fake_getaddrinfo(
        host: str, port: Any, *args: Any, **kwargs: Any
    ) -> list[tuple[Any, ...]]:
        del host, args, kwargs
        family = socket.AF_INET6 if ":" in resolved_ip else socket.AF_INET
        sockaddr = (
            (resolved_ip, port or 80, 0, 0)
            if family == socket.AF_INET6
            else (resolved_ip, port or 80)
        )
        return [(family, socket.SOCK_STREAM, 6, "", sockaddr)]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    assert utils.is_public_url(url) is expected


def test_is_public_url_rejects_dual_record_with_one_private_ip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a hostname if ANY resolved DNS record points to a non-public address."""

    def fake_getaddrinfo(
        host: str, port: Any, *args: Any, **kwargs: Any
    ) -> list[tuple[Any, ...]]:
        del host, port, args, kwargs

        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    assert utils.is_public_url("https://rebind.example/test") is False


def test_read_archive_enforces_size_entry_and_file_count_caps() -> None:
    """Enforce per-file byte cap, total byte cap, max_entries cap, and config.max_archive_files."""

    # 1. Per-file cap skips oversized entries while still reading smaller ones.
    zip_per_file = build_zip_bytes(
        [
            ("small.txt", b"ok"),
            ("huge.bin", b"A" * 2048),
        ]
    )

    items = utils.read_archive(zip_per_file, "test.zip", max_file_size=1024)
    assert items is not None
    assert [name for name, _, _ in items] == ["small.txt"]

    # 2. Total byte cap stops reading once the aggregate budget is exceeded.
    zip_total = build_zip_bytes(
        [
            ("one.txt", b"1" * 400),
            ("two.txt", b"2" * 400),
            ("three.txt", b"3" * 400),
        ]
    )

    total_items = utils.read_archive(
        zip_total, "total.zip", max_file_size=1000, max_total_size=850
    )

    assert total_items is not None
    assert [name for name, _, _ in total_items] == ["one.txt", "two.txt"]

    # 3. max_entries and config.max_archive_files bound archive enumeration.
    many_entries = [(f"f{i}.txt", b"x") for i in range(10)]
    zip_many = build_zip_bytes(many_entries)
    capped_entries = utils.read_archive(zip_many, "many.zip", max_entries=3)
    assert capped_entries is not None
    assert len(capped_entries) == 3
    config.max_archive_files = 4
    capped_files = utils.read_archive(zip_many, "many.zip")
    assert capped_files is not None
    assert len(capped_files) == 4

    # 4. Non-archive extensions return None immediately.
    assert utils.read_archive(zip_per_file, "plain.txt") is None


@pytest.mark.parametrize(
    ("candidate", "expected"),
    [
        ("abc123.txt", True),
        ("sample_01.jpg", True),
        ("", False),
        (".hidden", False),
        ("..secret", False),
        ("../escape.txt", False),
        ("dir/file.txt", False),
        ("dir\\file.txt", False),
    ],
)
def test_valid_file_name_blocks_traversal_and_dotfiles(
    candidate: str, expected: bool
) -> None:
    """Reject dotfiles, empty names, and path separators in valid_file_name."""
    assert utils.valid_file_name(candidate) is expected


def test_rename_and_delete_file_never_touch_paths_outside_files_dir() -> None:
    """Traversal filenames are rejected by try_delete_file, rename_file, and get_sample."""
    files_dir = utils.files_dir()
    outside_file = files_dir.parent / "outside_sentinel.txt"
    outside_file.write_text("do not touch", encoding="utf-8")
    post_procs.try_delete_file("../outside_sentinel.txt")
    assert outside_file.is_file()
    assert post_procs.rename_file("../outside_sentinel.txt", "stolen.txt") is False
    assert post_procs.rename_file("valid.txt", "../outside_new.txt") is False
    assert post_procs.get_sample("../outside_sentinel") is None
    assert outside_file.is_file()


def test_payload_check_returns_413_for_large_post_and_414_for_long_get(
    client: FlaskClient,
) -> None:
    """Enforce payload_check max_post (413) and max_get (414) route limits."""

    # /get_sample uses @payload_check() with default max_post=2048.
    oversized_post = client.post(
        "/get_sample",
        data=b"x" * 3000,
        content_type="application/json",
    )

    assert oversized_post.status_code == 413

    # /terms uses @payload_check() with default max_get=2048.
    oversized_get = client.get(f"/terms?pad={'a' * 2200}")
    assert oversized_get.status_code == 414
