from __future__ import annotations

# Standard
from collections.abc import Callable
from io import BytesIO

# Libraries
import pytest
from flask.testing import FlaskClient

# Modules
import app as app_module
import database
import user_procs
from config import config


def test_register_login_and_logout_flow(client: FlaskClient) -> None:
    """Register a new user, verify session persistence, log out, and log back in."""
    reg = client.post(
        "/register",
        data={
            "username": "newuser",
            "password": "password123",
            "password_2": "password123",
            "name": "New User",
        },
    )

    assert reg.status_code == 302
    assert reg.headers["Location"].endswith("/welcome")
    created = user_procs.get_user(username="newuser")
    assert created is not None
    assert created.name == "New User"

    welcome_resp = client.get("/welcome")
    assert welcome_resp.status_code == 200
    set_cookies = welcome_resp.headers.getlist("Set-Cookie")
    assert all(not c.startswith("welcomed=") for c in set_cookies)

    with client.session_transaction() as sess:
        assert sess.get("user_id") == created.id
        assert sess.get("pw_token")

    # GET /logout must be rejected so image tags cannot force-logout users.
    get_out = client.get("/logout")
    assert get_out.status_code == 405

    with client.session_transaction() as sess:
        assert sess.get("user_id") == created.id

    out = client.post("/logout")
    assert out.status_code == 302

    with client.session_transaction() as sess:
        assert "user_id" not in sess

    bad_login = client.post(
        "/login",
        data={"username": "newuser", "password": "wrongpassword"},
    )

    assert bad_login.status_code == 200
    assert b"Invalid username or password" in bad_login.data

    good_login = client.post(
        "/login",
        data={"username": "newuser", "password": "password123"},
    )

    assert good_login.status_code == 302
    assert good_login.headers["Location"].endswith("/")


def test_register_code_enforced(client: FlaskClient) -> None:
    """Reject registration when register_code is configured and mismatched."""
    config.register_code = "INVITE-42"

    bad = client.post(
        "/register",
        data={
            "username": "bob",
            "password": "password123",
            "password_2": "password123",
            "code": "WRONG",
        },
    )

    assert bad.status_code == 200
    assert b"Invalid code" in bad.data
    assert user_procs.get_user(username="bob") is None

    good = client.post(
        "/register",
        data={
            "username": "bob",
            "password": "password123",
            "password_2": "password123",
            "code": "INVITE-42",
        },
    )

    assert good.status_code == 302
    assert good.headers["Location"].endswith("/welcome")
    assert user_procs.get_user(username="bob") is not None


def test_disabled_login_and_register_block_guests_but_allow_admin(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Block guests when login/register are disabled, while letting admins access both."""
    config.login_enabled = False
    config.register_enabled = False
    guest_login = client.get("/login")
    guest_reg = client.get("/register")
    assert b'name="password"' not in guest_login.data
    assert b'name="password_2"' not in guest_reg.data
    admin = make_user("rootadmin", "adminpass123", admin=True)
    login_as(client, admin)
    admin_login = client.get("/login")
    admin_reg = client.get("/register")
    assert b'name="password"' in admin_login.data
    assert b'name="password_2"' in admin_reg.data


def test_upload_and_menu_hide_disabled_login_and_register_buttons(
    client: FlaskClient,
) -> None:
    """Hide login and register buttons on upload page and menu when their configs are false."""
    config.login_enabled = False
    config.register_enabled = True
    resp = client.get("/")
    assert resp.status_code == 200
    assert b'id="login_btn"' not in resp.data
    assert b'id="menu_opts_login"' not in resp.data
    assert b'id="register_btn"' in resp.data
    assert b'id="menu_opts_register"' in resp.data
    config.login_enabled = True
    config.register_enabled = False
    resp = client.get("/")
    assert resp.status_code == 200
    assert b'id="login_btn"' in resp.data
    assert b'id="menu_opts_login"' in resp.data
    assert b'id="register_btn"' not in resp.data
    assert b'id="menu_opts_register"' not in resp.data
    config.login_enabled = False
    config.register_enabled = False
    config.show_links = True
    resp = client.get("/")
    assert resp.status_code == 200
    assert b'id="login_btn"' not in resp.data
    assert b'id="register_btn"' not in resp.data
    assert b'id="menu_opts_login"' not in resp.data
    assert b'id="menu_opts_register"' not in resp.data
    assert b'id="menu_btn"' in resp.data
    assert b'id="menu_opts_links"' in resp.data


def test_empty_menu_hides_menu_button_and_renders_fallback(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Hide menu triggers and render an empty-state placeholder when no menu items exist."""
    owner = make_user("poster1", "password123", poster=True, lister=True)
    login_as(client, owner)

    up = client.post(
        "/",
        data={
            "file": (BytesIO(b"hello world"), "hello.txt"),
            "title": "Public Post",
            "privacy": "public",
        },
        content_type="multipart/form-data",
    )

    assert up.status_code == 302
    post_name = up.headers["Location"].rsplit("/", 1)[-1]
    client.post("/logout")
    config.login_enabled = False
    config.register_enabled = False
    config.show_links = False
    config.list_private = True
    config.public_posts = True
    index_resp = client.get("/")
    assert index_resp.status_code == 200
    assert b'id="menu_btn"' not in index_resp.data
    assert b'id="buttons"' not in index_resp.data
    assert b'class="dialog_empty"' in index_resp.data
    post_resp = client.get(f"/post/{post_name}")
    assert post_resp.status_code == 200
    assert b'id="menu"' not in post_resp.data
    assert b'class="dialog_empty"' in post_resp.data


def test_password_change_invalidates_other_sessions_but_keeps_self_session(
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Changing password invalidates sibling sessions via pw_token while keeping active one."""
    user = make_user("alice", "oldpass123")
    client_a = app_module.app.test_client()
    client_b = app_module.app.test_client()
    login_as(client_a, user)
    login_as(client_b, user)

    resp = client_a.post(
        "/mod_user",
        json={
            "ids": [user.id],
            "what": "password",
            "value": "newpass456",
            "vtype": "string",
            "current_password": "oldpass123",
        },
    )

    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"

    # Active client_a had its session pw_token rotated, so protected routes keep working.
    assert client_a.get("/get_icons").status_code == 200

    # Sibling client_b still holds the old pw_token and must be logged out.
    b_resp = client_b.get("/get_icons")
    assert b_resp.status_code == 302
    assert "/login" in b_resp.headers["Location"]


def test_mod_user_prevents_privilege_escalation_and_cross_user_edits(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Non-admins cannot escalate privileges, edit others, or skip current_password."""
    alice = make_user("alice", "alicepass123", admin=False, poster=False, max_size=5)
    bob = make_user("bob", "bobpass123", admin=False)
    login_as(client, alice)

    for field, value, vtype in (
        ("admin", True, "bool"),
        ("poster", True, "bool"),
        ("max_size", 9999, "int"),
        ("username", "hacked", "string"),
    ):
        resp = client.post(
            "/mod_user",
            json={"ids": [alice.id], "what": field, "value": value, "vtype": vtype},
        )

        assert resp.status_code == 400
        assert resp.get_json()["status"] == "error"

    cross_user = client.post(
        "/mod_user",
        json={"ids": [bob.id], "what": "name", "value": "Pwned", "vtype": "string"},
    )

    assert cross_user.status_code == 400

    missing_pw = client.post(
        "/mod_user",
        json={
            "ids": [alice.id],
            "what": "password",
            "value": "newpass999",
            "vtype": "string",
        },
    )

    assert missing_pw.status_code == 400
    assert "Current password required" in missing_pw.get_json()["message"]

    wrong_pw = client.post(
        "/mod_user",
        json={
            "ids": [alice.id],
            "what": "password",
            "value": "newpass999",
            "vtype": "string",
            "current_password": "not-the-password",
        },
    )

    assert wrong_pw.status_code == 400
    refreshed_alice = user_procs.get_user(alice.id)
    assert refreshed_alice is not None
    assert not refreshed_alice.admin
    assert not refreshed_alice.poster
    assert refreshed_alice.max_size == 5


def test_role_permissions_enforced_server_side(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    api_upload_url: str,
) -> None:
    """Verify poster, apiuser, reacter, reader, and admin flags are enforced on routes."""
    restricted = make_user(
        "restricted",
        "pass12345",
        admin=False,
        poster=False,
        apiuser=False,
        reacter=False,
        reader=False,
    )

    uploader = make_user("uploader", "pass12345", poster=True, lister=True)

    # Seed a public post so we have a target for reaction and list endpoints.
    login_as(client, uploader)

    up = client.post(
        "/",
        data={"file": (BytesIO(b"hello world"), "hello.txt"), "title": "Seed Post"},
        content_type="multipart/form-data",
    )

    assert up.status_code == 302
    post_name = up.headers["Location"].rsplit("/", 1)[-1]
    posts = database.get_posts(name=post_name)
    assert len(posts) == 1
    post_id = posts[0].id

    # Switch to the restricted user.
    login_as(client, restricted)

    # 1. poster=False blocked on web upload POST (returns over.jinja, not a redirect).
    web_up = client.post(
        "/",
        data={"file": (BytesIO(b"nope"), "nope.txt"), "title": "Denied"},
        content_type="multipart/form-data",
    )

    assert web_up.status_code == 200
    assert len(database.get_posts()) == 1

    # 2. apiuser=False blocked on API upload.
    api_up = client.post(
        api_upload_url,
        data={
            "username": "restricted",
            "password": "pass12345",
            "file": (BytesIO(b"nope"), "nope.txt"),
        },
        content_type="multipart/form-data",
    )

    assert api_up.status_code == 400
    assert b"not allowed to upload through the API" in api_up.data

    # 3. reacter=False blocked on /react.
    react_resp = client.post("/react", json={"post_id": post_id, "text": "nice"})
    assert react_resp.status_code == 400
    assert react_resp.get_json()["status"] == "error"

    # 4. reader=False blocked on /list/posts and /fresh when list_private=True.
    config.list_private = True
    list_resp = client.get("/list/posts")
    assert list_resp.status_code == 302
    assert list_resp.headers["Location"].endswith("/")
    fresh_resp = client.get("/fresh")
    assert fresh_resp.status_code == 302
    assert fresh_resp.headers["Location"].endswith("/")

    # 5. Non-admin blocked on admin-only routes.
    for path in ("/admin/posts", "/admin/users", "/inbox", "/edit_user"):
        admin_resp = client.get(path)
        assert admin_resp.status_code == 302
        assert "/login" in admin_resp.headers["Location"]

    for path in (
        "/delete_posts",
        "/delete_users",
        "/delete_reactions",
        "/delete_messages",
    ):
        admin_post = client.post(path, json={"ids": [1]})
        assert admin_post.status_code == 302
        assert "/login" in admin_post.headers["Location"]


def test_auth_throttling_blocks_after_repeated_failures(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
) -> None:
    """Lock out repeated failed logins for the same IP + username and refund on success."""
    config.auth_fails_per_user = 2
    config.auth_fails_per_ip = 10
    make_user("throttleme", "correctpass")

    for _ in range(2):
        resp = client.post(
            "/login",
            data={"username": "throttleme", "password": "wrong"},
        )

        assert b"Invalid username or password" in resp.data

    blocked = client.post(
        "/login",
        data={"username": "throttleme", "password": "correctpass"},
    )

    assert blocked.status_code == 200
    assert b"Too many failed attempts" in blocked.data


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("/list/posts", "/list/posts"),
        ("/post/abc?x=1", "/post/abc?x=1"),
        ("//evil.com/phish", "/"),
        ("/\\evil.com/phish", "/"),
        ("https://evil.com", "/"),
        ("/welcome", "/"),
        ("/ok\r\nSet-Cookie: evil=1", "/"),
        ("/\t/evil.com", "/"),
        ("/\x00/evil.com", "/"),
        ("", "/"),
        (None, "/"),
    ],
)
def test_safe_next_url_blocks_open_redirects(raw: str | None, expected: str) -> None:
    """Allow only safe relative paths and reject open-redirect or control-char payloads."""

    with app_module.app.test_request_context("/"):
        assert app_module.safe_next_url(raw) == expected
