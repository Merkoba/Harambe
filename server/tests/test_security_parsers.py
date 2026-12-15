from __future__ import annotations

# Standard
import socket
import zipfile
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any

# Libraries
import pytest
from flask.testing import FlaskClient

# Modules
import app as app_module
import post_procs
import user_procs
import utils
from config import Config, config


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


def test_payload_check_caps_chunked_bodies_without_content_length(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chunked POSTs (no Content-Length) can't read past max_post into memory."""
    seen: list[int] = []
    real_get_sample = post_procs.get_sample

    def spy(name: str) -> Path | None:
        seen.append(len(name))
        return real_get_sample(name)

    monkeypatch.setattr(post_procs, "get_sample", spy)
    big_body = b'{"name": "' + (b"a" * 100_000) + b'"}'

    # Gunicorn sets wsgi.input_terminated and hands chunked bodies over unbounded.
    resp = client.post(
        "/get_sample",
        input_stream=BytesIO(big_body),
        content_type="application/json",
        headers={"Transfer-Encoding": "chunked"},
        environ_overrides={"wsgi.input_terminated": True},
    )

    # The body is cut at max_post, so the JSON never parses and no name is looked up.
    assert resp.status_code in (400, 413)
    assert seen == []


def test_non_ascii_register_code_and_malformed_ids_do_not_500(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Non-ASCII register codes, >int64 values, and wrong JSON types return clean errors, not 500."""
    config.register_code = "secret123"

    reg = client.post(
        "/register",
        data={
            "username": "unicodeuser",
            "password": "password123",
            "password_2": "password123",
            "code": "🔥badcode",
        },
    )

    assert reg.status_code == 200
    assert b"Invalid code" in reg.data

    huge = str(utils.SQLITE_MAX_INT + 10)
    assert app_module.parse_int_arg(huge, default=0) == 0
    assert post_procs.parse_post_ids([huge, 1, "bad"]) == [1]
    assert post_procs.parse_post_ids("12") == []
    assert user_procs.parse_user_ids([huge]) is None

    # /next with overflow post_id returns 204 stay instead of SQLite OverflowError.
    assert client.get(f"/next?post_id={huge}").status_code == 204

    admin = make_user("secadmin", "adminpass123", admin=True)
    login_as(client, admin)
    assert client.post("/delete_reaction", json={"id": [1]}).status_code == 400
    assert client.post("/delete_reaction", json={"id": huge}).status_code == 400
    assert client.post("/delete_reactions", json={"ids": {"a": 1}}).status_code == 400
    assert client.post("/delete_reactions", json={"ids": [[1]]}).status_code == 400


def test_private_talk_does_not_block_public_talk_dedup(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Private talk posts must not block or leak via public talk deduplication."""
    config.allow_same_talk = False
    alice = make_user("talkalice", "pass12345")
    bob = make_user("talkbob", "pass12345")
    login_as(client, alice)

    priv = client.post(
        "/",
        data={
            "title": "Secret Topic",
            "description": "Same secret body",
            "privacy": "private",
        },
        content_type="multipart/form-data",
    )

    assert priv.status_code == 302
    assert "/post/" in priv.headers["Location"]

    login_as(client, bob)

    pub = client.post(
        "/",
        data={
            "title": "Secret Topic",
            "description": "Same secret body",
            "privacy": "public",
        },
        content_type="multipart/form-data",
    )

    assert pub.status_code == 302
    assert "/post/" in pub.headers["Location"]

    # A second public talk with the same title and body is still blocked.
    dup = client.post(
        "/",
        data={
            "title": "Secret Topic",
            "description": "Same secret body",
            "privacy": "public",
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert dup.status_code == 200
    assert b"Same talk already exists" in dup.data


def test_config_reload_ignores_empty_watcher_read_and_bad_types(
    tmp_path: Path,
) -> None:
    """Hot reload ignores 0-byte editor truncations and rejects mismatched TOML value types."""
    cfg = Config()
    cfg.path = tmp_path / "config.toml"
    cfg.path.write_text('main_title = "Custom"\nmax_posts = 42\n', encoding="utf-8")
    cfg.read()
    assert cfg.main_title == "Custom"
    assert cfg.max_posts == 42

    # Simulate an editor truncating config.toml in place before writing new bytes.
    cfg.path.write_bytes(b"")
    cfg.read(from_watcher=True)
    assert cfg.main_title == "Custom"
    assert cfg.max_posts == 42

    # Mismatched TOML types fall back to defaults instead of poisoning runtime state.
    cfg.path.write_text(
        'max_posts = "not_an_int"\nsecure_cookies = 1\n', encoding="utf-8"
    )

    cfg.read()
    assert cfg.max_posts == 100_000
    assert cfg.secure_cookies is False


def test_missing_theme_falls_back_to_default_theme(client: FlaskClient) -> None:
    """A deleted or unknown config.theme falls back cleanly instead of producing broken CSS."""
    config.theme = "deleted_light_theme"
    key, theme_data = config.get_active_theme()
    assert key in config.themes
    assert theme_data.get("colors")
    resp = client.get("/login")
    assert resp.status_code == 200
    assert b"rgb(0)" not in resp.data


def test_is_text_file_rejects_binary_without_null_bytes_and_accepts_utf8(
    tmp_path: Path,
) -> None:
    """Reject non-UTF-8 binary blobs even without NUL bytes while accepting UTF-8 text."""
    utf8_file = tmp_path / "hello.txt"
    utf8_file.write_text("Hello, world! 🦍\n", encoding="utf-8")
    assert utils.is_text_file(utf8_file) is True

    # Valid UTF-8 whose multi-byte char straddles the 8192-byte chunk boundary.
    boundary_file = tmp_path / "boundary.txt"
    boundary_file.write_bytes((b"a" * 8191) + "🦍".encode())
    assert utils.is_text_file(boundary_file) is True

    # Binary bytes without NUL (previously misclassified as text via latin-1).
    bin_file = tmp_path / "blob.bin"
    bin_file.write_bytes(bytes(range(128, 255)))
    assert utils.is_text_file(bin_file) is False

    # Control-heavy stream without NUL.
    ctrl_file = tmp_path / "ctrl.bin"
    ctrl_file.write_bytes(b"\x01\x02\x03\x04\x05\x06\x07" * 20)
    assert utils.is_text_file(ctrl_file) is False


def test_default_cors_header_is_not_wildcard(client: FlaskClient) -> None:
    """Wildcard CORS header is omitted by default when cors_origins is empty."""
    resp = client.get("/login", headers={"Origin": "https://evil.example"})
    assert resp.status_code == 200
    assert "Access-Control-Allow-Origin" not in resp.headers
