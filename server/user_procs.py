from __future__ import annotations

# Standard
import hmac
import hashlib
import sqlite3
from dataclasses import dataclass, field
from functools import cache
from typing import Any

# Libraries
from flask import Request, request, has_request_context
from limits import RateLimitItemPerMinute
from limits.storage import storage_from_string
from limits.strategies import FixedWindowRateLimiter
from werkzeug.security import generate_password_hash as hashpass
from werkzeug.security import check_password_hash as checkpass

# Modules
import utils
from config import config
import database
from database import User as DbUser


@dataclass
class User:
    id: int
    username: str
    password: str
    admin: bool
    name: str
    rpm: int
    max_size: int
    rpm_fill: int
    max_size_fill: int
    reader: bool
    mark: str
    register_date: int
    register_date_str: str
    last_date: int
    last_date_str: str
    admin_str: str
    reader_str: str
    lister: bool
    lister_str: str
    poster: bool
    reacter: bool
    mage: bool
    apiuser: bool
    otp_secret: str = field(repr=False)
    otp_backup_codes: str = field(repr=False)
    otp_enabled: bool
    poster_str: str
    reacter_str: str
    mage_str: str
    apiuser_str: str
    otp_str: str
    num_posts: int
    num_reactions: int
    regdate_ago: str
    lastdate_ago: str


user_types = {
    "id": "int",
    "username": "string",
    "password": "string",
    "admin": "bool",
    "name": "string",
    "rpm": "int",
    "max_size": "int",
    "reader": "bool",
    "mark": "string",
    "register_date": "int",
    "last_date": "int",
    "lister": "bool",
    "posts": "int",
    "reactions": "int",
    "poster": "bool",
    "reacter": "bool",
    "mage": "bool",
    "apiuser": "bool",
    "otp": "bool",
}

USER_SORT_FIELDS = {
    "id",
    "username",
    "name",
    "rpm",
    "rpm_fill",
    "max_size",
    "max_size_fill",
    "admin",
    "poster",
    "reacter",
    "lister",
    "reader",
    "mage",
    "apiuser",
    "otp",
    "mark",
    "num_posts",
    "num_reactions",
    "register_date",
    "last_date",
}

# Precomputed once so check_auth() can run constant-cost password verification
# even when a username does not exist (mitigates timing username enumeration).
DUMMY_PASSWORD_HASH = hashpass("dummy-password-for-timing")

DECR_IF_POSITIVE_LUA = """
local cur = tonumber(redis.call("get", KEYS[1]) or "0")

if cur > 0 then
    return redis.call("decr", KEYS[1])
end

return 0
"""


def session_token(user: User, secret: str) -> str:
    """Derive a session token bound to the user's password hash."""
    msg = f"{user.id}:{user.password}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def parse_user_ids(ids: Any) -> list[int] | None:
    if (not isinstance(ids, list)) or (not ids):
        return None

    clean: list[int] = []
    seen: set[int] = set()

    for raw_id in ids:
        if isinstance(raw_id, bool):
            return None

        try:
            uid = int(raw_id)
        except (TypeError, ValueError):
            return None

        if (uid <= 0) or (uid > utils.SQLITE_MAX_INT):
            return None

        if uid not in seen:
            seen.add(uid)
            clean.append(uid)

    return clean


def parse_bool(value: Any) -> tuple[bool, bool]:
    if isinstance(value, bool):
        return True, value

    if isinstance(value, int):
        if value in (0, 1):
            return True, bool(value)

        return False, False

    if isinstance(value, str):
        low = value.strip().lower()

        if low in ("1", "true", "yes", "on"):
            return True, True

        if low in ("0", "false", "no", "off"):
            return True, False

    return False, False


def make_user(user: DbUser, now: int) -> User:
    reg_date_str = utils.nice_date(user.register_date)
    last_date_str = utils.nice_date(user.last_date)
    admin_str = "Yes" if user.admin else "No"
    reader_str = "Yes" if user.reader else "No"
    rpm_fill = user.rpm or config.requests_per_minute
    max_size_fill = user.max_size or config.max_size_user
    lister_str = "Yes" if user.lister else "No"
    poster_str = "Yes" if user.poster else "No"
    reacter_str = "Yes" if user.reacter else "No"
    mage_str = "Yes" if user.mage else "No"
    apiuser_str = "Yes" if user.apiuser else "No"
    otp_enabled = bool(user.otp_secret)
    otp_str = "Yes" if otp_enabled else "No"
    num_posts = user.num_posts if user.num_posts else 0
    num_reactions = user.num_reactions if user.num_reactions else 0
    regdate_ago = utils.time_ago(user.register_date, now)
    lastdate_ago = utils.time_ago(user.last_date, now)
    name = user.name or "Anon"

    return User(
        user.id,
        user.username,
        user.password,
        user.admin,
        name,
        user.rpm,
        user.max_size,
        rpm_fill,
        max_size_fill,
        user.reader,
        user.mark,
        user.register_date,
        reg_date_str,
        user.last_date,
        last_date_str,
        admin_str,
        reader_str,
        user.lister,
        lister_str,
        user.poster,
        user.reacter,
        user.mage,
        user.apiuser,
        user.otp_secret,
        user.otp_backup_codes,
        otp_enabled,
        poster_str,
        reacter_str,
        mage_str,
        apiuser_str,
        otp_str,
        num_posts,
        num_reactions,
        regdate_ago,
        lastdate_ago,
    )


def get_userlist(user_id: int | None = None) -> list[User]:
    now = utils.now()
    users = database.get_users(user_id=user_id, include_counts=True)
    return [make_user(user, now) for user in users]


def valid_user_sort(sort: str) -> str:
    parts = sort.split("_") if isinstance(sort, str) else []

    if len(parts) >= 2:
        key = "_".join(parts[:-1])
        order = parts[-1]

        if (key in USER_SORT_FIELDS) and (order in ("asc", "desc")):
            return sort

    return "register_date_asc"


# SQL expressions normalize legacy empty strings / NULLs and resolve effective
# default values (e.g. rpm_fill, max_size_fill, "Anon") so SQL sorting matches
# what the users table displays.
USER_SQL_SORT_COLS = {
    "id": "id",
    "username": "coalesce(username, '') collate nocase",
    "name": "case when name is not null and name != '' then name else 'Anon' end collate nocase",
    "rpm": "case when cast(rpm as integer) > 0 then cast(rpm as integer) else ? end",
    "rpm_fill": "case when cast(rpm as integer) > 0 then cast(rpm as integer) else ? end",
    "max_size": "case when cast(max_size as integer) > 0 then cast(max_size as integer) else ? end",
    "max_size_fill": "case when cast(max_size as integer) > 0 then cast(max_size as integer) else ? end",
    "admin": "case when cast(admin as integer) != 0 then 1 else 0 end",
    "poster": "case when cast(poster as integer) != 0 then 1 else 0 end",
    "reacter": "case when cast(reacter as integer) != 0 then 1 else 0 end",
    "lister": "case when cast(lister as integer) != 0 then 1 else 0 end",
    "reader": "case when cast(reader as integer) != 0 then 1 else 0 end",
    "mage": "case when cast(mage as integer) != 0 then 1 else 0 end",
    "apiuser": "case when cast(apiuser as integer) != 0 then 1 else 0 end",
    "otp": "case when otp_secret is not null and otp_secret != '' then 1 else 0 end",
    "mark": "coalesce(mark, '') collate nocase",
    "register_date": "cast(register_date as integer)",
    "last_date": "cast(last_date as integer)",
}

USER_PY_SORT_MAP = {
    "rpm": "rpm_fill",
    "max_size": "max_size_fill",
    "otp": "otp_enabled",
}


def user_sql_sort_params(sort_key: str) -> list[Any]:
    """Return bound SQL parameters needed by effective-value ORDER BY expressions."""

    if sort_key in ("rpm", "rpm_fill"):
        return [config.requests_per_minute]

    if sort_key in ("max_size", "max_size_fill"):
        return [config.max_size_user]

    return []


def get_users(
    page: int = 1,
    page_size: str = "default",
    query: str = "",
    sort: str = "register_date_asc",
    admin: bool = False,
    user_id: int | None = None,
    random: bool = False,
) -> tuple[list[User], str, bool]:
    page = max(1, page)
    psize, _, _, _ = utils.resolve_page_size(page_size, admin=True)
    query = utils.decode(query)
    query = utils.clean_query(query)
    safe_sort = valid_user_sort(sort)
    parts = safe_sort.split("_")
    sort_key = "_".join(parts[:-1])
    sort_order = parts[-1]
    sort_desc = (sort_key in {"register_date", "last_date"}) ^ (sort_order == "desc")

    if (not query) and (not random) and (sort_key in USER_SQL_SORT_COLS):
        offset = (page - 1) * psize

        db_users, total_count = database.get_users_page(
            limit=psize,
            offset=offset,
            sort_col=USER_SQL_SORT_COLS[sort_key],
            descending=sort_desc,
            user_id=user_id,
            sort_params=user_sql_sort_params(sort_key),
        )

        now = utils.now()
        page_users = [make_user(u, now) for u in db_users]
        has_next_page = (offset + psize) < total_count
        return page_users, f"{total_count}", has_next_page

    users = []

    for user in get_userlist(user_id):
        props = [
            "username",
            "name",
            "max_size_fill",
            "register_date_str",
            "last_date_str",
            "regdate_ago",
            "lastdate_ago",
            "admin_str",
            "reacter_str",
            "mark",
            "rpm",
            "reader_str",
            "apiuser_str",
            "otp_str",
            "num_posts",
            "num_reactions",
        ]

        if not utils.do_query(user, query, props):
            continue

        users.append(user)

    total_str = f"{len(users)}"

    if random:
        utils.shuffle(users)
    else:
        utils.do_sort(
            users,
            safe_sort,
            ["register_date", "last_date"],
            key_map=USER_PY_SORT_MAP,
        )

    start_index = (page - 1) * psize
    end_index = start_index + psize
    has_next_page = end_index < len(users)
    users = users[start_index:end_index]
    return users, total_str, has_next_page


def get_user(user_id: int | None = None, username: str | None = None) -> User | None:
    if (not user_id) and (not username):
        return None

    users = database.get_users(user_id=user_id, username=username)
    user = users[0] if users else None

    if not user:
        return None

    return make_user(user, utils.now())


def check_value(user: User | None, what: str, value: Any) -> tuple[bool, Any]:
    vtype = user_types.get(what, None)

    if not vtype:
        return False, None

    if what == "username":
        if not isinstance(value, str):
            return False, None

        value = value.strip()

        if not value:
            return False, None

        if not (value.isascii() and value.isalnum()):
            return False, None

        if len(value) > config.max_user_username_length:
            return False, None
    elif what == "password":
        if value:
            if not isinstance(value, str):
                return False, None

            if (len(value) < config.min_user_password_length) or (
                len(value) > config.max_user_password_length
            ):
                return False, None

            value = hashpass(value)
        elif user and user.password:
            value = user.password
        else:
            return False, None
    elif what == "name":
        if value is None:
            value = ""
        elif not isinstance(value, str):
            return False, None

        value = value.strip()

        if not value:
            if user and user.name:
                value = user.name

        if value:
            value = utils.single_line(value)

            if len(value) > config.max_user_name_length:
                return False, None
    elif what == "mark":
        if value is None:
            value = ""
        elif not isinstance(value, str):
            return False, None

        value = value.strip()

        if not value:
            if user and user.mark:
                value = user.mark

        if value:
            if not value.isalnum():
                return False, None

            if len(value) > config.max_mark_length:
                return False, None
    elif vtype == "int":
        if (value is None) or (value == ""):
            value = 0
        elif isinstance(value, bool):
            return False, None
        else:
            try:
                value = min(9_000_000, max(0, int(value)))
            except (TypeError, ValueError):
                value = 0
    elif vtype == "string":
        if value is None:
            value = ""
        elif not isinstance(value, str):
            return False, None
        else:
            value = "".join(
                [
                    c
                    for c in value
                    if c.isalnum() or c in [" ", "_", ".", ",", "-", "!", "?"]
                ]
            )

            value = utils.single_line(value)
            value = str(value)[:200]
    elif vtype == "bool":
        ok_bool, parsed_bool = parse_bool(value)

        if not ok_bool:
            return False, None

        value = parsed_bool

    return True, value


def edit_user(
    mode: str, request: Request, admin: User, user_id: int | None = None
) -> tuple[bool, str, int | None]:
    def error(msg: str) -> tuple[bool, str, None]:
        return False, msg, None

    if not request:
        return error("No Request")

    if (not admin) or (not admin.admin):
        return error("Forbidden")

    user = None

    if mode == "edit":
        user = get_user(user_id)

        if not user:
            return error("User not found")

    args: dict[str, Any] = {}
    args["username"] = request.form.get("username", "")
    args["password"] = request.form.get("password", "")
    args["name"] = request.form.get("name", "")
    args["rpm"] = request.form.get("rpm", "0")
    args["max_size"] = request.form.get("max_size", "0")
    args["mark"] = request.form.get("mark", "")

    if request.form.get("reader") is None:
        args["reader"] = False
    else:
        args["reader"] = True

    if request.form.get("admin") is None:
        args["admin"] = False
    else:
        args["admin"] = True

    if request.form.get("lister") is None:
        args["lister"] = False
    else:
        args["lister"] = True

    if request.form.get("poster") is None:
        args["poster"] = False
    else:
        args["poster"] = True

    if request.form.get("reacter") is None:
        args["reacter"] = False
    else:
        args["reacter"] = True

    if request.form.get("mage") is None:
        args["mage"] = False
    else:
        args["mage"] = True

    if request.form.get("apiuser") is None:
        args["apiuser"] = False
    else:
        args["apiuser"] = True

    n_args = {}

    for key in args:
        ok, value = check_value(user, key, args[key])

        if not ok:
            return error(f"Invalid Value '{key}'")

        n_args[key] = value

    if user and (user.id == admin.id):
        n_args["admin"] = True

    required = ["username", "password"]

    if not all(n_args.get(key) for key in required):
        return error("Missing Required")

    if mode == "add":
        if database.username_exists(n_args["username"]):
            return error("Username already exists")
    elif mode == "edit":
        if not user:
            return error("User not found")

        if (
            n_args["username"].lower() != user.username.lower()
        ) and database.username_exists(n_args["username"]):
            return error("Username already exists")

    try:
        user_id = database.add_user(
            mode,
            n_args["username"],
            n_args["password"],
            n_args["admin"],
            n_args["name"],
            n_args["rpm"],
            n_args["max_size"],
            n_args["reader"],
            n_args["mark"],
            n_args["lister"],
            n_args["poster"],
            n_args["reacter"],
            n_args["mage"],
            n_args["apiuser"],
            user_id=user_id,
        )
    except sqlite3.IntegrityError:
        return error("Username already exists")

    # Admins can disable OTP on an existing user by unchecking the OTP checkbox.
    if (
        (mode == "edit")
        and user
        and user.otp_enabled
        and (request.form.get("otp") is None)
    ):
        database.clear_user_otp([user.id])

    utils.bump_cache_epoch()
    return True, "Ok", user_id


@cache
def get_auth_limiter() -> FixedWindowRateLimiter:
    storage = storage_from_string(f"redis://localhost:{config.redis_port}")
    return FixedWindowRateLimiter(storage)


def auth_limits(username: str) -> list[tuple[RateLimitItemPerMinute, str]]:
    window = max(1, config.auth_fail_window)
    ip = (request.remote_addr or "unknown") if has_request_context() else "local"

    return [
        # SECURITY: Scope per-user throttling to (ip, username) so an external
        # attacker cannot globally lock out legitimate users from other IPs.
        (
            RateLimitItemPerMinute(config.auth_fails_per_user, window),
            f"authfail:user:{ip}:{username.lower()}",
        ),
        (
            RateLimitItemPerMinute(config.auth_fails_per_ip, window),
            f"authfail:ip:{ip}",
        ),
    ]


def decr_limit(
    limiter: FixedWindowRateLimiter, item: RateLimitItemPerMinute, key: str
) -> None:
    storage: Any = limiter.storage
    full_key = storage.prefixed_key(item.key_for(key))
    storage.get_connection().eval(DECR_IF_POSITIVE_LUA, 1, full_key)


def auth_blocked(username: str) -> bool:
    """True if this (IP, username) or client IP has too many failed logins."""

    try:
        limiter = get_auth_limiter()
        return any(not limiter.test(item, key) for item, key in auth_limits(username))
    except Exception as e:
        # Fail closed: if redis is down, don't allow unlimited guessing
        utils.error(e)
        return True


def consume_auth_attempt(username: str) -> bool:
    """Atomically reserve an auth attempt slot before password hashing."""

    try:
        limiter = get_auth_limiter()
        user_limit, ip_limit = auth_limits(username)
        user_item, user_key = user_limit
        ip_item, ip_key = ip_limit

        if (not limiter.test(user_item, user_key)) or (
            not limiter.test(ip_item, ip_key)
        ):
            return False

        if not limiter.hit(user_item, user_key):
            return False

        if not limiter.hit(ip_item, ip_key):
            decr_limit(limiter, user_item, user_key)
            return False

        return True
    except Exception as e:
        # Fail closed: if redis is down, don't allow unlimited guessing
        utils.error(e)
        return False


def refund_auth_attempt(username: str) -> None:
    """Clear (IP, username) failures and refund this attempt's IP slot on success."""

    try:
        limiter = get_auth_limiter()
        user_limit, ip_limit = auth_limits(username)
        user_item, user_key = user_limit
        ip_item, ip_key = ip_limit
        limiter.clear(user_item, user_key)
        decr_limit(limiter, ip_item, ip_key)
    except Exception as e:
        utils.error(e)


def otp_user_limit(user_id: int) -> tuple[RateLimitItemPerMinute, str]:
    """Return the global per-user OTP failure limit independent of client IP."""
    window = max(1, config.auth_fail_window)
    max_attempts = max(1, config.auth_fails_per_user * 2)

    return (
        RateLimitItemPerMinute(max_attempts, window),
        f"otpfail:user:{user_id}",
    )


def consume_otp_attempt(user_id: int, username: str) -> bool:
    """Reserve both per-IP auth slots and a global per-user OTP attempt slot."""

    if not consume_auth_attempt(username):
        return False

    try:
        limiter = get_auth_limiter()
        otp_item, otp_key = otp_user_limit(user_id)

        if (not limiter.test(otp_item, otp_key)) or (
            not limiter.hit(otp_item, otp_key)
        ):
            # Refund the per-IP slots reserved above when the global OTP cap blocks.
            user_limit, ip_limit = auth_limits(username)
            decr_limit(limiter, user_limit[0], user_limit[1])
            decr_limit(limiter, ip_limit[0], ip_limit[1])
            return False

        return True
    except Exception as e:
        # Fail closed: if redis is down, don't allow unlimited OTP guessing.
        utils.error(e)
        return False


def refund_otp_attempt(user_id: int, username: str) -> None:
    """Clear per-user and per-IP OTP/auth failure counters after a valid code."""
    refund_auth_attempt(username)

    try:
        limiter = get_auth_limiter()
        otp_item, otp_key = otp_user_limit(user_id)
        limiter.clear(otp_item, otp_key)
    except Exception as e:
        utils.error(e)


def register_auth_fail(username: str) -> None:
    try:
        limiter = get_auth_limiter()

        for item, key in auth_limits(username):
            limiter.hit(item, key)
    except Exception as e:
        utils.error(e)


def check_auth_status(username: str, password: str) -> tuple[User | None, bool]:
    # SECURITY: Consume attempt atomically before slow password hashing
    # to prevent concurrent TOCTOU brute-force bursts.
    if not consume_auth_attempt(username):
        return None, True

    user = get_user(username=username)

    if user and (user.username == username):
        if checkpass(user.password, password):
            refund_auth_attempt(username)
            return user, False
    else:
        # SECURITY: Equalize timing when username does not exist
        checkpass(DUMMY_PASSWORD_HASH, password)

    return None, False


def check_auth(username: str, password: str) -> User | None:
    user, _ = check_auth_status(username, password)
    return user


def verify_user_password(user: User, password: str) -> bool:
    if not consume_auth_attempt(user.username):
        return False

    if checkpass(user.password, password):
        refund_auth_attempt(user.username)
        return True

    return False


def delete_users(ids: list[int], admin: User) -> tuple[str, int]:
    if (not admin) or (not admin.admin):
        return utils.bad("Forbidden")

    clean_ids = parse_user_ids(ids)

    if not clean_ids:
        return utils.bad("User ids were not provided")

    if admin.id in clean_ids:
        return utils.bad("You can't delete yourself")

    files = database.delete_users_and_get_post_files(clean_ids)
    cleanup_post_files(files)
    utils.bump_cache_epoch()
    return utils.ok("User deleted successfully")


def delete_user(user_id: int, admin: User) -> tuple[str, int]:
    if (not admin) or (not admin.admin):
        return utils.bad("Forbidden")

    clean_ids = parse_user_ids([user_id])

    if not clean_ids:
        return utils.bad("User id was not provided")

    uid = clean_ids[0]

    if uid == admin.id:
        return utils.bad("You can't delete yourself")

    do_delete_user(uid)
    return utils.ok("User deleted successfully")


def cleanup_post_files(files: list[tuple[str, str]]) -> None:
    if not files:
        return

    import post_procs

    for name, ext in files:
        full_name = f"{name}.{ext}" if ext else name
        post_procs.try_delete_file(full_name)
        post_procs.delete_sample(name, invalidate_cache=False)

    post_procs.invalidate_storage_cache()


def do_delete_user(user_id: int) -> None:
    if not user_id:
        return

    files = database.delete_users_and_get_post_files([user_id])
    cleanup_post_files(files)
    utils.bump_cache_epoch()


def delete_normal_users(admin: User) -> tuple[str, int]:
    if (not admin) or (not admin.admin):
        return utils.bad("Forbidden")

    files = database.delete_normal_users_and_get_post_files()
    cleanup_post_files(files)
    utils.bump_cache_epoch()
    return utils.ok("Normal users deleted")


def check_user_limit(user: User) -> tuple[bool, str]:
    # SECURITY: Enforce upload RPM in Redis using the user's current limit so
    # changes take effect immediately across all workers without memory leaks.
    rpm = max(1, user.rpm or config.requests_per_minute)
    item = RateLimitItemPerMinute(rpm, 1)
    key = f"upload:user:{user.id}"

    try:
        limiter = get_auth_limiter()

        if not limiter.hit(item, key):
            return False, "Rate limit exceeded"
    except Exception as e:
        utils.error(e)
        return False, "Rate limit exceeded"

    return True, "ok"


def check_user_max(user: User, size: int) -> bool:
    if size < 0:
        return False

    limit_mb = user.max_size if user.max_size > 0 else config.max_size_user
    return size <= (limit_mb * 1_000_000)


def mod_user(
    ids: list[int],
    what: str,
    value: Any,
    vtype: str,
    user: User,
    current_password: str = "",
) -> tuple[str, int]:
    if (not what) or (not isinstance(what, str)):
        return utils.bad("No field provided")

    clean_ids = parse_user_ids(ids)

    if not clean_ids:
        return utils.bad("Invalid user ids")

    expected_type = user_types.get(what)

    if what == "otp":
        if not user.admin:
            return utils.bad("Forbidden")

        ok_bool, parsed_bool = parse_bool(value)

        if not ok_bool:
            return utils.bad("Invalid value")

        if parsed_bool:
            return utils.bad("OTP can only be disabled here")

        database.clear_user_otp(clean_ids)

        if user.id in clean_ids:
            user.otp_secret = ""
            user.otp_enabled = False
            user.otp_str = "No"

        return utils.ok()

    if (not expected_type) or (what not in database.MOD_USER_COLUMNS):
        return utils.bad("Invalid field")

    if not user.admin:
        if (len(clean_ids) != 1) or (clean_ids[0] != user.id):
            return utils.bad("Forbidden")

        # SECURITY: Non-admins may only edit allowed profile fields on themselves.
        if what == "name":
            if not config.allow_name_edit:
                return utils.bad("Forbidden")
        elif what == "password":
            if not config.allow_password_edit:
                return utils.bad("Forbidden")

            if (not isinstance(current_password, str)) or (not current_password):
                return utils.bad("Current password required")

            if not verify_user_password(user, current_password):
                return utils.bad("Invalid current password")
        else:
            return utils.bad("Forbidden")
    elif (what == "password") and current_password and (clean_ids == [user.id]):
        if not verify_user_password(user, current_password):
            return utils.bad("Invalid current password")

    new_value: Any = None

    # SECURITY: Derive expected type from user_types rather than trusting client vtype.
    if expected_type == "int":
        if isinstance(value, bool):
            return utils.bad("Invalid value")

        try:
            new_value = max(0, int(value))
        except (TypeError, ValueError):
            return utils.bad("Invalid value")
    elif expected_type == "string":
        if not isinstance(value, str):
            return utils.bad("Invalid value")

        new_value = value
    elif expected_type == "bool":
        ok_bool, parsed_bool = parse_bool(value)

        if not ok_bool:
            return utils.bad("Invalid value")

        new_value = parsed_bool

    if new_value is None:
        return utils.bad("Invalid value")

    if user.admin and (what == "admin"):
        clean_ids = [uid for uid in clean_ids if uid != user.id]

        if not clean_ids:
            return utils.bad("You can't change your own admin status")

    if what in ("username", "password"):
        if len(clean_ids) != 1:
            return utils.bad("Only one user can be changed at a time")

    ok, checked_value = check_value(None, what, new_value)

    if not ok:
        return utils.bad("Invalid value")

    if what == "username":
        target = get_user(clean_ids[0])

        if (
            (not target) or (checked_value.lower() != target.username.lower())
        ) and database.username_exists(checked_value):
            return utils.bad("Username already exists")

    try:
        database.mod_user(clean_ids, what, checked_value)
    except sqlite3.IntegrityError:
        return utils.bad("Username already exists")

    if user.id in clean_ids:
        setattr(user, what, checked_value)

    if what in ("username", "name", "lister"):
        utils.bump_cache_epoch()

    return utils.ok()


def login(request: Request) -> tuple[bool, str, User | None]:
    if not request:
        return False, "No Request", None

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if (not username) or (not password):
        return False, "Missing details", None

    if auth_blocked(username):
        return False, "Too many failed attempts, try again later", None

    # SECURITY: Verify captcha before check_auth() so bots cannot trigger
    # password hashing or brute-force attempts without solving it, and a
    # mistyped captcha does not burn a legitimate user's auth-failure quota.
    ok_captcha, captcha_msg = utils.verify_captcha(request, "login")

    if not ok_captcha:
        return False, captcha_msg, None

    user = check_auth(username, password)

    if not user:
        return False, "Invalid username or password", None

    return True, "User logged in successfully", user


def register(request: Request) -> tuple[bool, str, User | None]:
    if not request:
        return False, "No Request", None

    # Required
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    password_2 = request.form.get("password_2", "")

    if (not username) or (not password) or (not password_2):
        return False, "Missing details", None

    if password != password_2:
        return False, "Passwords do not match", None

    # Code
    if config.register_code:
        code = request.form.get("code", "")

        if not hmac.compare_digest(
            code.encode("utf-8"), config.register_code.encode("utf-8")
        ):
            return False, "Invalid code", None

    # Captcha
    ok_captcha, captcha_msg = utils.verify_captcha(request, "register")

    if not ok_captcha:
        return False, captcha_msg, None

    # Username + Password
    ok, username = check_value(None, "username", username)

    if not ok:
        return False, "Invalid username", None

    ok, password = check_value(None, "password", password)

    if not ok:
        return False, "Invalid password", None

    if database.username_exists(username):
        return False, "User already exists", None

    # Name
    name = request.form.get("name", "").strip()

    if not name:
        name = username[0:12].strip()

    ok, name = check_value(None, "name", name)

    if not ok:
        return False, "Invalid name", None

    # Database
    try:
        user_id = database.add_user(
            "add",
            username=username,
            password=password,
            name=name,
            lister=config.default_lister,
            poster=config.default_poster,
            reacter=config.default_reacter,
            mage=config.default_mage,
            apiuser=config.default_apiuser,
        )
    except sqlite3.IntegrityError:
        return False, "User already exists", None

    user = get_user(user_id)

    # Return
    if not user:
        return False, "User not found", None

    return True, "User registered successfully", user
