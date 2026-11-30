from __future__ import annotations

# Standard
import json
from collections.abc import Callable
from typing import Any

# Libraries
import pytest
from flask.testing import FlaskClient

# Modules
import contact_procs
import database
import user_procs
import utils
from config import config


def read_captcha_answer(captcha_key: str) -> int:
    """Read the expected numeric answer for a generated captcha directly from FakeRedis."""
    raw = utils.redis_client.get(captcha_key)
    assert raw is not None
    data = json.loads(raw)
    return int(data["answer"])


def test_captcha_endpoint_gating_and_no_store_header(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Verify /captcha purpose validation, feature flag gating, Cache-Control, and disabled mode."""

    # Invalid purpose rejected.
    assert client.post("/captcha", json={"purpose": "unknown"}).status_code == 400

    # Upload purpose requires logged-in poster.
    assert client.post("/captcha", json={"purpose": "upload"}).status_code == 400
    non_poster = make_user("nopost", "pass12345", poster=False)
    login_as(client, non_poster)
    assert client.post("/captcha", json={"purpose": "upload"}).status_code == 400

    # Disabled feature flags block /captcha for that purpose.
    config.contact_enabled = False
    assert client.post("/captcha", json={"purpose": "contact"}).status_code == 400
    config.contact_enabled = True

    # When captcha is disabled, /captcha returns enabled=False with Cache-Control: no-store.
    config.captcha_enabled = False
    disabled_resp = client.post("/captcha", json={"purpose": "contact"})
    assert disabled_resp.status_code == 200
    assert disabled_resp.headers.get("Cache-Control") == "no-store"

    assert disabled_resp.get_json() == {
        "enabled": False,
        "captcha": "",
        "captcha_key": "",
    }

    # When enabled, /captcha generates a key + base64 PNG image with no-store header.
    config.captcha_enabled = True
    config.contact_captcha_enabled = True
    ok_resp = client.post("/captcha", json={"purpose": "contact"})
    assert ok_resp.status_code == 200
    assert ok_resp.headers.get("Cache-Control") == "no-store"
    payload = ok_resp.get_json()
    assert payload["enabled"] is True
    assert utils.valid_captcha_key(payload["captcha_key"])
    assert len(payload["captcha"]) > 50


def test_shape_captcha_generation_and_clamping() -> None:
    """Shape captcha returns valid PNGs for box/circle prompts and clamps extreme config values."""

    # Standard generation produces a PNG and a sum strictly within the target range.
    img, key = utils.get_captcha(items=3, purpose="login", digits=2, decoys=4)
    png_bytes = img.getvalue()
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    ans = read_captcha_answer(key)
    assert 30 <= ans <= 297

    # Zero decoys and out-of-range counts clamp cleanly without crashing.
    img_min, key_min = utils.get_captcha(items=0, purpose="upload", digits=0, decoys=-5)
    assert img_min.getvalue().startswith(b"\x89PNG\r\n\x1a\n")
    ans_min = read_captcha_answer(key_min)
    assert 2 <= ans_min <= 18

    # Wide 6-digit captchas stay within range and render valid PNGs.
    img_wide, key_wide = utils.get_captcha(items=2, purpose="register", digits=6, decoys=2)
    assert img_wide.getvalue().startswith(b"\x89PNG\r\n\x1a\n")
    ans_wide = read_captcha_answer(key_wide)
    assert 200_000 <= ans_wide <= 1_999_998

    # Both boxed and circled prompt modes render valid PNG streams directly.
    sample_tokens = [(4, "box"), (7, "box"), (3, "circle"), (9, "circle"), (5, "plain")]
    box_img = utils.render_captcha_image(sample_tokens, 1, "box")
    circle_img = utils.render_captcha_image(sample_tokens, 1, "circle")
    assert box_img.getvalue().startswith(b"\x89PNG\r\n\x1a\n")
    assert circle_img.getvalue().startswith(b"\x89PNG\r\n\x1a\n")


def test_captcha_enforces_single_use_purpose_binding_and_expiry(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
) -> None:
    """A captcha key works once for its own purpose, cannot cross purposes, and rejects expired keys."""
    config.captcha_enabled = True
    config.login_captcha_enabled = True
    config.register_captcha_enabled = True
    make_user("alice", "pass12345")

    # 1. Cross-purpose replay: puzzle minted for `login` must fail on `/register`.
    login_cap = client.post("/captcha", json={"purpose": "login"}).get_json()
    login_key = login_cap["captcha_key"]
    login_ans = read_captcha_answer(login_key)

    cross_reg = client.post(
        "/register",
        data={
            "username": "replayer",
            "password": "password123",
            "password_2": "password123",
            "captcha_key": login_key,
            "solution": str(login_ans),
        },
    )

    assert cross_reg.status_code == 200
    assert b"Invalid captcha" in cross_reg.data
    assert user_procs.get_user(username="replayer") is None

    # Key was atomically consumed by the failed replay, so even `/login` now rejects it.
    reuse_login = client.post(
        "/login",
        data={
            "username": "alice",
            "password": "pass12345",
            "captcha_key": login_key,
            "solution": str(login_ans),
        },
    )

    assert reuse_login.status_code == 200
    assert b"Invalid captcha" in reuse_login.data

    # 2. Valid single-use solve succeeds once, then fails on replay.
    fresh_cap = client.post("/captcha", json={"purpose": "login"}).get_json()
    fresh_key = fresh_cap["captcha_key"]
    fresh_ans = read_captcha_answer(fresh_key)
    client.set_cookie("welcomed", "1")

    first_login = client.post(
        "/login",
        data={
            "username": "alice",
            "password": "pass12345",
            "captcha_key": fresh_key,
            "solution": str(fresh_ans),
        },
    )

    assert first_login.status_code == 302
    client.get("/logout")

    replay_login = client.post(
        "/login",
        data={
            "username": "alice",
            "password": "pass12345",
            "captcha_key": fresh_key,
            "solution": str(fresh_ans),
        },
    )

    assert replay_login.status_code == 200
    assert b"Invalid captcha" in replay_login.data

    # 3. Expired captcha timestamp is rejected even if still in Redis.
    exp_cap = client.post("/captcha", json={"purpose": "login"}).get_json()
    exp_key = exp_cap["captcha_key"]
    exp_ans = read_captcha_answer(exp_key)
    stale_time = utils.now() - (config.max_captcha_time + 10)

    utils.redis_save(
        exp_key,
        {"answer": exp_ans, "time": stale_time, "purpose": "login"},
    )

    expired_login = client.post(
        "/login",
        data={
            "username": "alice",
            "password": "pass12345",
            "captcha_key": exp_key,
            "solution": str(exp_ans),
        },
    )

    assert expired_login.status_code == 200
    assert b"Captcha expired" in expired_login.data


def test_contact_form_validation_honeypot_dedupe_capacity_and_fail_closed(
    client: FlaskClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validate contact honeypot, control chars, length rules, duplicates, inbox cap, and Redis fail-closed."""

    # 1. Honeypot field filled by bot -> rejected without storing.
    bot_resp = client.post(
        "/contact",
        data={
            "website": "https://bot.example",
            "subject": "Hello there",
            "body": "This is a long enough message body.",
        },
    )

    assert bot_resp.status_code == 200
    assert b"Invalid request" in bot_resp.data
    assert database.get_message_count() == 0

    # 2. Disallowed control characters rejected.
    ctrl_resp = client.post(
        "/contact",
        data={
            "subject": "Hello\x00world",
            "body": "Valid body content for testing.",
        },
    )

    assert ctrl_resp.status_code == 200
    assert b"invalid characters" in ctrl_resp.data

    # 3. Subject too short and body too short rejected.
    short_subj = client.post(
        "/contact",
        data={"subject": "Hi", "body": "Valid body content for testing."},
    )

    assert b"at least 3 characters" in short_subj.data

    short_body = client.post(
        "/contact",
        data={"subject": "Valid Subject", "body": "short"},
    )

    assert b"at least 10 characters" in short_body.data

    # 4. Valid submission succeeds and redirects to /message.
    ok_resp = client.post(
        "/contact",
        data={
            "subject": "Bug Report",
            "contact": "user@example.com",
            "body": "Something broke on the upload screen.",
        },
    )

    assert ok_resp.status_code == 302
    assert "/message" in ok_resp.headers["Location"]
    assert database.get_message_count() == 1

    # 5. Identical resubmission within duplicate window is blocked.
    dup_resp = client.post(
        "/contact",
        data={
            "subject": "Bug Report",
            "contact": "user@example.com",
            "body": "Something broke on the upload screen.",
        },
    )

    assert dup_resp.status_code == 200
    assert b"already submitted recently" in dup_resp.data
    assert database.get_message_count() == 1

    # 6. inbox_max_messages cap rejects new messages when full.
    config.inbox_max_messages = 1

    full_resp = client.post(
        "/contact",
        data={
            "subject": "Another Topic",
            "body": "Different message body that exceeds minimum length.",
        },
    )

    assert full_resp.status_code == 200
    assert b"inbox is currently full" in full_resp.data
    config.inbox_max_messages = 100

    # 7. Fail-closed when the rate limiter backend raises (simulating Redis outage).
    def broken_limiter() -> Any:
        raise RuntimeError("redis down")

    monkeypatch.setattr(user_procs, "get_auth_limiter", broken_limiter)
    assert contact_procs.contact_rate_limited() is True

    outage_resp = client.post(
        "/contact",
        data={
            "subject": "Outage Check",
            "body": "Should fail closed when Redis is unreachable.",
        },
    )

    assert outage_resp.status_code == 200
    assert b"Too many messages sent" in outage_resp.data


def test_admin_inbox_filtering_read_status_and_deletion(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Admins can filter inbox by read status, toggle read/unread, and delete messages."""
    admin = make_user("admin", "pass12345", admin=True)

    m1_id, _ = database.add_message_checked(
        subject="First Ticket",
        contact="a@example.com",
        body="Body for the first ticket here.",
        username="",
        max_messages=100,
    )

    m2_id, _ = database.add_message_checked(
        subject="Second Ticket",
        contact="b@example.com",
        body="Body for the second ticket here.",
        username="bob",
        max_messages=100,
    )

    assert m1_id is not None
    assert m2_id is not None
    login_as(client, admin)

    # Mark first message as read.
    mark_resp = client.post("/inbox/read", json={"ids": [m1_id], "read": True})
    assert mark_resp.status_code == 200

    # Unread filter shows only Second Ticket; read filter shows only First Ticket.
    unread_html = client.get("/inbox?status=unread").get_data(as_text=True)
    assert "Second Ticket" in unread_html
    assert "First Ticket" not in unread_html
    read_html = client.get("/inbox?status=read").get_data(as_text=True)
    assert "First Ticket" in read_html
    assert "Second Ticket" not in read_html

    # Delete a single message, then delete all remaining messages.
    del_one = client.post("/delete_messages", json={"ids": [m1_id]})
    assert del_one.status_code == 200
    assert database.get_message_count() == 1
    del_all = client.post("/delete_all_messages")
    assert del_all.status_code == 200
    assert database.get_message_count() == 0
