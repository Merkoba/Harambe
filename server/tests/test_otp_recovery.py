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
    current_password: str,
    expect_new_codes: bool = True,
) -> tuple[str, list[str]]:
    """Run the /otp/setup + /otp/confirm flow for the currently logged-in client."""
    setup_resp = client.post("/otp/setup", json={"current_password": current_password})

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

    if expect_new_codes:
        assert len(codes) == otp_procs.BACKUP_CODE_COUNT
        assert confirm_data["backup_remaining"] == otp_procs.BACKUP_CODE_COUNT
    else:
        assert codes == []
        assert confirm_data["backup_remaining"] > 0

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
    secret, backup_codes = enable_otp_for_user(client, "pass12345")
    status_after = client.get("/otp/status").get_json()
    assert status_after["enabled"] is True
    assert status_after["backup_remaining"] == otp_procs.BACKUP_CODE_COUNT

    # OTP secrets and backup hashes must not leak in User repr().
    loaded = user_procs.get_user(user.id)
    assert loaded is not None
    assert secret not in repr(loaded)
    assert "pbkdf2" not in repr(loaded)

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
    client.post("/logout")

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
    client.post("/logout")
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

    client.post("/logout")
    client.post("/login", data={"username": "alice", "password": "pass12345"})
    backup_reuse = client.post("/login/otp", data={"otp_code": used_backup})
    assert backup_reuse.status_code == 200
    assert b"Invalid authentication code" in backup_reuse.data


def test_otp_password_recovery_with_captcha_and_session_invalidation(
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Recover password with backup code + 4-operand captcha, skip OTP once within 2m, and block admins / disabled edit."""
    user = make_user("bob", "oldpass123")
    admin = make_user("boss", "bosspass123", admin=True)
    other_client = app_module.app.test_client()
    client = app_module.app.test_client()
    admin_client = app_module.app.test_client()
    login_as(other_client, user)
    login_as(client, user)
    secret, backup_codes = enable_otp_for_user(client, "oldpass123")
    client.post("/logout")

    # Enable OTP on admin too so we can verify admins are blocked from /recover.
    login_as(admin_client, admin)
    _, admin_backup_codes = enable_otp_for_user(admin_client, "bosspass123")
    admin_client.post("/logout")

    # Start a pending /login/otp challenge with the old password before recovery to verify invalidation.
    stale_client = app_module.app.test_client()

    stale_step1 = stale_client.post(
        "/login", data={"username": "bob", "password": "oldpass123"}
    )

    assert stale_step1.status_code == 302
    assert "/login/otp" in stale_step1.headers["Location"]

    # Enable recover captcha (4 operands, 1 digit each -> sum is between 4 and 36).
    config.captcha_enabled = True
    config.recover_captcha_enabled = True
    config.recover_captcha_items = 4
    config.recover_captcha_digits = 1
    cap = client.post("/captcha", json={"purpose": "recover"}).get_json()
    assert cap["enabled"] is True
    answer = read_captcha_answer(cap["captcha_key"])
    assert 4 <= answer <= 36

    # 1. A 6-digit TOTP code must NOT work on /recover (backup code required).
    cap_totp = client.post("/captcha", json={"purpose": "recover"}).get_json()
    ans_totp = read_captcha_answer(cap_totp["captcha_key"])

    totp_fail = client.post(
        "/recover",
        data={
            "username": "bob",
            "otp_code": pyotp.TOTP(secret).now(),
            "password": "newpassword123",
            "password_2": "newpassword123",
            "captcha_key": cap_totp["captcha_key"],
            "solution": str(ans_totp),
        },
    )

    assert totp_fail.status_code == 200
    assert b"Invalid username or backup code" in totp_fail.data

    # 2. Admin accounts cannot use /recover even with a valid backup code (generic error).
    cap_adm = admin_client.post("/captcha", json={"purpose": "recover"}).get_json()
    ans_adm = read_captcha_answer(cap_adm["captcha_key"])

    admin_fail = admin_client.post(
        "/recover",
        data={
            "username": "boss",
            "otp_code": admin_backup_codes[0],
            "password": "hackedpass123",
            "password_2": "hackedpass123",
            "captcha_key": cap_adm["captcha_key"],
            "solution": str(ans_adm),
        },
    )

    assert admin_fail.status_code == 200
    assert b"Invalid username or backup code" in admin_fail.data

    # 3. Nonexistent username or user without OTP returns generic error (no enumeration).
    no_otp_user = make_user("carol", "carolpass1")

    for target in ("missinguser", no_otp_user.username):
        cap_i = client.post("/captcha", json={"purpose": "recover"}).get_json()
        ans_i = read_captcha_answer(cap_i["captcha_key"])

        fail = client.post(
            "/recover",
            data={
                "username": target,
                "otp_code": "ABCD-EFGH",
                "password": "newpassword123",
                "password_2": "newpassword123",
                "captcha_key": cap_i["captcha_key"],
                "solution": str(ans_i),
            },
        )

        assert fail.status_code == 200
        assert b"Invalid username or backup code" in fail.data

    # 4. Valid recovery with backup code succeeds and redirects to /login with confirmation notice.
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

    # Pending /login/otp challenge started with the old password must also be invalidated.
    stale_step2 = stale_client.post(
        "/login/otp", data={"otp_code": pyotp.TOTP(secret).now()}
    )

    assert stale_step2.status_code == 302
    assert stale_step2.headers["Location"].endswith("/login")
    assert stale_client.get("/get_icons").status_code == 302

    # 5. Logging in right away in the same browser skips Step 2 OTP (2-minute window).
    config.captcha_enabled = False

    quick_login = client.post(
        "/login", data={"username": "bob", "password": "brandnewpass456"}
    )

    assert quick_login.status_code == 302
    assert quick_login.headers["Location"].endswith("/")
    assert client.get("/get_icons").status_code == 200

    # 6. Subsequent logins require Step 2 OTP again (skip marker was single-use).
    client.post("/logout")

    step1 = client.post(
        "/login", data={"username": "bob", "password": "brandnewpass456"}
    )

    assert step1.status_code == 302
    assert "/login/otp" in step1.headers["Location"]
    step2 = client.post("/login/otp", data={"otp_code": pyotp.TOTP(secret).now()})
    assert step2.status_code == 302
    assert client.get("/get_icons").status_code == 200

    # 7. Expired (> 2 min) skip marker does not bypass OTP.
    client.post("/logout")

    with client.session_transaction() as sess:
        refreshed_bob = user_procs.get_user(user.id)
        assert refreshed_bob is not None

        sess["otp_recover_skip"] = {
            "user_id": refreshed_bob.id,
            "pw_token": user_procs.session_token(
                refreshed_bob, str(app_module.app.secret_key)
            ),
            "time": utils.now() - (otp_procs.OTP_RECOVER_SKIP_TTL + 10),
        }

    expired_skip = client.post(
        "/login", data={"username": "bob", "password": "brandnewpass456"}
    )

    assert expired_skip.status_code == 302
    assert "/login/otp" in expired_skip.headers["Location"]

    # 8. Disabling allow_password_edit or otp_recover_enabled blocks /recover and /captcha.
    config.allow_password_edit = False
    assert client.post("/captcha", json={"purpose": "recover"}).status_code == 400
    assert b'name="otp_code"' not in client.get("/recover").data
    assert b'href="/recover"' not in client.get("/login").data
    config.allow_password_edit = True
    config.otp_recover_enabled = False
    assert client.post("/captcha", json={"purpose": "recover"}).status_code == 400
    assert b'name="otp_code"' not in client.get("/recover").data


def test_logged_in_otp_regenerate_disable_and_admin_controls(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Logged-in users must re-enter current password for OTP mutations; admins can disable OTP."""
    admin = make_user("admin", "adminpass123", admin=True)
    target = make_user("dave", "davepass123")
    login_as(client, target)

    # Sensitive OTP endpoints reject missing or wrong current_password (stolen session protection).
    assert client.post("/otp/setup", json={}).status_code == 400

    assert (
        client.post("/otp/setup", json={"current_password": "wrong"}).status_code == 400
    )

    _, old_codes = enable_otp_for_user(client, "davepass123")

    assert client.post("/otp/backup_codes", json={}).status_code == 400

    assert (
        client.post("/otp/backup_codes", json={"current_password": "wrong"}).status_code
        == 400
    )

    # Regenerate backup codes replaces previous codes after verifying current password.
    regen = client.post("/otp/backup_codes", json={"current_password": "davepass123"})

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
    assert otp_procs.count_backup_codes(refreshed) == otp_procs.BACKUP_CODE_COUNT

    # Re-enable OTP on target (preserving existing codes), then verify admin can disable via /edit_user/<id>.
    login_as(client, target)
    enable_otp_for_user(client, "davepass123", expect_new_codes=False)
    login_as(client, admin)
    edit_page = client.get(f"/edit_user/{target.id}").get_data(as_text=True)
    assert 'name="otp"' in edit_page
    assert 'name="otp_shown"' in edit_page

    edit_form = {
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
    }

    # A stale form rendered before OTP was enabled (no otp_shown marker) must not disable OTP.
    stale_post = client.post(f"/edit_user/{target.id}", data=edit_form)
    assert stale_post.status_code == 200
    refreshed_stale = user_procs.get_user(target.id)
    assert refreshed_stale is not None
    assert refreshed_stale.otp_enabled is True

    # Submitting with otp unchecked disables OTP while preserving backup codes.
    edit_post = client.post(
        f"/edit_user/{target.id}",
        data={**edit_form, "otp_shown": "1"},
    )

    assert edit_post.status_code == 200
    refreshed_after_edit = user_procs.get_user(target.id)
    assert refreshed_after_edit is not None
    assert refreshed_after_edit.otp_enabled is False

    assert (
        otp_procs.count_backup_codes(refreshed_after_edit)
        == otp_procs.BACKUP_CODE_COUNT
    )

    # Re-enable and verify user can disable their own OTP directly via /otp/disable with current password.
    login_as(client, target)
    enable_otp_for_user(client, "davepass123", expect_new_codes=False)

    # Clearing backup codes must be blocked while OTP is enabled.
    clear_blocked = client.post(
        "/otp/backup_codes/clear", json={"current_password": "davepass123"}
    )

    assert clear_blocked.status_code == 400

    assert (
        client.get("/otp/status").get_json()["backup_remaining"]
        == otp_procs.BACKUP_CODE_COUNT
    )

    assert client.post("/otp/disable", json={}).status_code == 400
    assert (
        client.post("/otp/disable", json={"current_password": "wrong"}).status_code
        == 400
    )

    self_disable = client.post("/otp/disable", json={"current_password": "davepass123"})

    assert self_disable.status_code == 200
    assert self_disable.get_json()["backup_remaining"] == otp_procs.BACKUP_CODE_COUNT
    refreshed_self = user_procs.get_user(target.id)
    assert refreshed_self is not None
    assert refreshed_self.otp_enabled is False
    assert otp_procs.count_backup_codes(refreshed_self) == otp_procs.BACKUP_CODE_COUNT


def test_standalone_backup_codes_recovery_clear_and_otp_preservation(
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Verify standalone backup codes work without OTP, can be cleared, and are preserved when toggling OTP."""
    user = make_user("erin", "erinpass123")
    admin = make_user("chief", "chiefpass123", admin=True)
    client = app_module.app.test_client()
    other_client = app_module.app.test_client()
    admin_client = app_module.app.test_client()
    login_as(other_client, user)
    login_as(client, user)

    # Generate backup codes without enabling OTP.
    gen_resp = client.post(
        "/otp/backup_codes", json={"current_password": "erinpass123"}
    )

    assert gen_resp.status_code == 200
    assert gen_resp.headers.get("Cache-Control") == "no-store"
    gen_data = gen_resp.get_json()
    codes = list(gen_data["backup_codes"])
    assert len(codes) == otp_procs.BACKUP_CODE_COUNT
    status = client.get("/otp/status").get_json()
    assert status["enabled"] is False
    assert status["backup_remaining"] == otp_procs.BACKUP_CODE_COUNT

    # Login remains single-step (no OTP redirect) when only backup codes exist.
    config.captcha_enabled = False
    client.post("/logout")

    single_step = client.post(
        "/login", data={"username": "erin", "password": "erinpass123"}
    )

    assert single_step.status_code == 302
    assert single_step.headers["Location"].endswith("/")
    assert client.get("/get_icons").status_code == 200

    # Password recovery works with a standalone backup code and invalidates other sessions.
    client.post("/logout")
    config.captcha_enabled = True
    config.recover_captcha_enabled = True
    cap = client.post("/captcha", json={"purpose": "recover"}).get_json()
    ans = read_captcha_answer(cap["captcha_key"])

    rec_resp = client.post(
        "/recover",
        data={
            "username": "erin",
            "otp_code": codes[0],
            "password": "erinnewpass456",
            "password_2": "erinnewpass456",
            "captcha_key": cap["captcha_key"],
            "solution": str(ans),
        },
    )

    assert rec_resp.status_code == 302
    assert rec_resp.headers["Location"].endswith("/login")
    assert other_client.get("/get_icons").status_code == 302

    with client.session_transaction() as sess:
        assert "otp_recover_skip" not in sess

    # Log in with the new password (still single-step) and confirm 1 code was consumed.
    config.captcha_enabled = False

    after_rec = client.post(
        "/login", data={"username": "erin", "password": "erinnewpass456"}
    )

    assert after_rec.status_code == 302
    assert after_rec.headers["Location"].endswith("/")

    assert (
        client.get("/otp/status").get_json()["backup_remaining"]
        == otp_procs.BACKUP_CODE_COUNT - 1
    )

    # Admin with standalone backup codes is still blocked from /recover.
    login_as(admin_client, admin)

    admin_codes = list(
        admin_client.post(
            "/otp/backup_codes", json={"current_password": "chiefpass123"}
        ).get_json()["backup_codes"]
    )

    admin_client.post("/logout")

    admin_rec = admin_client.post(
        "/recover",
        data={
            "username": "chief",
            "otp_code": admin_codes[0],
            "password": "hackedchief123",
            "password_2": "hackedchief123",
        },
    )

    assert admin_rec.status_code == 200
    assert b"Invalid username or backup code" in admin_rec.data

    # Enabling OTP preserves existing standalone backup codes instead of overwriting them.
    setup_data = client.post(
        "/otp/setup", json={"current_password": "erinnewpass456"}
    ).get_json()

    secret = str(setup_data["secret"])
    totp_code = pyotp.TOTP(secret).at((utils.now() // 30 - 1) * 30)
    confirm_resp = client.post("/otp/confirm", json={"code": totp_code})
    assert confirm_resp.status_code == 200
    confirm_data = confirm_resp.get_json()
    assert confirm_data["backup_codes"] == []
    assert confirm_data["backup_remaining"] == otp_procs.BACKUP_CODE_COUNT - 1

    # Preserved standalone backup code works as step-2 OTP fallback.
    client.post("/logout")

    step1 = client.post(
        "/login", data={"username": "erin", "password": "erinnewpass456"}
    )

    assert step1.status_code == 302
    assert "/login/otp" in step1.headers["Location"]
    step2 = client.post("/login/otp", data={"otp_code": codes[1]})
    assert step2.status_code == 302
    assert client.get("/get_icons").status_code == 200

    assert (
        client.get("/otp/status").get_json()["backup_remaining"]
        == otp_procs.BACKUP_CODE_COUNT - 2
    )

    # Disabling OTP keeps remaining backup codes; clearing then removes them completely.
    disable_resp = client.post(
        "/otp/disable", json={"current_password": "erinnewpass456"}
    )

    assert disable_resp.status_code == 200

    assert (
        disable_resp.get_json()["backup_remaining"] == otp_procs.BACKUP_CODE_COUNT - 2
    )

    assert client.post("/otp/backup_codes/clear", json={}).status_code == 400

    clear_resp = client.post(
        "/otp/backup_codes/clear", json={"current_password": "erinnewpass456"}
    )

    assert clear_resp.status_code == 200
    assert clear_resp.get_json()["backup_remaining"] == 0
    assert client.get("/otp/status").get_json()["backup_remaining"] == 0

    # Cleared backup code can no longer recover the account.
    client.post("/logout")

    cleared_rec = client.post(
        "/recover",
        data={
            "username": "erin",
            "otp_code": codes[2],
            "password": "shouldfail123",
            "password_2": "shouldfail123",
        },
    )

    assert cleared_rec.status_code == 200
    assert b"Invalid username or backup code" in cleared_rec.data


def test_distributed_otp_brute_force_blocked_globally_per_user(
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Global per-user OTP cap blocks distributed guesses across distinct IPs and fresh challenges."""
    config.auth_fails_per_user = 2
    user = make_user("frank", "frankpass123")
    setup_client = app_module.app.test_client()
    login_as(setup_client, user)
    secret, _ = enable_otp_for_user(setup_client, "frankpass123")
    setup_client.post("/logout")

    # Exhaust the global per-user OTP budget (auth_fails_per_user * 2 = 4) using a new IP each time.
    for i in range(4):
        attacker = app_module.app.test_client()
        ip = f"198.51.100.{i + 1}"

        step1 = attacker.post(
            "/login",
            data={"username": "frank", "password": "frankpass123"},
            environ_base={"REMOTE_ADDR": ip},
        )

        assert step1.status_code == 302
        assert "/login/otp" in step1.headers["Location"]

        bad = attacker.post(
            "/login/otp",
            data={"otp_code": "000000"},
            environ_base={"REMOTE_ADDR": ip},
        )

        assert bad.status_code == 200
        assert b"Invalid authentication code" in bad.data

    # A 5th distinct IP with a fresh challenge is blocked even with a valid code.
    blocked_client = app_module.app.test_client()

    blocked_step1 = blocked_client.post(
        "/login",
        data={"username": "frank", "password": "frankpass123"},
        environ_base={"REMOTE_ADDR": "198.51.100.99"},
    )

    assert blocked_step1.status_code == 302
    live_code = pyotp.TOTP(secret).now()

    blocked_step2 = blocked_client.post(
        "/login/otp",
        data={"otp_code": live_code},
        environ_base={"REMOTE_ADDR": "198.51.100.99"},
    )

    assert blocked_step2.status_code == 200
    assert b"Too many failed attempts" in blocked_step2.data
    assert blocked_client.get("/get_icons").status_code == 302


def test_otp_enable_and_disable_invalidate_sibling_sessions(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Enabling or disabling OTP logs out other sessions while keeping the active one."""
    user = make_user("erin", "erinpass123")
    client_a = client
    client_b = app_module.app.test_client()
    login_as(client_a, user)
    login_as(client_b, user)
    enable_otp_for_user(client_a, "erinpass123")

    # Active session keeps working; sibling session is logged out.
    assert client_a.get("/otp/status").status_code == 200
    assert client_b.get("/otp/status").status_code == 302

    # Disabling OTP rotates the token again.
    enabled_user = user_procs.get_user(user.id)
    assert enabled_user is not None
    login_as(client_b, enabled_user)
    disable_resp = client_a.post(
        "/otp/disable", json={"current_password": "erinpass123"}
    )

    assert disable_resp.status_code == 200
    assert client_a.get("/otp/status").status_code == 200
    assert client_b.get("/otp/status").status_code == 302
