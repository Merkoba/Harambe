from __future__ import annotations

# Standard
import base64
import hashlib
import zipfile
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any

# Libraries
import pytest
from flask.testing import FlaskClient
from werkzeug.datastructures import FileStorage

# Modules
import database
import magic_procs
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


def basic_auth_header(username: str, password: str) -> dict[str, str]:
    """Build an HTTP Basic Authorization header dict for API upload tests."""
    token = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
    return {"Authorization": f"Basic {token}"}


def test_api_upload_basic_auth_and_early_body_size_limits(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    api_upload_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Support HTTP Basic Auth pre-parse and enforce exact per-user or default body caps."""
    make_user("smallapi", "apipass123", poster=True, apiuser=True, max_size=1)
    make_user("bigapi", "apipass123", poster=True, apiuser=True, max_size=5)

    # 1. Valid HTTP Basic Auth uploads without form username/password fields.
    ok_resp = client.post(
        api_upload_url,
        headers=basic_auth_header("smallapi", "apipass123"),
        data={
            "file": (BytesIO(b"via basic auth"), "basic.txt"),
            "title": "Basic Auth Upload",
        },
        content_type="multipart/form-data",
    )

    assert ok_resp.status_code == 200
    created_name = ok_resp.get_data(as_text=True).strip()
    assert database.get_posts(name=created_name)

    orig_api_upload = upload_procs.api_upload
    called = False

    def spy_api_upload(
        req: Any, user: user_procs.User | None = None
    ) -> tuple[bool, str]:
        nonlocal called
        called = True
        return orig_api_upload(req, user=user)

    monkeypatch.setattr(upload_procs, "api_upload", spy_api_upload)

    # 2. Bad Basic Auth credentials are rejected before parsing or reading the body.
    bad_auth = client.post(
        api_upload_url,
        headers=basic_auth_header("smallapi", "wrongpass"),
        data=b"x" * 3_500_000,
        content_type="application/octet-stream",
    )

    assert bad_auth.status_code == 400
    assert called is False

    # 3. Malformed Authorization header is rejected before parsing the body.
    bad_scheme = client.post(
        api_upload_url,
        headers={"Authorization": "Bearer not-basic"},
        data=b"x" * 100,
        content_type="application/octet-stream",
    )

    assert bad_scheme.status_code == 400
    assert called is False

    # 4. Basic Auth enforces the authenticated user's exact max_size (1 MB) even when
    # config.max_size_user is higher (10 MB).
    config.max_size_user = 10

    small_over = client.post(
        api_upload_url,
        headers=basic_auth_header("smallapi", "apipass123"),
        data=b"x" * 3_500_000,
        content_type="application/octet-stream",
    )

    assert small_over.status_code == 413
    assert "Upload too big" in small_over.get_data(as_text=True)
    assert called is False

    # 5. Legacy form-field auth (no Authorization header) caps pre-parse at config.max_size_user.
    config.max_size_user = 1

    legacy_over = client.post(
        api_upload_url,
        data=b"x" * 3_500_000,
        content_type="application/octet-stream",
    )

    assert legacy_over.status_code == 413
    assert called is False

    # 6. Missing Content-Length (chunked) is rejected pre-parse with 413.
    chunked_resp = client.post(
        api_upload_url,
        headers={
            **basic_auth_header("smallapi", "apipass123"),
            "Transfer-Encoding": "chunked",
        },
        input_stream=BytesIO(b"hello"),
        content_type="application/octet-stream",
    )

    assert chunked_resp.status_code == 413
    assert called is False

    # 7. Basic Auth honors a user's larger max_size (5 MB) even when config.max_size_user is 1 MB.
    big_ok = client.post(
        api_upload_url,
        headers=basic_auth_header("bigapi", "apipass123"),
        data={"file": (BytesIO(b"y" * 3_500_000), "big.bin")},
        content_type="multipart/form-data",
    )

    assert big_ok.status_code == 200
    assert called is True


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


@pytest.mark.parametrize("allow_delete", [True, False])
def test_check_storage_evicts_oldest_post_when_max_posts_exceeded(
    make_user: Callable[..., user_procs.User],
    allow_delete: bool,
) -> None:
    """Evict the oldest file and DB post when max_posts limit is reached.

    Retention cleanup must work even when manual deletion (allow_delete) is disabled.
    """
    config.max_posts = 2
    config.allow_delete = allow_delete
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


def test_get_name_uses_sortable_prefix_with_random_suffix_and_skips_existing_names(
    make_user: Callable[..., user_procs.User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """get_name combines ULID timestamp[2:8] + random tail and retries on DB collisions."""
    user = make_user("namer", "pass12345", poster=True)
    config.post_name_length = 10
    config.uppercase_names = False

    # Identical timestamp prefix, distinct random tails (6 timestamp + 4 random chars at len 10).
    ulid_a = SimpleNamespace(str="01M8RSB2GVAAAAAAAAAAAAAAAA")
    ulid_b = SimpleNamespace(str="01M8RSB2GVBBBBBBBBBBBBBBBB")

    seq = iter([ulid_a, ulid_a, ulid_b])
    monkeypatch.setattr(upload_procs.ulid, "new", lambda: next(seq))
    first = upload_procs.get_name(user)
    assert first == "m8rsb2aaaa"

    inserted = database.add_post(
        user_id=user.id,
        name=first,
        ext="txt",
        title="Existing",
        original="existing",
        mtype="text/plain",
        size=3,
        file_hash="hash_existing",
        privacy="public",
        description="",
        value="",
        ip="127.0.0.1",
    )

    assert inserted is True

    # Next call collides on ulid_a and must automatically retry to ulid_b.
    second = upload_procs.get_name(user)
    assert second == "m8rsb2bbbb"

    # Exhausting all retries raises RuntimeError.
    monkeypatch.setattr(upload_procs.ulid, "new", lambda: ulid_a)

    with pytest.raises(RuntimeError):
        upload_procs.get_name(user, max_attempts=3)


def test_add_post_rejects_duplicate_name_and_upload_never_overwrites_on_collision(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Duplicate post names return False from add_post and never overwrite files or leave orphans."""
    user = make_user("collider", "pass12345", poster=True, lister=True)
    login_as(client, user)
    existing_path = utils.files_dir() / "taken12345.txt"
    existing_path.write_bytes(b"original content")

    assert (
        database.add_post(
            user_id=user.id,
            name="taken12345",
            ext="txt",
            title="Original Post",
            original="orig",
            mtype="text/plain",
            size=16,
            file_hash="hash_orig",
            privacy="public",
            description="",
            value="",
            ip="127.0.0.1",
        )
        is True
    )

    # Direct duplicate insert returns False and preserves the existing post row.
    assert (
        database.add_post(
            user_id=user.id,
            name="taken12345",
            ext="txt",
            title="Duplicate Attempt",
            original="dup",
            mtype="text/plain",
            size=9,
            file_hash="hash_dup",
            privacy="public",
            description="",
            value="",
            ip="127.0.0.1",
        )
        is False
    )

    assert database.get_posts(name="taken12345")[0].title == "Original Post"

    # Simulate a race where get_name yields the existing name first (same ext -> FileExistsError),
    # then a fresh name; the existing file must not be overwritten.
    candidates_same_ext = iter(["taken12345", "fresh11111"])
    monkeypatch.setattr(upload_procs, "get_name", lambda u: next(candidates_same_ext))

    resp_1 = client.post(
        "/",
        data={"file": (BytesIO(b"new txt data"), "new.txt"), "title": "New Txt"},
        content_type="multipart/form-data",
    )

    assert resp_1.status_code == 302
    assert extract_post_name(resp_1.headers["Location"]) == "fresh11111"
    assert existing_path.read_bytes() == b"original content"
    assert (utils.files_dir() / "fresh11111.txt").read_bytes() == b"new txt data"

    # Simulate a race where get_name yields the existing name with a DIFFERENT extension:
    # the DB rejects the duplicate name, the temporary file is unlinked (no orphan), and retry succeeds.
    candidates_diff_ext = iter(["taken12345", "fresh22222"])
    monkeypatch.setattr(upload_procs, "get_name", lambda u: next(candidates_diff_ext))

    resp_2 = client.post(
        "/",
        data={"file": (BytesIO(b"new md data"), "doc.md"), "title": "New Md"},
        content_type="multipart/form-data",
    )

    assert resp_2.status_code == 302
    assert extract_post_name(resp_2.headers["Location"]) == "fresh22222"
    assert not (utils.files_dir() / "taken12345.md").exists()
    assert (utils.files_dir() / "fresh22222.md").read_bytes() == b"new md data"
    assert existing_path.read_bytes() == b"original content"


def test_unsanitized_extensions_are_cleaned_and_deletable(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Single-file and pastebin extensions must be sanitized so files stay valid and deletable."""
    assert utils.clean_extension(".txt\\bad\nline") == "txtbadline"
    assert utils.fix_filename("notes") == "notes.txt"
    assert utils.fix_filename("bad.txt\\evil") == "bad.txtevil"
    assert utils.fix_filename(".hidden") == "paste.hidden"
    assert utils.fix_filename("bad.!!!") == "bad.txt"
    user = make_user("extuser", "pass12345", poster=True, lister=True)
    login_as(client, user)

    resp = client.post(
        "/",
        data={
            "file": (BytesIO(b"payload"), "weird.txt\\bad"),
            "title": "Weird Ext",
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    assert resp.headers["Location"].startswith("/post/")
    name = extract_post_name(resp.headers["Location"])
    db_post = database.get_posts(name=name)[0]
    full_name = post_procs.get_full_name(db_post)
    assert db_post.ext == "txtbad"
    assert utils.valid_file_name(full_name)
    saved_path = utils.files_dir() / full_name
    assert saved_path.is_file()
    del_resp = client.post("/delete_post", json={"post_id": db_post.id})
    assert del_resp.status_code == 200
    assert not saved_path.exists()


def test_metadata_stripping_runs_before_hashing_and_db_insert(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Strip metadata before DB insert so stored size and file_hash match the file on disk."""
    config.remove_metadata = True
    stripped_bytes = b"clean-image-bytes"

    def fake_remove_metadata(path: Path, timeout: float = 30.0) -> None:
        del timeout
        path.write_bytes(stripped_bytes)

    monkeypatch.setattr(utils, "remove_metadata", fake_remove_metadata)
    user = make_user("metauser", "pass12345", poster=True, lister=True)
    login_as(client, user)

    resp = client.post(
        "/",
        data={
            "file": (BytesIO(b"raw-image-with-exif-gps-data"), "photo.jpg"),
            "title": "Photo",
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    name = extract_post_name(resp.headers["Location"])
    db_post = database.get_posts(name=name)[0]
    saved_path = utils.files_dir() / post_procs.get_full_name(db_post)
    assert saved_path.read_bytes() == stripped_bytes
    assert db_post.size == len(stripped_bytes)
    assert db_post.file_hash == hashlib.sha256(stripped_bytes).hexdigest()


def test_magic_output_enforces_user_quota_before_saving(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject magic conversion outputs that exceed the user's max_size quota."""
    config.magic_enabled = True
    config.image_magic_enabled = True
    user = make_user(
        "mageuser", "pass12345", poster=True, lister=True, mage=True, max_size=1
    )

    login_as(client, user)
    monkeypatch.setattr(magic_procs, "is_image_magic", lambda req, f: True)

    monkeypatch.setattr(
        magic_procs,
        "do_magic",
        lambda what, files: (b"x" * 1_500_000, ".jpg"),
    )

    resp = client.post(
        "/",
        data={
            "file": (BytesIO(b"tiny"), "tiny.png"),
            "image_magic": "on",
            "title": "Big Magic",
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/message")
    assert database.get_posts() == []


def test_upload_template_renders_visual_magic_name_and_default_privacy(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Upload form binds visual_magic to its own field name and honors public default privacy."""
    config.show_privacy_select = True
    config.default_privacy_lister = "public"
    user = make_user("tpluser", "pass12345", poster=True, lister=True)
    login_as(client, user)
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert 'id="visual_magic" name="visual_magic"' in html
    assert 'href="/static/css/upload.css"' in html
    pub_idx = html.index('<option value="public">Public</option>')
    priv_idx = html.index('<option value="private">Private</option>')
    assert pub_idx < priv_idx


def test_titles_collapse_whitespace_on_upload_and_edit(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Titles normalize internal/outer whitespace on upload and edit, and blank titles fall back."""
    config.allow_edit = True
    config.default_title = "Untitled"
    user = make_user("titleuser", "pass12345", poster=True, lister=True)
    login_as(client, user)

    resp = client.post(
        "/",
        data={
            "file": (BytesIO(b"hello"), "hello.txt"),
            "title": "  Hello   world\t\n  again  ",
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    name = extract_post_name(resp.headers["Location"])
    db_post = database.get_posts(name=name)[0]
    assert db_post.title == "Hello world again"

    edit_resp = client.post(
        "/edit_title",
        json={"ids": [db_post.id], "title": "  New\t\tTitle   Here  "},
    )

    assert edit_resp.status_code == 200
    assert edit_resp.get_json()["title"] == "New Title Here"
    assert database.get_posts(name=name)[0].title == "New Title Here"

    blank_resp = client.post(
        "/",
        data={
            "file": (BytesIO(b"other"), "other.txt"),
            "title": "   \t  ",
        },
        content_type="multipart/form-data",
    )

    assert blank_resp.status_code == 302
    blank_name = extract_post_name(blank_resp.headers["Location"])
    assert database.get_posts(name=blank_name)[0].title == "Untitled"


def test_single_file_magic_requires_mage_permission(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-mages requesting image magic keep the original file instead of running ffmpeg."""
    config.magic_enabled = True
    config.image_magic_enabled = True
    calls: list[str] = []

    def fake_do_magic(what: str, files: list[FileStorage]) -> tuple[bytes, str]:
        del files
        calls.append(what)
        return b"converted-jpg", ".jpg"

    monkeypatch.setattr(magic_procs, "do_magic", fake_do_magic)
    muggle = make_user("plainuser", "pass12345", poster=True, mage=False)
    login_as(client, muggle)

    resp = client.post(
        "/",
        data={"file": (BytesIO(b"rawpng"), "pic.png"), "image_magic": "on"},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    assert calls == []
    db_post = database.get_posts(name=extract_post_name(resp.headers["Location"]))[0]
    assert db_post.ext == "png"


def test_youtube_url_post_works_without_youtube_key(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """YouTube URL posts fall back to the generic page fetch when no API key is set."""
    config.fetch_youtube = True
    config.fetch_url = True
    config.youtube_key = ""

    monkeypatch.setattr(
        utils, "get_url_info", lambda url: ("Some Video - YouTube", "")
    )

    user = make_user("yter", "pass12345", poster=True, lister=True)
    login_as(client, user)
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

    resp = client.post(
        "/",
        data={"title": url, "privacy": "public"},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    db_post = database.get_posts(name=extract_post_name(resp.headers["Location"]))[0]
    assert db_post.mtype == "mode/url"
    assert db_post.value == url
    assert db_post.title == "Some Video - YouTube"


def test_url_post_works_with_fetching_disabled(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """URL posts are still created (title = URL) when all metadata fetching is off."""
    config.fetch_youtube = False
    config.fetch_url = False
    user = make_user("nofetch", "pass12345", poster=True, lister=True)
    login_as(client, user)
    url = "https://example.org/page"

    resp = client.post(
        "/",
        data={"title": url, "privacy": "public"},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    db_post = database.get_posts(name=extract_post_name(resp.headers["Location"]))[0]
    assert db_post.mtype == "mode/url"
    assert db_post.value == url


def test_api_upload_returns_existing_public_duplicate(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    api_upload_url: str,
) -> None:
    """Like web uploads, re-uploading an existing public file via the API returns that post."""
    config.allow_same_hash = False
    config.remove_metadata = False
    make_user("dupapi", "apipass123", poster=True, apiuser=True)
    names: list[str] = []

    for _ in range(2):
        resp = client.post(
            api_upload_url,
            headers=basic_auth_header("dupapi", "apipass123"),
            data={
                "file": (BytesIO(b"same api bytes"), "dup.txt"),
                "privacy": "public",
            },
            content_type="multipart/form-data",
        )

        assert resp.status_code == 200
        names.append(resp.get_data(as_text=True).strip())

    assert names[0] == names[1]
    assert len(database.get_posts(name=names[0])) == 1
    assert len(database.get_posts()) == 1
