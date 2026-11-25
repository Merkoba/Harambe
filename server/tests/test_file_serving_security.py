from __future__ import annotations

# Standard
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

# Libraries
from flask.testing import FlaskClient

# Modules
import app as app_module
import database
import user_procs
import utils
from config import config


def create_uploaded_post(
    client: FlaskClient,
    content: bytes,
    filename: str,
    title: str = "Test File",
    description: str = "",
) -> str:
    """Upload a file via the web form and return the created post slug."""
    resp = client.post(
        "/",
        data={
            "file": (BytesIO(content), filename),
            "title": title,
            "description": description,
            "privacy": "public",
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    return resp.headers["Location"].split("?", 1)[0].rsplit("/", 1)[-1]


def test_uploaded_file_and_sample_responses_have_security_headers(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    file_route_prefix: str,
) -> None:
    """Serve uploaded files and samples with CSP sandbox and X-Content-Type-Options nosniff."""
    user = make_user("alice", "pass12345")
    login_as(client, user)
    html_payload = b"<html><body><script>alert(1)</script></body></html>"
    post_name = create_uploaded_post(client, html_payload, "evil.html", title="HTML")
    file_resp = client.get(f"{file_route_prefix}/{post_name}")
    assert file_resp.status_code == 200
    assert file_resp.headers.get("Content-Security-Policy") == "sandbox"
    assert file_resp.headers.get("X-Content-Type-Options") == "nosniff"

    # Place a sample file and verify sample route also hardens headers.
    sample_path = utils.samples_dir() / f"{post_name}.txt"
    sample_path.write_text("sample preview", encoding="utf-8")
    sample_resp = client.get(f"/sample/{post_name}")
    assert sample_resp.status_code == 200
    assert sample_resp.headers.get("Content-Security-Policy") == "sandbox"
    assert sample_resp.headers.get("X-Content-Type-Options") == "nosniff"


def test_jinja_autoescape_prevents_stored_xss(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Escape raw HTML/script payloads in titles, descriptions, and reactions in .jinja views."""
    xss = "<script>window.__xss=1</script>"
    user = make_user("xssuser", "pass12345", name="<b>BoldUser</b>")
    login_as(client, user)

    post_name = create_uploaded_post(
        client,
        b"plain text",
        "safe.txt",
        title=xss,
        description=f"desc {xss}",
    )

    post_id = database.get_posts(name=post_name)[0].id
    react_resp = client.post("/react", json={"post_id": post_id, "text": xss})
    assert react_resp.status_code == 200
    page = client.get(f"/post/{post_name}")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert xss not in body
    assert "&lt;script&gt;window.__xss=1&lt;/script&gt;" in body


def test_public_posts_false_gates_post_file_sample_refresh_and_data(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    file_route_prefix: str,
) -> None:
    """Block anonymous access to post and media endpoints when public_posts is False."""
    user = make_user("owner", "pass12345")
    login_as(client, user)
    post_name = create_uploaded_post(client, b"secret content", "doc.txt", title="Doc")
    post_id = database.get_posts(name=post_name)[0].id
    (utils.samples_dir() / f"{post_name}.txt").write_text("preview", encoding="utf-8")
    config.public_posts = False
    anon = app_module.app.test_client()
    assert b"secret content" not in anon.get(f"{file_route_prefix}/{post_name}").data
    assert b"preview" not in anon.get(f"/sample/{post_name}").data
    assert b"Doc" not in anon.get(f"/post/{post_name}").data

    assert (
        anon.post("/refresh", json={"post_id": post_id, "name": post_name}).status_code
        == 400
    )

    assert b"Doc" not in anon.get(f"/data/{post_name}").data

    # Logged-in user can still access everything.
    assert client.get(f"{file_route_prefix}/{post_name}").data == b"secret content"
    assert client.get(f"/sample/{post_name}").data == b"preview"

    assert (
        client.post(
            "/refresh", json={"post_id": post_id, "name": post_name}
        ).status_code
        == 200
    )


def test_hotlink_protection_blocks_external_and_missing_referrers(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    file_route_prefix: str,
) -> None:
    """Return 403 when allow_hotlinks is False unless Referer matches host URL."""
    user = make_user("hotlink", "pass12345")
    login_as(client, user)
    post_name = create_uploaded_post(client, b"protected bytes", "pic.txt")
    (utils.samples_dir() / f"{post_name}.txt").write_text("thumb", encoding="utf-8")
    config.allow_hotlinks = False

    # Missing Referer -> 403
    assert client.get(f"{file_route_prefix}/{post_name}").status_code == 403
    assert client.get(f"/sample/{post_name}").status_code == 403

    # External Referer -> 403
    ext = client.get(
        f"{file_route_prefix}/{post_name}",
        headers={"Referer": "https://other-site.example/page"},
    )

    assert ext.status_code == 403

    # Same-origin Referer -> 200
    same = client.get(
        f"{file_route_prefix}/{post_name}",
        headers={"Referer": f"http://localhost/post/{post_name}"},
    )

    assert same.status_code == 200
    assert same.data == b"protected bytes"


def test_x_sendfile_sets_expected_headers(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    file_route_prefix: str,
) -> None:
    """When USE_X_SENDFILE is enabled, emit X-Sendfile, Content-Length 0, and Accept-Ranges."""
    user = make_user("sendfileuser", "pass12345")
    login_as(client, user)
    post_name = create_uploaded_post(client, b"0123456789abcdef", "video.txt")
    app_module.app.config["USE_X_SENDFILE"] = True
    resp = client.get(f"{file_route_prefix}/{post_name}")
    assert resp.status_code == 200
    assert "X-Sendfile" in resp.headers
    assert resp.headers["X-Sendfile"].endswith(f"{post_name}.txt")
    assert resp.content_length == 0
    assert resp.headers.get("Accept-Ranges") == "bytes"
    assert resp.headers.get("Content-Security-Policy") == "sandbox"


def test_file_view_counting_respects_range_and_post_referrer(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    file_route_prefix: str,
) -> None:
    """Count direct/bytes=0 downloads, ignore mid-file Range seeks and /post/<name> referrers."""
    user = make_user("viewer", "pass12345")
    login_as(client, user)
    post_name = create_uploaded_post(client, b"a" * 500, "clip.txt")
    post_id = database.get_posts(name=post_name)[0].id

    # Mid-file Range request should NOT count as a view.
    r_mid = client.get(
        f"{file_route_prefix}/{post_name}",
        headers={"Range": "bytes=100-199"},
    )

    assert r_mid.status_code == 206
    assert utils.get_pending_views(post_id) == 0

    # Request originating from /post/<name> should NOT double-count a view.
    r_post_ref = client.get(
        f"{file_route_prefix}/{post_name}",
        headers={"Referer": f"http://localhost/post/{post_name}"},
    )

    assert r_post_ref.status_code == 200
    assert utils.get_pending_views(post_id) == 0

    # Initial bytes=0- direct fetch SHOULD count as 1 view.
    r_start = client.get(
        f"{file_route_prefix}/{post_name}",
        headers={"Range": "bytes=0-99"},
    )

    assert r_start.status_code == 206
    assert utils.get_pending_views(post_id) == 1

    # Flushing pending views persists the buffered count into SQLite.
    flushed = utils.flush_pending_views(force=True)
    assert flushed == 1
    assert utils.get_pending_views(post_id) == 0
    assert database.get_posts(post_id=post_id)[0].views == 1


def test_info_pages_prefer_static_pages_override_over_static_info(
    client: FlaskClient,
    tmp_path: Path,
) -> None:
    """Serve static/pages/<file> when present, otherwise fall back to static/info/<file>."""
    pages_dir = tmp_path / "pages"
    info_dir = tmp_path / "info"
    pages_dir.mkdir()
    info_dir.mkdir()
    (info_dir / "terms.html").write_text("default terms", encoding="utf-8")
    (info_dir / "robots.txt").write_text("User-agent: *\nAllow: /", encoding="utf-8")
    orig_static = app_module.app.static_folder
    app_module.app.static_folder = str(tmp_path)

    try:
        app_module.info_page_cache.clear()
        resp_default = client.get("/terms")
        assert resp_default.status_code == 200
        assert resp_default.get_data(as_text=True) == "default terms"

        # Add an override in static/pages/terms.html and clear cache to confirm precedence.
        (pages_dir / "terms.html").write_text("custom terms", encoding="utf-8")
        app_module.info_page_cache.clear()
        resp_custom = client.get("/terms")
        assert resp_custom.status_code == 200
        assert resp_custom.get_data(as_text=True) == "custom terms"

        # Info pages should not carry the upload-file sandbox CSP.
        assert "Content-Security-Policy" not in resp_custom.headers

        # Unoverridden page still resolves from info/.
        resp_robots = client.get("/robots.txt")
        assert resp_robots.status_code == 200
        assert "User-agent: *" in resp_robots.get_data(as_text=True)
    finally:
        app_module.app.static_folder = orig_static
        app_module.info_page_cache.clear()
