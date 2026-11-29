from __future__ import annotations

# Standard
import json
from io import BytesIO
from collections.abc import Callable

# Libraries
import pyotp
from flask.testing import FlaskClient

# Modules
import app as app_module
import otp_procs
import user_procs
import utils
from config import config


def read_captcha_answer(captcha_key: str) -> int:
    """Read the expected numeric answer for a generated captcha directly from FakeRedis."""
    raw = utils.redis_client.get(captcha_key)
    assert raw is not None
    data = json.loads(raw)
    return int(data["answer"])


def enable_otp_for_user(
    client: FlaskClient,
) -> tuple[str, list[str]]:
    """Run the /otp/setup + /otp/confirm flow for the currently logged-in client."""
    setup_resp = client.post("/otp/setup", json={})
    assert setup_resp.status_code == 200
    assert setup_resp.headers.get("Cache-Control") == "no-store"
    setup_data = setup_resp.get_json()
    secret = str(setup_data["secret"])
    assert len(secret) >= 16
    assert str(setup_data["qr"]).startswith("data:image/svg+xml")

    # Use a step in the past (-1) so subsequent test steps can still use the current step (0).
    code = pyotp.TOTP(secret).at((utils.now() // 30 - 1) * 30)
    confirm_resp = client.post("/otp/confirm", json={"code": code})
    assert confirm_resp.status_code == 200
    assert confirm_resp.headers.get("Cache-Control") == "no-store"
    confirm_data = confirm_resp.get_json()
    codes = list(confirm_data["backup_codes"])
    assert len(codes) == otp_procs.BACKUP_CODE_COUNT
    return secret, codes


def test_otp_setup_two_step_login_replay_and_api_upload(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
    api_upload_url: str,
) -> None:
    """Verify OTP setup, replay protection, two-step login, backup codes, and unaffected API uploads."""
    user = make_user("alice", "pass12345", apiuser=True)
    login_as(client, user)
    status_before = client.get("/otp/status").get_json()
    assert status_before["enabled"] is False
    assert status_before["backup_remaining"] == 0
    secret, backup_codes = enable_otp_for_user(client)
    status_after = client.get("/otp/status").get_json()
    assert status_after["enabled"] is True
    assert status_after["backup_remaining"] == otp_procs.BACKUP_CODE_COUNT

    # API uploads remain username + password only even when OTP is enabled.
    api_resp = client.post(
        api_upload_url,
        data={
            "username": "alice",
            "password": "pass12345",
            "file": (BytesIO(b"hello api"), "hello.txt"),
        },
        content_type="multipart/form-data",
    )

    assert api_resp.status_code == 200
    assert b"Error:" not in api_resp.data

    # Log out and perform two-step login.
    client.get("/logout")
    client.set_cookie("welcomed", "1")

    step1 = client.post(
        "/login",
        data={"username": "alice", "password": "pass12345"},
    )

    assert step1.status_code == 302
    assert "/login/otp" in step1.headers["Location"]

    # Session must NOT be authenticated before completing step 2.
    assert client.get("/get_icons").status_code == 302

    # Wrong OTP code is rejected while keeping the challenge alive.
    bad_step2 = client.post("/login/otp", data={"otp_code": "000000"})
    assert bad_step2.status_code == 200
    assert b"Invalid authentication code" in bad_step2.data

    # Valid TOTP code completes login.
    live_code = pyotp.TOTP(secret).now()
    good_step2 = client.post("/login/otp", data={"otp_code": live_code})
    assert good_step2.status_code == 302
    assert good_step2.headers["Location"].endswith("/")
    assert client.get("/get_icons").status_code == 200

    # Replaying the exact same TOTP code within the same 30s window must fail.
    client.get("/logout")
    client.post("/login", data={"username": "alice", "password": "pass12345"})
    replay = client.post("/login/otp", data={"otp_code": live_code})
    assert replay.status_code == 200
    assert b"Invalid authentication code" in replay.data

    # A one-time backup code works once, then cannot be reused.
    used_backup = backup_codes[0]
    backup_ok = client.post("/login/otp", data={"otp_code": used_backup})
    assert backup_ok.status_code == 302
    assert client.get("/get_icons").status_code == 200
    status_used = client.get("/otp/status").get_json()
    assert status_used["backup_remaining"] == otp_procs.BACKUP_CODE_COUNT - 1

    client.get("/logout")
    client.post("/login", data={"username": "alice", "password": "pass12345"})
    backup_reuse = client.post("/login/otp", data={"otp_code": used_backup})
    assert backup_reuse.status_code == 200
    assert b"Invalid authentication code" in backup_reuse.data


def test_otp_password_recovery_with_captcha_and_session_invalidation(
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Recover password with 4-operand captcha + OTP/backup code, invalidate old sessions, and redirect to /login."""
    user = make_user("bob", "oldpass123")
    other_client = app_module.app.test_client()
    client = app_module.app.test_client()
    login_as(other_client, user)
    login_as(client, user)
    secret, backup_codes = enable_otp_for_user(client)
    client.get("/logout")

    # Enable recover captcha (4 operands, 1 digit each -> sum is between 4 and 36).
    config.captcha_enabled = True
    config.recover_captcha_enabled = True
    config.recover_captcha_items = 4
    config.recover_captcha_digits = 1
    cap = client.post("/captcha", json={"purpose": "recover"}).get_json()
    assert cap["enabled"] is True
    answer = read_captcha_answer(cap["captcha_key"])
    assert 4 <= answer <= 36

    # Nonexistent username or user without OTP returns generic error (no enumeration).
    no_otp_user = make_user("carol", "carolpass1")

    for target in ("missinguser", no_otp_user.username):
        cap_i = client.post("/captcha", json={"purpose": "recover"}).get_json()
        ans_i = read_captcha_answer(cap_i["captcha_key"])

        fail = client.post(
            "/recover",
            data={
                "username": target,
                "otp_code": "123456",
                "password": "newpassword123",
                "password_2": "newpassword123",
                "captcha_key": cap_i["captcha_key"],
                "solution": str(ans_i),
            },
        )

        assert fail.status_code == 200
        assert b"Invalid username or code" in fail.data

    # Valid recovery with backup code succeeds and redirects to /login with confirmation notice.
    cap_ok = client.post("/captcha", json={"purpose": "recover"}).get_json()
    ans_ok = read_captcha_answer(cap_ok["captcha_key"])

    ok_resp = client.post(
        "/recover",
        data={
            "username": "bob",
            "otp_code": backup_codes[1],
            "password": "brandnewpass456",
            "password_2": "brandnewpass456",
            "captcha_key": cap_ok["captcha_key"],
            "solution": str(ans_ok),
        },
    )

    assert ok_resp.status_code == 302
    assert ok_resp.headers["Location"].endswith("/login")

    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert b"Password updated" in login_page.data
    assert b'value="bob"' in login_page.data

    # Previously logged-in session must now be invalidated via pw_token mismatch.
    assert other_client.get("/get_icons").status_code == 302

    # Logging in with the new password + TOTP succeeds.
    config.captcha_enabled = False
    client.set_cookie("welcomed", "1")

    step1 = client.post(
        "/login", data={"username": "bob", "password": "brandnewpass456"}
    )

    assert step1.status_code == 302
    assert "/login/otp" in step1.headers["Location"]
    step2 = client.post("/login/otp", data={"otp_code": pyotp.TOTP(secret).now()})
    assert step2.status_code == 302
    assert client.get("/get_icons").status_code == 200

    # Disabling config.otp_recover_enabled blocks /recover and its /captcha purpose.
    config.otp_recover_enabled = False
    assert client.post("/captcha", json={"purpose": "recover"}).status_code == 400
    disabled_page = client.get("/recover")
    assert b'name="otp_code"' not in disabled_page.data


def test_logged_in_otp_regenerate_disable_and_admin_controls(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Logged-in users can regenerate/disable OTP without OTP; admins see OTP column and can disable it."""
    admin = make_user("admin", "adminpass123", admin=True)
    target = make_user("dave", "davepass123")
    login_as(client, target)
    _, old_codes = enable_otp_for_user(client)

    # Regenerate backup codes replaces previous codes without requiring OTP.
    regen = client.post("/otp/backup_codes", json={})
    assert regen.status_code == 200
    new_codes = list(regen.get_json()["backup_codes"])
    assert len(new_codes) == otp_procs.BACKUP_CODE_COUNT
    assert set(new_codes) != set(old_codes)

    # Non-admin cannot use /mod_user to disable OTP on anyone.
    non_admin_mod = client.post(
        "/mod_user",
        json={"ids": [target.id], "what": "otp", "value": 0, "vtype": "bool"},
    )

    assert non_admin_mod.status_code == 400

    # Admin sees OTP column on /admin/users and can disable OTP via /mod_user.
    login_as(client, admin)
    users_html = client.get("/admin/users?sort=otp_desc").get_data(as_text=True)
    assert 'data-sort="otp"' in users_html
    assert 'data-otp="Yes"' in users_html

    # Admin cannot enable OTP via /mod_user.
    bad_enable = client.post(
        "/mod_user",
        json={"ids": [target.id], "what": "otp", "value": 1, "vtype": "bool"},
    )

    assert bad_enable.status_code == 400

    # Admin disables target's OTP via /mod_user.
    disable_mod = client.post(
        "/mod_user",
        json={"ids": [target.id], "what": "otp", "value": 0, "vtype": "bool"},
    )

    assert disable_mod.status_code == 200
    refreshed = user_procs.get_user(target.id)
    assert refreshed is not None
    assert refreshed.otp_enabled is False

    # Re-enable OTP on target, then verify admin can disable via /edit_user/<id> form.
    login_as(client, target)
    enable_otp_for_user(client)
    login_as(client, admin)
    edit_page = client.get(f"/edit_user/{target.id}").get_data(as_text=True)
    assert 'name="otp"' in edit_page

    # Submitting with otp unchecked disables OTP.
    edit_post = client.post(
        f"/edit_user/{target.id}",
        data={
            "username": target.username,
            "name": target.name,
            "rpm": "0",
            "max_size": "0",
            "mark": "",
            "password": "",
            "reader": "on",
            "lister": "on",
            "poster": "on",
            "reacter": "on",
        },
    )

    assert edit_post.status_code == 200
    refreshed_after_edit = user_procs.get_user(target.id)
    assert refreshed_after_edit is not None
    assert refreshed_after_edit.otp_enabled is False

    # Re-enable and verify user can disable their own OTP directly via /otp/disable.
    login_as(client, target)
    enable_otp_for_user(client)
    self_disable = client.post("/otp/disable", json={})
    assert self_disable.status_code == 200
    refreshed_self = user_procs.get_user(target.id)
    assert refreshed_self is not None
    assert refreshed_self.otp_enabled is False
