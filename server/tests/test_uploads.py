from __future__ import annotations

# Standard
import zipfile
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any

# Libraries
import pytest
from flask.testing import FlaskClient
from werkzeug.datastructures import FileStorage

# Modules
import database
import post_procs
import upload_procs
import user_procs
import utils
from config import config


def extract_post_name(location: str) -> str:
    """Extract the post slug from a redirect Location header like /post/<slug>."""
    path = location.split("?", 1)[0]
    return path.rsplit("/", 1)[-1]


def test_single_file_upload_creates_post_and_disk_file(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Uploading a single file stores bytes on disk, inserts DB row, and redirects."""
    user = make_user("alice", "pass12345", poster=True, lister=True)
    login_as(client, user)

    resp = client.post(
        "/",
        data={
            "file": (BytesIO(b"hello harambe"), "note.txt"),
            "title": "Greeting Note",
            "description": "Just a test",
            "privacy": "public",
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    assert "/post/" in resp.headers["Location"]
    post_name = extract_post_name(resp.headers["Location"])
    db_posts = database.get_posts(name=post_name)
    assert len(db_posts) == 1
    db_post = db_posts[0]
    assert db_post.title == "Greeting Note"
    assert db_post.description == "Just a test"
    assert db_post.ext == "txt"
    assert db_post.privacy == "public"
    saved_file = utils.files_dir() / f"{post_name}.txt"
    assert saved_file.is_file()
    assert saved_file.read_bytes() == b"hello harambe"


def test_multi_file_upload_auto_zips_deterministically(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Uploading multiple files creates a zip archive containing every file deterministically."""
    user = make_user("zipper", "pass12345", poster=True, lister=True)
    login_as(client, user)

    resp = client.post(
        "/",
        data={
            "file": [
                (BytesIO(b"alpha"), "b.txt"),
                (BytesIO(b"beta"), "a.txt"),
            ],
            "title": "Bundle",
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    post_name = extract_post_name(resp.headers["Location"])
    zip_path = utils.files_dir() / f"{post_name}.zip"
    assert zip_path.is_file()

    with zipfile.ZipFile(zip_path, "r") as zf:
        assert zf.namelist() == ["a.txt", "b.txt"]
        assert zf.read("a.txt") == b"beta"
        assert zf.read("b.txt") == b"alpha"

    # Re-packing the same inputs in opposite order must produce identical zip bytes.
    f1 = FileStorage(stream=BytesIO(b"alpha"), filename="b.txt")
    f2 = FileStorage(stream=BytesIO(b"beta"), filename="a.txt")
    z1 = upload_procs.make_zip([f1, f2])
    z2 = upload_procs.make_zip([f2, f1])
    assert z1 == z2


def test_pastebin_and_talk_uploads(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Support pastebin text uploads and description-only talk posts."""
    user = make_user("writer", "pass12345", poster=True, lister=True)
    login_as(client, user)

    paste_resp = client.post(
        "/",
        data={
            "title": "Code Snippet",
            "pastebin": "print('hi')",
            "pastebin_filename": "snippet.py",
        },
        content_type="multipart/form-data",
    )

    assert paste_resp.status_code == 302
    paste_name = extract_post_name(paste_resp.headers["Location"])
    paste_post = database.get_posts(name=paste_name)[0]
    assert paste_post.ext == "py"
    assert (utils.files_dir() / f"{paste_name}.py").read_text("utf-8") == "print('hi')"

    talk_resp = client.post(
        "/",
        data={
            "title": "Discussion Topic",
            "description": "A text-only talk post body.",
        },
        content_type="multipart/form-data",
    )

    assert talk_resp.status_code == 302
    talk_name = extract_post_name(talk_resp.headers["Location"])
    talk_post = database.get_posts(name=talk_name)[0]
    assert talk_post.mtype == "mode/talk"
    assert talk_post.description == "A text-only talk post body."


def test_api_upload_enforces_credentials_flag_and_global_toggle(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    api_upload_url: str,
) -> None:
    """API upload works for authorized apiuser and rejects disabled toggle or bad auth."""
    make_user("apibuddy", "apipass123", poster=True, apiuser=True)

    ok_resp = client.post(
        api_upload_url,
        data={
            "username": "apibuddy",
            "password": "apipass123",
            "file": (BytesIO(b"from api"), "api.txt"),
            "title": "API File",
        },
        content_type="multipart/form-data",
    )

    assert ok_resp.status_code == 200
    created_name = ok_resp.get_data(as_text=True).strip()
    assert database.get_posts(name=created_name)

    bad_pw = client.post(
        api_upload_url,
        data={
            "username": "apibuddy",
            "password": "wrong",
            "file": (BytesIO(b"nope"), "api.txt"),
        },
        content_type="multipart/form-data",
    )

    assert bad_pw.status_code == 400
    config.api_upload_enabled = False

    disabled = client.post(
        api_upload_url,
        data={
            "username": "apibuddy",
            "password": "apipass123",
            "file": (BytesIO(b"nope"), "api.txt"),
        },
        content_type="multipart/form-data",
    )

    assert disabled.status_code == 403


def test_upload_size_limits_reject_oversized_requests(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Reject uploads exceeding per-user max_size and pre-parse Content-Length cap."""
    user = make_user("smallquota", "pass12345", poster=True, max_size=1)
    login_as(client, user)

    # 1.2 MB exceeds user's 1 MB max_size even when under pre-parse max_body overhead.
    over_quota = client.post(
        "/",
        data={"file": (BytesIO(b"x" * 1_200_000), "too_big.bin")},
        content_type="multipart/form-data",
    )

    assert over_quota.status_code == 302
    assert "/message" in over_quota.headers["Location"]
    msg_page = client.get("/message")
    assert b"Upload is too big" in msg_page.data

    # 2. Body exceeding max_body (1 MB + pastebin*4 + 2 MB overhead) returns HTTP 413 pre-parse.
    huge_body = client.post(
        "/",
        data=b"x" * 3_500_000,
        content_type="application/octet-stream",
    )

    assert huge_body.status_code == 413


def test_hash_deduplication_reuses_public_but_never_leaks_private(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Duplicate upload reuses an existing public post, but never reveals a private post."""
    config.allow_same_hash = False
    alice = make_user("alice", "pass12345", poster=True, lister=True)
    bob = make_user("bob", "pass12345", poster=True, lister=True)
    secret_bytes = b"confidential payload 12345"

    # Alice uploads the payload as private.
    login_as(client, alice)

    priv_resp = client.post(
        "/",
        data={
            "file": (BytesIO(secret_bytes), "secret.txt"),
            "title": "Alice Secret",
            "privacy": "private",
        },
        content_type="multipart/form-data",
    )

    assert priv_resp.status_code == 302
    priv_name = extract_post_name(priv_resp.headers["Location"])

    # Bob uploads the exact same bytes publicly; must NOT get redirected to Alice's private post.
    login_as(client, bob)

    pub_resp_1 = client.post(
        "/",
        data={
            "file": (BytesIO(secret_bytes), "same.txt"),
            "title": "Bob Public",
            "privacy": "public",
        },
        content_type="multipart/form-data",
    )

    assert pub_resp_1.status_code == 302
    pub_name_1 = extract_post_name(pub_resp_1.headers["Location"])
    assert pub_name_1 != priv_name

    # A second public upload of the same bytes SHOULD dedupe to Bob's public post.
    pub_resp_2 = client.post(
        "/",
        data={
            "file": (BytesIO(secret_bytes), "same_again.txt"),
            "title": "Bob Duplicate",
            "privacy": "public",
        },
        content_type="multipart/form-data",
    )

    assert pub_resp_2.status_code == 302
    pub_name_2 = extract_post_name(pub_resp_2.headers["Location"])
    assert pub_name_2 == pub_name_1


def test_title_embedded_url_blocked_and_url_mode_upload_works(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject titles embedding a URL while allowing pure URL-mode uploads with mocked fetch."""
    user = make_user("linker", "pass12345", poster=True, lister=True)
    login_as(client, user)

    bad_title = client.post(
        "/",
        data={
            "file": (BytesIO(b"abc"), "a.txt"),
            "title": "Check out https://spam.example now",
        },
        content_type="multipart/form-data",
    )

    assert bad_title.status_code == 302
    assert "/message" in bad_title.headers["Location"]
    assert b"Title contains a URL" in client.get("/message").data

    # Mock outbound URL metadata fetch so URL-mode upload stays completely offline.
    monkeypatch.setattr(
        utils,
        "get_url_info",
        lambda url: ("Example Page", f"Fetched from {url}"),
    )

    config.fetch_url = True

    url_resp = client.post(
        "/",
        data={"title": "https://example.org/article", "privacy": "public"},
        content_type="multipart/form-data",
    )

    assert url_resp.status_code == 302
    url_name = extract_post_name(url_resp.headers["Location"])
    url_post = database.get_posts(name=url_name)[0]
    assert url_post.mtype == "mode/url"
    assert url_post.title == "Example Page"
    assert url_post.value == "https://example.org/article"


def test_check_storage_evicts_oldest_post_when_max_posts_exceeded(
    make_user: Callable[..., user_procs.User],
) -> None:
    """Evict the oldest file and DB post when max_posts limit is reached."""
    config.max_posts = 2
    user = make_user("storer", "pass12345")
    files_dir = utils.files_dir()
    names: list[str] = []

    for idx in range(2):
        name = f"post{idx}"
        names.append(name)
        fpath: Path = files_dir / f"{name}.txt"
        fpath.write_bytes(b"data")

        # Give post0 an older mtime so eviction order is deterministic.
        mtime = 1_700_000_000 + (idx * 100)
        os_utime: Any = __import__("os").utime
        os_utime(fpath, (mtime, mtime))

        database.add_post(
            user_id=user.id,
            name=name,
            ext="txt",
            title=f"Post {idx}",
            original=name,
            mtype="text/plain",
            size=4,
            file_hash=f"hash{idx}",
            privacy="public",
            description="",
            value="",
            ip="127.0.0.1",
        )

    post_procs.invalidate_storage_cache()
    post_procs.check_storage(incoming_size=4)
    assert not (files_dir / "post0.txt").exists()
    assert not database.get_posts(name="post0")
    assert (files_dir / "post1.txt").exists()
    assert database.get_posts(name="post1")
