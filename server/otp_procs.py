from __future__ import annotations

# Standard
import re
import hmac
import json
import time
import hashlib
import secrets
import contextlib
from typing import Any

# Libraries
import pyotp
import segno
from flask import Request
from werkzeug.security import generate_password_hash, check_password_hash

# Modules
import utils
import database
import user_procs
from config import config
from user_procs import User


OTP_SETUP_PREFIX = "otp_setup:"
OTP_LOGIN_PREFIX = "otp_login:"
OTP_USED_PREFIX = "otp_used:"
OTP_LOGIN_TOKEN_RE = re.compile(r"^[0-9a-f]{48}$")
OTP_SETUP_TTL = 600
OTP_LOGIN_TTL = 300
OTP_RECOVER_SKIP_TTL = 120
OTP_LOGIN_MAX_ATTEMPTS = 5
OTP_REPLAY_TTL = 90
BACKUP_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
BACKUP_CODE_COUNT = 8
BACKUP_CODE_LENGTH = 8
BACKUP_HASH_METHOD = "pbkdf2:sha256:100000"


def normalize_code(raw: str) -> str:
    """Strip whitespace and hyphens from an OTP or backup code and uppercase it."""
    return re.sub(r"[\s-]+", "", raw).upper()


def is_totp_code(code: str) -> bool:
    """Return True if the normalized code is a 6-digit numeric TOTP value."""
    return (len(code) == 6) and code.isascii() and code.isdigit()


def is_backup_code_format(code: str) -> bool:
    """Return True if the normalized code matches the backup code alphabet and length."""

    if len(code) != BACKUP_CODE_LENGTH:
        return False

    return all(ch in BACKUP_CODE_ALPHABET for ch in code)


def generate_backup_codes(
    count: int = BACKUP_CODE_COUNT,
) -> tuple[list[str], list[str]]:
    """Generate human-readable one-time backup codes along with their PBKDF2 hashes."""
    plain_codes: list[str] = []
    hashed_codes: list[str] = []
    seen: set[str] = set()

    while len(plain_codes) < count:
        raw = "".join(
            secrets.choice(BACKUP_CODE_ALPHABET) for _ in range(BACKUP_CODE_LENGTH)
        )

        if raw in seen:
            continue

        seen.add(raw)
        formatted = f"{raw[:4]}-{raw[4:]}"
        plain_codes.append(formatted)
        hashed_codes.append(generate_password_hash(raw, method=BACKUP_HASH_METHOD))

    return plain_codes, hashed_codes


def parse_backup_hashes(raw: str) -> list[str]:
    """Decode the stored JSON list of hashed backup codes safely."""

    if not raw:
        return []

    try:
        parsed = json.loads(raw)
    except Exception:
        return []

    if not isinstance(parsed, list):
        return []

    return [item for item in parsed if isinstance(item, str) and item]


def count_backup_codes(user: User) -> int:
    """Return how many unused backup codes remain for a user."""
    return len(parse_backup_hashes(user.otp_backup_codes))


def make_qr_data_uri(uri: str) -> str:
    """Render an otpauth provisioning URI as a high-contrast inline SVG data URI."""
    qr = segno.make(uri, error="m")

    return str(
        qr.svg_data_uri(
            scale=5,
            border=2,
            dark="#000000",
            light="#ffffff",
        )
    )


def claim_totp_step(user_id: int, secret: str, step: int) -> bool:
    """Atomically mark a (user_id, secret, time_step) tuple as used in Redis to prevent replays."""
    secret_tag = hashlib.sha256(secret.encode("utf-8")).hexdigest()[:16]
    key = f"{OTP_USED_PREFIX}{user_id}:{secret_tag}:{step}"

    try:
        # SECURITY: NX ensures a 6-digit TOTP code can only be accepted once
        # within its validity window (important since OTP can also reset passwords).
        # Scoping by a hash of the secret prevents a disabled secret's replay marker
        # from blocking a newly enrolled secret within the same 30s step.
        claimed = utils.redis_client.set(key, "1", ex=OTP_REPLAY_TTL, nx=True)
        return bool(claimed)
    except Exception as e:
        utils.error(e)
        return False


def verify_totp_code(
    user_id: int,
    secret: str,
    raw_code: str,
    check_replay: bool = True,
) -> bool:
    """Verify a 6-digit TOTP code within +/- 1 time step and optionally guard replays."""

    if not secret:
        return False

    code = normalize_code(raw_code)

    if not is_totp_code(code):
        return False

    totp = pyotp.TOTP(secret)
    current_step = int(time.time()) // 30

    for offset in (0, -1, 1):
        step = current_step + offset
        expected = totp.at(step * 30)

        if hmac.compare_digest(expected, code):
            return (not check_replay) or claim_totp_step(user_id, secret, step)

    return False


def verify_backup_code(user: User, raw_code: str) -> bool:
    """Verify and consume a one-time backup code for the given user."""
    code = normalize_code(raw_code)

    if not is_backup_code_format(code):
        return False

    hashes = parse_backup_hashes(user.otp_backup_codes)

    if not hashes:
        return False

    matched_idx = -1

    for idx, stored_hash in enumerate(hashes):
        if check_password_hash(stored_hash, code):
            matched_idx = idx
            break

    if matched_idx < 0:
        return False

    remaining = [h for idx, h in enumerate(hashes) if idx != matched_idx]
    remaining_json = json.dumps(remaining)

    # Compare-and-swap so two concurrent requests can't both spend the same code
    if not database.swap_user_backup_codes(
        user.id, user.otp_backup_codes, remaining_json
    ):
        return False

    user.otp_backup_codes = remaining_json
    return True


def verify_otp_or_backup(user: User, raw_code: str) -> tuple[bool, bool]:
    """Verify either a 6-digit TOTP code or a one-time backup code. Returns (ok, used_backup)."""

    if not user.otp_secret:
        return False, False

    code = normalize_code(raw_code)

    if is_totp_code(code):
        return verify_totp_code(user.id, user.otp_secret, code), False

    if is_backup_code_format(code):
        ok = verify_backup_code(user, code)
        return ok, ok

    return False, False


def start_setup(user: User) -> tuple[bool, str, dict[str, Any]]:
    """Generate a pending Base32 secret and QR data URI in Redis for OTP enrollment."""

    if user.otp_enabled:
        return False, "Two-factor authentication is already enabled", {}

    secret = pyotp.random_base32()
    issuer = (config.main_title or "Harambe").strip() or "Harambe"
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.username, issuer_name=issuer)
    qr = make_qr_data_uri(uri)

    try:
        utils.redis_save(
            f"{OTP_SETUP_PREFIX}{user.id}",
            {"secret": secret, "time": utils.now()},
            expire=OTP_SETUP_TTL,
        )
    except Exception as e:
        utils.error(e)
        return False, "Could not start OTP setup, please try again", {}

    return (
        True,
        "ok",
        {
            "secret": secret,
            "qr": qr,
            "issuer": issuer,
            "account": user.username,
        },
    )


def confirm_setup(user: User, raw_code: str) -> tuple[bool, str, list[str]]:
    """Verify the first TOTP code, persist the secret, and mint backup codes if none exist."""

    if user.otp_enabled:
        return False, "Two-factor authentication is already enabled", []

    if (not isinstance(raw_code, str)) or (not raw_code.strip()):
        return False, "Missing authentication code", []

    if not user_procs.consume_otp_attempt(user.id, user.username):
        return False, "Too many failed attempts, try again later", []

    key = f"{OTP_SETUP_PREFIX}{user.id}"

    try:
        pending = utils.redis_get(key, delete=False)
    except Exception as e:
        utils.error(e)
        return False, "Could not verify OTP setup, please try again", []

    secret = pending.get("secret", "") if isinstance(pending, dict) else ""
    started = pending.get("time", 0) if isinstance(pending, dict) else 0

    if (
        (not isinstance(secret, str))
        or (not secret)
        or (not isinstance(started, int))
        or ((utils.now() - started) > OTP_SETUP_TTL)
    ):
        with contextlib.suppress(Exception):
            utils.redis_delete(key)

        return False, "OTP setup expired, please start again", []

    if not verify_totp_code(user.id, secret, raw_code):
        return False, "Invalid authentication code", []

    existing_hashes = parse_backup_hashes(user.otp_backup_codes)

    # Preserve existing unused backup codes if the user already generated them standalone.
    if existing_hashes:
        plain_codes: list[str] = []
        hashed_json = user.otp_backup_codes
    else:
        plain_codes, hashed_codes = generate_backup_codes()
        hashed_json = json.dumps(hashed_codes)

    database.set_user_otp(user.id, secret, hashed_json)
    user.otp_secret = secret
    user.otp_backup_codes = hashed_json
    user.otp_enabled = True
    user.otp_str = "Yes"

    with contextlib.suppress(Exception):
        utils.redis_delete(key)

    user_procs.refund_otp_attempt(user.id, user.username)
    return True, "Two-factor authentication enabled", plain_codes


def regenerate_backup_codes(user: User) -> tuple[bool, str, list[str]]:
    """Generate or replace one-time backup codes for the user (works with or without OTP)."""
    had_codes = bool(parse_backup_hashes(user.otp_backup_codes))
    plain_codes, hashed_codes = generate_backup_codes()
    hashed_json = json.dumps(hashed_codes)
    database.update_user_backup_codes(user.id, hashed_json)
    user.otp_backup_codes = hashed_json
    msg = "Backup codes regenerated" if had_codes else "Backup codes generated"
    return True, msg, plain_codes


def clear_backup_codes(user: User) -> tuple[bool, str]:
    """Remove all backup codes for a user when two-factor authentication is not enabled."""

    if user.otp_enabled:
        return False, "Disable two-factor authentication before clearing backup codes"

    database.update_user_backup_codes(user.id, "")
    user.otp_backup_codes = ""
    return True, "Backup codes cleared"


def disable_otp(user: User) -> tuple[bool, str]:
    """Disable OTP for the logged-in user while keeping any existing backup codes."""
    database.clear_user_otp([user.id])

    with contextlib.suppress(Exception):
        utils.redis_delete(f"{OTP_SETUP_PREFIX}{user.id}")

    user.otp_secret = ""
    user.otp_enabled = False
    user.otp_str = "No"
    return True, "Two-factor authentication disabled"


def valid_login_token(token: Any) -> bool:
    """Return True if token matches the expected random hex format."""
    return isinstance(token, str) and bool(OTP_LOGIN_TOKEN_RE.fullmatch(token))


def auth_state_fingerprint(user: User) -> str:
    """Hash a user's current password hash and OTP secret to bind pending login challenges."""
    raw = f"{user.password}:{user.otp_secret}".encode()
    return hashlib.sha256(raw).hexdigest()


def create_login_challenge(user: User) -> str | None:
    """Store a short-lived step-2 login challenge in Redis and return its token."""
    token = secrets.token_hex(24)

    try:
        utils.redis_save(
            f"{OTP_LOGIN_PREFIX}{token}",
            {
                "user_id": user.id,
                "username": user.username,
                "state": auth_state_fingerprint(user),
                "attempts": 0,
                "time": utils.now(),
            },
            expire=OTP_LOGIN_TTL,
        )
    except Exception as e:
        utils.error(e)
        return None

    return token


def get_login_challenge(token: Any) -> dict[str, Any] | None:
    """Fetch an active step-2 login challenge from Redis, or None if missing/expired."""

    if not valid_login_token(token):
        return None

    key = f"{OTP_LOGIN_PREFIX}{token}"

    try:
        data = utils.redis_get(key, delete=False)
    except Exception as e:
        utils.error(e)
        return None

    if (not isinstance(data, dict)) or (not data):
        return None

    user_id = data.get("user_id")
    created = data.get("time")

    if (
        isinstance(user_id, bool)
        or (not isinstance(user_id, int))
        or isinstance(created, bool)
        or (not isinstance(created, int))
        or ((utils.now() - created) > OTP_LOGIN_TTL)
    ):
        clear_login_challenge(token)
        return None

    return data


def clear_login_challenge(token: Any) -> None:
    """Delete a step-2 login challenge from Redis if present."""

    if not valid_login_token(token):
        return

    with contextlib.suppress(Exception):
        utils.redis_delete(f"{OTP_LOGIN_PREFIX}{token}")


def verify_login_challenge(
    token: Any, raw_code: str
) -> tuple[bool, str, User | None, bool]:
    """Validate step-2 OTP/backup code against a pending login challenge.

    Returns (ok, message, user, challenge_ended).
    """
    challenge = get_login_challenge(token)

    if not challenge:
        return False, "Login session expired, please log in again", None, True

    user = user_procs.get_user(user_id=int(challenge["user_id"]))

    if (not user) or (not user.otp_enabled):
        clear_login_challenge(token)
        return False, "Login session expired, please log in again", None, True

    # SECURITY: Invalidate pending challenges if the user's password or OTP secret changed.
    expected_state = challenge.get("state", "")

    if (not isinstance(expected_state, str)) or (
        not hmac.compare_digest(expected_state, auth_state_fingerprint(user))
    ):
        clear_login_challenge(token)
        return False, "Login session expired, please log in again", None, True

    if (not isinstance(raw_code, str)) or (not raw_code.strip()):
        return False, "Missing authentication code", None, False

    if not user_procs.consume_otp_attempt(user.id, user.username):
        return False, "Too many failed attempts, try again later", None, False

    ok, _ = verify_otp_or_backup(user, raw_code)

    if ok:
        user_procs.refund_otp_attempt(user.id, user.username)
        clear_login_challenge(token)
        return True, "User logged in successfully", user, True

    attempts = int(challenge.get("attempts", 0)) + 1

    if attempts >= OTP_LOGIN_MAX_ATTEMPTS:
        clear_login_challenge(token)
        return False, "Too many invalid codes, please log in again", None, True

    challenge["attempts"] = attempts
    elapsed = max(0, utils.now() - int(challenge.get("time", 0)))
    remaining_ttl = max(1, OTP_LOGIN_TTL - elapsed)

    try:
        utils.redis_save(f"{OTP_LOGIN_PREFIX}{token}", challenge, expire=remaining_ttl)
    except Exception as e:
        utils.error(e)
        clear_login_challenge(token)
        return False, "Login session expired, please log in again", None, True

    return False, "Invalid authentication code", None, False


def recover_password(request: Request) -> tuple[bool, str, User | None]:
    """Reset a non-admin user's password after verifying captcha and a one-time backup code."""

    if not request:
        return False, "No Request", None

    username = request.form.get("username", "").strip()
    otp_code = request.form.get("otp_code", "").strip()
    password = request.form.get("password", "")
    password_2 = request.form.get("password_2", "")

    if (not username) or (not otp_code) or (not password) or (not password_2):
        return False, "Missing details", None

    if password != password_2:
        return False, "Passwords do not match", None

    ok_pw, hashed_pw = user_procs.check_value(None, "password", password)

    if not ok_pw:
        return False, "Invalid password", None

    if user_procs.auth_blocked(username):
        return False, "Too many failed attempts, try again later", None

    # SECURITY: Verify captcha before consuming auth attempts or checking backup codes
    # so automated guessing cannot probe codes without solving the puzzle.
    ok_captcha, captcha_msg = utils.verify_captcha(request, "recover")

    if not ok_captcha:
        return False, captcha_msg, None

    if not user_procs.consume_auth_attempt(username):
        return False, "Too many failed attempts, try again later", None

    user = user_procs.get_user(username=username)

    # SECURITY: Recovery is disabled for admins and requires a one-time backup code
    # (never a 6-digit TOTP code) to avoid degrading 2FA on a stolen authenticator app.
    # Backup codes work for recovery whether or not OTP is enabled.
    if user and (user.username == username) and (not user.admin):
        if verify_backup_code(user, otp_code):
            database.mod_user([user.id], "password", hashed_pw)
            user.password = hashed_pw
            user_procs.refund_auth_attempt(username)
            return True, "Password updated. Log in with your new password.", user

    # SECURITY: Generic error avoids revealing whether a username exists, is admin, or has codes.
    return False, "Invalid username or backup code", None
