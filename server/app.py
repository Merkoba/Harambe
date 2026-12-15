from __future__ import annotations

# Standard
import os
import re
import hmac
import time
import secrets
import contextlib
import urllib.parse
from pathlib import Path
from typing import Any
from functools import wraps
from datetime import timedelta
from collections.abc import Callable

# Libraries
from flask import Flask, render_template, request, send_file, jsonify, g
from flask import redirect, url_for, session, abort, make_response
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

# Modules
import utils
import base64
import upload_procs
import post_procs
import user_procs
import otp_procs
import react_procs
import contact_procs
import database
from config import config
from post_procs import Post
from user_procs import User
from react_procs import Reaction


# Possible exit here
database.check_db()

utils.start_view_flusher()
MAX_USED_IDS = 10
USED_IDS = "used_ids"
ICONS = utils.load_icons()
MEDIA_TYPES = tuple(database.POST_TYPES)
app = Flask(__name__)
app.url_map.strict_slashes = False

# SECURITY: Only trust X-Forwarded-For/Proto when explicitly behind a reverse proxy.
# Set proxy_count = 1 in config.toml when behind Apache/Nginx so rate limiting and
# login-failure throttling see the real client IP instead of 127.0.0.1. Leave
# x_host/x_prefix disabled so client-sent X-Forwarded-Prefix/Host cannot turn
# redirects or url_for() into open redirects.
if config.proxy_count > 0:
    app.wsgi_app = ProxyFix(  # type: ignore[method-assign]
        app.wsgi_app,
        x_for=config.proxy_count,
        x_proto=config.proxy_count,
        x_host=0,
        x_prefix=0,
    )


def get_secret_key() -> str:
    # SECURITY: The default key "fixthis" is public (it's in the source), which
    # lets anyone forge a session cookie like {"user_id": 1} and become admin.
    # If no real key is configured, generate one and persist it atomically so
    # multiple Gunicorn workers starting together agree on the same key.
    key = (config.app_key or "").strip()

    if key and (key != "fixthis"):
        return key

    path = utils.SERVER_DIR / ".secret_key"

    if path.exists():
        saved = path.read_text("utf-8").strip()

        if saved:
            return saved

    key = secrets.token_hex(32)
    tmp_path = path.with_name(f".secret_key.{os.getpid()}.{secrets.token_hex(6)}.tmp")

    try:
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)

        try:
            os.write(fd, key.encode("utf-8"))
        finally:
            os.close(fd)

        try:
            path.hardlink_to(tmp_path)
        except FileExistsError:
            saved = path.read_text("utf-8").strip()

            if saved:
                return saved
    except OSError:
        path.write_text(key, "utf-8")

        with contextlib.suppress(OSError):
            path.chmod(0o600)
    finally:
        with contextlib.suppress(OSError):
            tmp_path.unlink()

    return key


app.secret_key = get_secret_key()
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=config.session_days)

# SECURITY: Basic cookie hardening (Lax blocks cross-site POSTs = basic CSRF protection;
# set secure_cookies = true in config.toml when serving over HTTPS)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = bool(config.secure_cookies)

app.config["USE_X_SENDFILE"] = bool(config.use_x_sendfile)

# SECURITY: Flask only auto-escapes .html/.htm/.xml/.svg templates.
# All templates here are .jinja, so {{post.title}}, {{item.description}}, etc.
# were rendered raw -> stored XSS from any user-controlled text. Force autoescape.
app.jinja_env.autoescape = True


def harden_file_response(response: Any) -> Any:
    # SECURITY: User-uploaded files are served from the same origin as the app.
    # An uploaded .html/.svg would otherwise run JS with the victim's session
    # (e.g. an admin opening the link). "sandbox" gives the document an opaque
    # origin so scripts can't touch cookies or call the API; nosniff stops the
    # browser from guessing an HTML type for e.g. a .txt file.
    response.headers["Content-Security-Policy"] = "sandbox"
    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


def prepare_file_response(
    path: Path,
    *,
    download_name: str | None = None,
    max_age: int | None = None,
    harden: bool = True,
) -> Any:
    use_x_sendfile = bool(app.config["USE_X_SENDFILE"])

    # Apache's mod_xsendfile only intercepts 200 OK responses. With Flask's
    # default conditional=True, Range requests (e.g. video/audio) turn into
    # 206 Partial Content with an empty body and raw X-Sendfile header, which
    # mod_xsendfile skips. Also reset Content-Length to 0 on the upstream
    # proxy hop so mod_proxy_http doesn't wait for file bytes from Gunicorn;
    # mod_xsendfile sets the real Content-Length, ETag, 304, and 206 ranges.
    # Neither mod_xsendfile nor Apache's BYTERANGE filter adds Accept-Ranges,
    # and conditional=False skips Werkzeug's make_conditional() that normally
    # sets it, so advertise Accept-Ranges: bytes explicitly (required by
    # zip.js HttpReader and helpful for media seeking/resumable downloads).
    response = send_file(
        path.resolve(),
        download_name=download_name,
        max_age=max_age,
        conditional=not use_x_sendfile,
    )

    if use_x_sendfile and ("X-Sendfile" in response.headers):
        response.content_length = 0
        response.headers["Accept-Ranges"] = "bytes"

    if harden:
        return harden_file_response(response)

    return response


# SECURITY: Only enable cross-origin reads when cors_origins is explicitly
# configured in config.toml so LAN/private instances aren't readable by any site.
if config.cors_origins:
    CORS(app, origins=config.cors_origins)


def limit_used_ids(used_ids: list[int]) -> list[int]:
    return used_ids[-MAX_USED_IDS:]


def get_used_ids() -> list[int]:
    used_ids = session[USED_IDS] if USED_IDS in session else []
    return limit_used_ids(used_ids)


def add_used_id(post_id: int) -> None:
    used_ids = get_used_ids()
    used_ids.append(post_id)
    used_ids = limit_used_ids(used_ids)
    session[USED_IDS] = used_ids


def reset_used_ids(remainder: int = 0) -> None:
    if remainder:
        used_ids = get_used_ids()
        used_ids = used_ids[-remainder:]
    else:
        used_ids = []

    session[USED_IDS] = used_ids


def get_user_id() -> int | None:
    uid = session.get("user_id")

    if uid:
        return int(uid)

    return None


def get_user() -> User | None:
    if getattr(g, "current_user_loaded", False):
        cached: User | None = getattr(g, "current_user", None)
        return cached

    user_id = get_user_id()

    if not user_id:
        g.current_user_loaded = True
        g.current_user = None
        return None

    user = user_procs.get_user(user_id)

    if not user:
        g.current_user_loaded = True
        g.current_user = None
        return None

    # SECURITY: Reject sessions whose password-bound token no longer matches
    # (e.g. after a password change on another device or by an admin).
    token = session.get("pw_token")
    expected = user_procs.session_token(user, str(app.secret_key))

    if (not isinstance(token, str)) or (not hmac.compare_digest(token, expected)):
        session.clear()
        g.current_user_loaded = True
        g.current_user = None
        return None

    g.current_user_loaded = True
    g.current_user = user
    return user


def logged_in() -> bool:
    return bool(get_user_id())


def can_read(user: User | None = None) -> bool:
    if not user:
        user = get_user()

    if not user:
        return False

    return user.admin or user.reader


def list_visible(user: User | None = None) -> bool:
    return config.list_enabled and ((not config.list_private) or can_read(user))


def resolve_explore_user() -> tuple[bool, int | None]:
    user = get_user()
    raw_user_id = request.args.get("user_id", "").strip()

    if raw_user_id:
        try:
            target_id = int(raw_user_id)
        except ValueError:
            return False, None

        if (target_id <= 0) or (target_id > utils.SQLITE_MAX_INT) or (not user):
            return False, None

        if (user.id != target_id) and (not user.admin):
            return False, None

        return True, target_id

    if not list_visible(user):
        return False, None

    return True, None


def login_required(f: Any) -> Any:
    @wraps(f)
    def decorated_function(*args: Any, **kwargs: Any) -> Any:
        if not logged_in():
            return redirect(url_for("login"))

        user = get_user()

        if not user:
            return redirect(url_for("login"))

        return f(*args, **kwargs)

    return decorated_function


def admin_required(f: Any) -> Any:
    @wraps(f)
    def decorated_function(*args: Any, **kwargs: Any) -> Any:
        if not logged_in():
            return redirect(url_for("login"))

        user = get_user()

        if (not user) or (not user.admin):
            return redirect(url_for("login"))

        return f(*args, **kwargs)

    return decorated_function


def post_access_required(json_error: bool = False) -> Callable[[Any], Any]:
    def decorator(f: Any) -> Any:
        @wraps(f)
        def decorated_function(*args: Any, **kwargs: Any) -> Any:
            if (not config.public_posts) and (not get_user()):
                return error_json if json_error else over()

            return f(*args, **kwargs)

        return decorated_function

    return decorator


def payload_check(max_post: int = 2048, max_get: int = 2048) -> Callable[[Any], Any]:
    def decorator(f: Any) -> Any:
        @wraps(f)
        def decorated_function(*args: Any, **kwargs: Any) -> Any:
            if request.method == "POST":
                post_size = request.content_length or 0

                if post_size > max_post:
                    return "POST too big", 413

                # SECURITY: Chunked bodies carry no Content-Length, so the check
                # above sees 0 and Werkzeug would then read the whole stream into
                # memory (or spool multipart files to disk). Capping the stream
                # itself stops every read at max_post, so an oversized body is
                # truncated (invalid JSON) or rejected with a 413 while parsing.
                request.max_content_length = max_post
            elif request.method == "GET":
                get_size = len(request.url)

                if get_size > max_get:
                    return "GET too big", 414

            return f(*args, **kwargs)

        return decorated_function

    return decorator


def rate_limit(n: int) -> str:
    return f"{n} per minute"


def over() -> Any:
    return render_template("over.jinja")


def stay() -> tuple[str, int]:
    return "", 204


def fill_session(user: User) -> None:
    # SECURITY: Start from a clean session on login (avoid carrying over old state)
    session.clear()

    session["user_id"] = user.id
    session["pw_token"] = user_procs.session_token(user, str(app.secret_key))
    session.permanent = True
    g.current_user_loaded = True
    g.current_user = user


def def_url() -> Any:
    return redirect(url_for("upload"))


def safe_next_url(raw: str | None) -> str:
    if not raw:
        return url_for("upload")

    cleaned = raw.strip()

    # SECURITY: Reject all ASCII control chars (including tabs, CR, LF) because
    # browsers strip tabs when parsing URLs (e.g. "/\t/evil.com" -> "//evil.com").
    if any((ord(c) < 32) or (ord(c) == 127) for c in cleaned):
        return url_for("upload")

    if (
        cleaned.startswith("/")
        and (not cleaned.startswith("//"))
        and (not cleaned.startswith("/\\"))
        and (not cleaned.startswith("/welcome"))
    ):
        parsed = urllib.parse.urlsplit(cleaned)

        if (not parsed.scheme) and (not parsed.netloc):
            return cleaned

    return url_for("upload")


def is_dark_rgb(rgb_str: str) -> bool:
    parts = [part.strip() for part in rgb_str.split(",")]

    if len(parts) != 3:
        return True

    try:
        r, g, b = (int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return True

    luminance = (0.299 * r) + (0.587 * g) + (0.114 * b)
    return luminance < 140


def parse_int_arg(raw: Any, default: int = 0, min_val: int | None = None) -> int:
    if isinstance(raw, bool):
        return default

    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default

    if (value < utils.SQLITE_MIN_INT) or (value > utils.SQLITE_MAX_INT):
        return default

    if (min_val is not None) and (value < min_val):
        return min_val

    return value


static_configs_state: dict[str, Any] = {
    "version": -1,
    "data": ({}, [], {}),
}


def get_static_configs() -> tuple[
    dict[str, Any], list[tuple[str, str, str]], dict[str, Any]
]:
    if static_configs_state["version"] != config.version:
        magics = {
            key: getattr(config, key)
            for key in dir(config)
            if key.endswith("magic_enabled")
        }

        themes = [
            (key, theme.get("name", key), theme.get("description", ""))
            for key, theme in config.themes.items()
        ]

        theme_colors = {
            key: theme.get("colors", {}) for key, theme in config.themes.items()
        }

        static_configs_state["data"] = (magics, themes, theme_colors)
        static_configs_state["version"] = config.version

    data: tuple[dict[str, Any], list[tuple[str, str, str]], dict[str, Any]] = (
        static_configs_state["data"]
    )

    return data


def common_configs(
    user: User | None = None,
    login_enabled: bool | None = None,
    register_enabled: bool | None = None,
) -> dict[str, Any]:
    theme_key, theme = config.get_active_theme()
    colors = theme.get("colors", {})
    magics, themes, theme_colors = get_static_configs()
    font_family = str(config.font_family)
    font_size = str(config.font_size).strip()

    try:
        font_size_num = int(font_size)
    except ValueError:
        digits = re.sub(r"[^\d]", "", font_size)
        font_size_num = int(digits) if digits else 18

    font_size = str(min(max(font_size_num, config.min_font_size), config.max_font_size))
    favicon = utils.get_favicon()
    is_user = bool(user)
    is_admin = bool(user and user.admin)

    is_reader = (not config.list_private) or (
        (user.admin or user.reader) if user else False
    )

    can_login = config.login_enabled if login_enabled is None else login_enabled

    can_register = (
        config.register_enabled if register_enabled is None else register_enabled
    )

    menu_has_items = any(
        [
            is_user,
            is_admin,
            is_reader,
            not config.list_private,
            config.show_links,
            (not is_user) and (can_login or can_register),
        ]
    )

    return {
        "is_user": is_user,
        "is_admin": user and user.admin,
        "is_mage": user and user.mage,
        "is_reader": is_reader,
        "is_lister": user and user.lister,
        "user_id": user.id if user else 0,
        "username": user.username if user else "",
        "user_name": user.name if user else "",
        "otp_enabled": bool(user and user.otp_enabled),
        "font_family": font_family,
        "font_size": font_size,
        "min_font_size": config.min_font_size,
        "max_font_size": config.max_font_size,
        "links": config.links,
        "file_path": config.file_path,
        "list_private": config.list_private,
        "show_menu_icons": config.show_menu_icons,
        "colors": colors,
        "magics": magics,
        "icons": config.icons,
        "media_icons": config.media_icons,
        "themes": themes,
        "theme_colors": theme_colors,
        "theme": theme_key,
        "max_title_length": config.max_title_length,
        "max_name_length": config.max_user_name_length,
        "max_username_length": config.max_user_username_length,
        "max_password_length": config.max_user_password_length,
        "max_mark_length": config.max_mark_length,
        "private_mark": config.private_posts_mark if config.mark_private_posts else "",
        "show_links": config.show_links,
        "favicon": favicon,
        "show_overview": config.show_overview,
        "contact_enabled": config.contact_enabled,
        "allow_delete": config.allow_delete,
        "login_enabled": can_login,
        "register_enabled": can_register,
        "menu_has_items": menu_has_items,
    }


limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[lambda: rate_limit(config.rate_limit)],
    storage_uri=f"redis://localhost:{config.redis_port}",
    strategy="fixed-window",
)

error_json: tuple[dict[str, Any], int] = {}, 400
invalid = "Error: Invalid request"
text_mtype = "text/plain"


# INDEX / UPLOAD


def max_upload_body_bytes(max_mb: int) -> int:
    """Return the maximum raw HTTP body size (in bytes) allowed for an upload quota in MB."""
    return (max(0, max_mb) * 1_000_000) + (config.max_pastebin_length * 4) + 2_000_000


@app.route("/", methods=["POST", "GET"])
def upload() -> Any:
    user = get_user()

    if request.method == "POST":
        if not user:
            return over()

        # SECURITY: These were only used to hide the upload form in the UI,
        # the POST itself was never blocked.
        if (not config.web_upload_enabled) or (not user.poster):
            return over()

        # SECURITY: Reject oversized bodies before the form is parsed. Before,
        # Werkzeug spooled the full upload to disk first and only afterwards
        # check_user_max() rejected it (disk/bandwidth DoS). +2MB for form overhead.
        max_mb = user.max_size if user.max_size > 0 else config.max_size_user
        max_body = max_upload_body_bytes(max_mb)

        if (
            (request.content_length is None)
            or (request.content_length < 0)
            or (request.content_length > max_body)
        ):
            return "Upload too big", 413

        request.max_content_length = max_body

        try:
            ok, ans = upload_procs.upload(request, user)

            if not ok:
                data = {
                    "mode": "error",
                    "message": ans,
                }

                session["data"] = data
                return redirect(url_for("message"))

            return redirect(f"/post/{ans}")
        except RequestEntityTooLarge:
            return "Upload too big", 413
        except Exception as e:
            utils.error(e)
            return over()

    show_list = list_visible(user)

    if not user:
        max_size = 0
        max_size_str = 0
        poster = False
    else:
        max_size = user.max_size

        if max_size <= 0:
            max_size = config.max_size_user

        max_size_str = max_size
        max_size *= 1_000_000
        poster = user.poster

    banners = utils.get_banners()
    upload_enabled = config.web_upload_enabled and poster
    show_privacy_select = config.show_privacy_select and (user and user.lister)

    default_privacy = (
        config.default_privacy_lister
        if (user and user.lister)
        else config.default_privacy_non_lister
    )

    return render_template(
        "upload.jinja",
        mode="upload",
        max_size=max_size,
        max_size_str=max_size_str,
        show_max_size=config.show_max_size,
        show_image=config.show_image,
        banner_tint=config.banner_tint,
        banner_tint_all=config.banner_tint_all,
        main_title=config.main_title,
        image_tooltip=config.image_tooltip,
        allow_titles=config.allow_titles,
        allow_descriptions=config.allow_descriptions,
        show_list=show_list,
        show_admin=user and user.admin,
        description=config.description_upload,
        upload_enabled=upload_enabled,
        max_upload_files=config.max_upload_files,
        magic_enabled=config.magic_enabled,
        image_magic_enabled=config.image_magic_enabled,
        audio_magic_enabled=config.audio_magic_enabled,
        video_magic_enabled=config.video_magic_enabled,
        album_magic_enabled=config.album_magic_enabled,
        visual_magic_enabled=config.visual_magic_enabled,
        gif_magic_enabled=config.gif_magic_enabled,
        image_magic_min_size=config.image_magic_min_size,
        audio_magic_min_size=config.audio_magic_min_size,
        video_magic_min_size=config.video_magic_min_size,
        magic_ignore={
            "image": config.magic_image_ignore,
            "audio": config.magic_audio_ignore,
            "video": config.magic_video_ignore,
        },
        show_privacy_select=show_privacy_select,
        pastebin_enabled=config.pastebin_enabled,
        max_pastebin_length=config.max_pastebin_length,
        max_description_length=config.max_description_length,
        default_privacy=default_privacy,
        banners=banners,
        captcha_enabled=utils.captcha_enabled("upload"),
        **common_configs(user),
    )


@app.route(f"/api/{config.api_upload_endpoint.strip().lstrip('/')}", methods=["POST"])
def api_upload() -> Any:
    if not config.api_upload_enabled:
        return "Error: API uploads are disabled", 403

    user: User | None = None
    auth_header = request.headers.get("Authorization", "").strip()

    if auth_header:
        # SECURITY: Authenticate HTTP Basic Auth headers before touching request.form
        # so bad credentials are rejected and the user's exact max_size is enforced
        # before Werkzeug reads or spools any upload bytes.
        auth = request.authorization

        if (not auth) or (auth.type != "basic"):
            return "Error: Invalid authorization header", 400

        ok_auth, auth_msg, user = upload_procs.authenticate_api_user(
            auth.username or "", auth.password or ""
        )

        if (not ok_auth) or (not user):
            return auth_msg, 400

        max_mb = user.max_size if user.max_size > 0 else config.max_size_user
    else:
        # Legacy form-field auth cannot identify the user before parsing the body,
        # so enforce the default user quota pre-parse without querying the DB.
        max_mb = config.max_size_user

    max_body = max_upload_body_bytes(max_mb)

    if (
        (request.content_length is None)
        or (request.content_length < 0)
        or (request.content_length > max_body)
    ):
        return "Error: Upload too big", 413

    request.max_content_length = max_body

    try:
        ok, msg = upload_procs.api_upload(request, user=user)
    except RequestEntityTooLarge:
        return "Error: Upload too big", 413

    if not ok:
        return msg, 400

    return msg


@app.route("/message", methods=["GET"])
@payload_check()
def message() -> Any:
    data = session.get("data")

    if not isinstance(data, dict):
        return def_url()

    return render_template(
        "message.jinja",
        mode=data.get("mode"),
        message=data.get("message"),
        **common_configs(),
    )


# POST


@app.route("/post/<string:name>", methods=["GET"])
@payload_check()
@post_access_required()
def post(name: str) -> Any:
    user = get_user()
    name = utils.decode(name)
    name = name.split("?")[0]
    post = post_procs.get_post_cached(name=name, increase=True)

    if not post:
        return over()

    if user:
        owned = user.admin or ((post.user_id == user.id) and config.allow_edit)
    else:
        owned = False

    show_list = list_visible(user)
    can_react = False

    if len(post.reactions) < config.post_reaction_limit:
        if config.reactions_enabled:
            if user:
                can_react = user.reacter

    return render_template(
        "post.jinja",
        mode="post",
        post=post,
        owned=owned,
        description=config.description_post,
        reactions_enabled=config.reactions_enabled,
        max_reaction_length=config.max_reaction_length,
        max_post_name_length=config.max_post_name_length,
        max_reaction_name_length=config.max_reaction_name_length,
        max_description_length=config.max_description_length,
        max_description_preview=config.max_description_preview,
        max_description_preview_lines=config.max_description_preview_lines,
        dynamic_file_info=config.dynamic_file_info,
        main_title=config.main_title,
        can_react=can_react,
        show_list=show_list,
        **common_configs(user),
    )


def should_count_file_view(post_name: str) -> bool:
    range_header = request.headers.get("Range", "").strip().lower()

    if range_header and (not range_header.startswith("bytes=0-")):
        return False

    referrer = request.referrer

    if referrer and referrer.startswith(request.host_url):
        ref_path = utils.decode(urllib.parse.urlsplit(referrer).path).rstrip("/")

        if ref_path == f"/post/{post_name}":
            return False

    return True


def post_navigation_response(db_post: database.Post) -> Any:
    if request.args.get("json", "") == "true":
        return post_procs.post_to_json(post_procs.make_post(db_post, utils.now()))

    return redirect(url_for("post", name=db_post.name))


# NEXT


@app.route("/next", methods=["GET"])
@app.route("/next/<string:post_type>", methods=["GET"])
@payload_check()
def next_post(post_type: str | None = None) -> Any:
    ok, target_user_id = resolve_explore_user()

    if not ok:
        return def_url()

    if (post_type is not None) and (post_type not in MEDIA_TYPES):
        return over()

    post_id = request.args.get("post_id")

    if not post_id:
        return stay()

    pid = parse_int_arg(post_id, default=0)

    if pid <= 0:
        return stay()

    user = get_user()
    admin = bool(user and user.admin)
    max_posts = 0 if (admin or target_user_id) else config.list_max_posts

    db_post = database.get_next_post(
        post_id=pid,
        user_id=target_user_id,
        post_type=post_type,
        max_posts=max_posts,
    )

    if db_post:
        return post_navigation_response(db_post)

    return stay()


# RANDOM


@app.route("/random", methods=["GET"])
@app.route("/random/<string:post_type>", methods=["GET"])
@payload_check()
def random_post(post_type: str | None = None) -> Any:
    ok, target_user_id = resolve_explore_user()

    if not ok:
        return def_url()

    if (post_type is not None) and (post_type not in MEDIA_TYPES):
        return over()

    def fetch(ignore_ids: list[int]) -> database.Post | None:
        return database.get_random_post(
            ignore_ids, user_id=target_user_id, post_type=post_type
        )

    used_ids = get_used_ids()
    db_post = fetch(used_ids)

    # All matching posts were seen recently; keep only the last ID
    # to avoid an immediate repeat when at least two options exist.
    if (not db_post) and (len(used_ids) > 1):
        db_post = fetch(used_ids[-1:])

        if db_post:
            reset_used_ids(1)

    # Only one matching post exists (and it is the last seen ID);
    # clear the exclusion list so /random still lands on it.
    if (not db_post) and used_ids:
        db_post = fetch([])

        if db_post:
            reset_used_ids()

    if db_post:
        add_used_id(db_post.id)
        return post_navigation_response(db_post)

    return stay()


# FILES


@app.route(f"/{config.file_path}/<path:name>", methods=["GET"])
@app.route(f"/{config.file_path}/<path:name>/<path:original>", methods=["GET"])
@payload_check()
@post_access_required()
def get_file(name: str, original: str | None = None) -> Any:
    if not config.allow_hotlinks:
        referrer = request.referrer
        host = request.host_url

        if (not referrer) or (not referrer.startswith(host)):
            abort(403)

    file_info = post_procs.get_file_info(name)

    if not file_info:
        return over()

    post_id, full_name, _ = file_info

    if should_count_file_view(name):
        if utils.record_post_view(post_id) is None:
            database.increase_post_views(post_id)

    rootdir = utils.files_dir()
    file_path = rootdir / full_name

    if not file_path.is_file():
        return over()

    return prepare_file_response(
        file_path,
        download_name=original,
        max_age=config.max_age,
    )


@app.route("/sample/<path:name>", methods=["GET"])
@payload_check()
@post_access_required()
def get_sample(name: str) -> Any:
    if not config.allow_hotlinks:
        referrer = request.referrer
        host = request.host_url

        if (not referrer) or (not referrer.startswith(host)):
            abort(403)

    file = post_procs.get_sample(name)

    if not file:
        return over()

    return prepare_file_response(
        file,
        max_age=config.max_age,
    )


@app.route("/get_sample", methods=["POST"])
@payload_check()
@post_access_required(json_error=True)
def get_sample_2() -> Any:
    data = request.get_json(silent=True) or {}
    name = data.get("name", "")

    if (not isinstance(name, str)) or (not name):
        return error_json

    file = post_procs.get_sample(name)

    if not file:
        return error_json

    return jsonify(
        {
            "path": f"/sample/{file.stem}",
            "name": file.stem,
            "ext": file.suffix[1:],
        }
    )


@app.route("/get_overview", methods=["GET"])
@payload_check()
def get_overview() -> Any:
    if not config.show_overview:
        return over()

    ok, target_user_id = resolve_explore_user()

    if not ok:
        return over()

    media_type = request.args.get("media_type", "video")
    samples = post_procs.get_overview(media_type, user_id=target_user_id)
    return jsonify({"items": samples})


# ADMIN


ADMIN_TITLES = {
    "posts": "Posts Admin",
    "users": "Users Admin",
    "reactions": "Reactions Admin",
}


@app.route("/admin/<string:what>", methods=["GET"])
@payload_check()
@admin_required
def admin(what: str) -> Any:
    if what not in ADMIN_TITLES:
        return def_url()

    user = get_user()

    if not user:
        return over()

    query = request.args.get("query", "")
    def_date = "register_date_asc" if what == "users" else "date_asc"
    sort = request.args.get("sort", def_date)
    user_id = parse_int_arg(request.args.get("user_id", 0), default=0, min_val=0)
    media_type = request.args.get("media_type", None)
    random = request.args.get("random", "false") == "true"
    page = parse_int_arg(request.args.get("page", 1), default=1, min_val=1)

    _, page_size, def_page_size, max_page_size = utils.resolve_page_size(
        request.args.get("page_size"), admin=True
    )

    items: list[Post] | list[User] | list[Reaction]

    if what == "posts":
        items, total, next_page = post_procs.get_posts(
            page,
            page_size,
            query=query,
            sort=sort,
            user_id=user_id,
            media_type=media_type,
            random=random,
            admin=True,
        )
    elif what == "users":
        items, total, next_page = user_procs.get_users(
            page,
            page_size,
            query=query,
            sort=sort,
            user_id=user_id,
            random=random,
            admin=True,
        )
    else:
        items, total, next_page = react_procs.get_reactions(
            page,
            page_size,
            query=query,
            sort=sort,
            admin=True,
            media_type=media_type,
            random=random,
            user_id=user_id,
        )

    return render_template(
        f"admin_{what}.jinja",
        mode=f"admin_{what}",
        items=items,
        total=total,
        page=page,
        title=ADMIN_TITLES[what],
        next_page=next_page,
        page_size=page_size,
        media_type=media_type,
        def_page_size=def_page_size,
        max_page_size=max_page_size,
        used_user_id=user_id,
        sort=sort,
        **common_configs(user),
    )


# FILES


@app.route("/delete_posts", methods=["POST"])
@payload_check(max_post=16384)
@admin_required
def delete_posts() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)

    if not ids:
        return error_json

    return post_procs.delete_posts(ids)


@app.route("/delete_all_posts", methods=["POST"])
@limiter.limit(rate_limit(5))
@payload_check()
@admin_required
def delete_all_posts() -> Any:
    return post_procs.delete_all_posts()


@app.route("/delete_post", methods=["POST"])
@payload_check()
@login_required
def delete_post() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    post_id = data.get("post_id", None)

    if not post_id:
        return error_json

    user = get_user()

    if not user:
        return error_json

    return post_procs.delete_post(post_id, user=user)


@app.route("/edit_title", methods=["POST"])
@payload_check(max_post=16384)
@login_required
def edit_title() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)

    if not ids:
        return error_json

    raw_title = data.get("title", "")

    if not isinstance(raw_title, str):
        return error_json

    user = get_user()

    if not user:
        return error_json

    return post_procs.edit_post_title(ids, raw_title, user=user)


@app.route("/edit_description", methods=["POST"])
@payload_check(max_post=50148)
@login_required
def edit_description() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)

    if not ids:
        return error_json

    raw_description = data.get("description", "")

    if not isinstance(raw_description, str):
        return error_json

    user = get_user()

    if not user:
        return error_json

    return post_procs.edit_post_description(ids, raw_description, user=user)


@app.route("/edit_filename", methods=["POST"])
@payload_check()
@login_required
def edit_filename() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)

    if not ids:
        return error_json

    filename = data.get("filename", "")
    user = get_user()

    if not user:
        return error_json

    return post_procs.edit_post_filename(ids, filename, user=user)


@app.route("/edit_privacy", methods=["POST"])
@payload_check(max_post=16384)
@login_required
def edit_privacy() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)

    if not ids:
        return error_json

    raw_privacy = data.get("privacy", "")

    if not isinstance(raw_privacy, str):
        return error_json

    user = get_user()

    if not user:
        return error_json

    return post_procs.edit_post_privacy(ids, raw_privacy, user=user)


# AUTH


def make_captcha(purpose: str) -> tuple[str, str]:
    """Generate a base64-encoded captcha image and key if enabled for this form."""

    if not utils.captcha_enabled(purpose):
        return "", ""

    image_stream, captcha_key = utils.get_captcha(purpose=purpose)
    captcha = base64.b64encode(image_stream.getvalue()).decode("utf-8")
    return captcha, captcha_key


@app.route("/captcha", methods=["POST"])
@limiter.limit(rate_limit(12))
@payload_check()
def request_captcha() -> Any:
    data = request.get_json(silent=True) or {}
    purpose = data.get("purpose", "")

    if (not isinstance(purpose, str)) or (purpose not in utils.CAPTCHA_PURPOSES):
        return error_json

    if purpose in ("login", "register", "recover"):
        current_user = get_user()
        is_admin = bool(current_user and current_user.admin)

        if (purpose == "login") and (not config.login_enabled) and (not is_admin):
            return error_json

        if (purpose == "register") and (not config.register_enabled) and (not is_admin):
            return error_json

        if (purpose == "recover") and (
            (not recover_enabled()) or ((not config.login_enabled) and (not is_admin))
        ):
            return error_json
    elif purpose == "upload":
        current_user = get_user()

        if (
            (not current_user)
            or (not config.web_upload_enabled)
            or (not current_user.poster)
        ):
            return error_json
    elif not config.contact_enabled:
        return error_json

    if not utils.captcha_enabled(purpose):
        resp = make_response(
            jsonify({"enabled": False, "captcha": "", "captcha_key": ""})
        )

        resp.headers["Cache-Control"] = "no-store"
        return resp

    captcha, captcha_key = make_captcha(purpose)

    resp = make_response(
        jsonify(
            {
                "enabled": True,
                "captcha": captcha,
                "captcha_key": captcha_key,
            }
        )
    )

    resp.headers["Cache-Control"] = "no-store"
    return resp


def recover_enabled() -> bool:
    """Return True if OTP password recovery is allowed by current config."""
    return bool(config.otp_recover_enabled and config.allow_password_edit)


def consume_recover_otp_skip(user: User) -> bool:
    """Consume a recent post-recovery OTP bypass marker if it matches this user and password."""
    skip = session.pop("otp_recover_skip", None)

    if not isinstance(skip, dict):
        return False

    uid = skip.get("user_id")
    token = skip.get("pw_token")
    ts = skip.get("time")

    if (
        isinstance(uid, bool)
        or (uid != user.id)
        or (not isinstance(token, str))
        or isinstance(ts, bool)
        or (not isinstance(ts, int))
    ):
        return False

    elapsed = utils.now() - ts

    if (elapsed < 0) or (elapsed > otp_procs.OTP_RECOVER_SKIP_TTL):
        return False

    expected = user_procs.session_token(user, str(app.secret_key))
    return hmac.compare_digest(token, expected)


@app.route("/login", methods=["GET", "POST"])
@limiter.limit(rate_limit(6))
@payload_check()
def login() -> Any:
    current_user = get_user()
    is_admin = bool(current_user and current_user.admin)

    if (not config.login_enabled) and (not is_admin):
        return over()

    message = ""
    message_ok = False
    entered_username = ""

    if request.method == "GET":
        stale_token = session.pop("otp_login_token", None)

        if stale_token:
            otp_procs.clear_login_challenge(stale_token)

        notice = session.pop("login_notice", "")
        login_error = session.pop("login_error", "")
        saved_username = session.pop("login_username", "")

        if isinstance(saved_username, str) and saved_username:
            entered_username = saved_username

        if isinstance(notice, str) and notice:
            message = notice
            message_ok = True
        elif isinstance(login_error, str) and login_error:
            message = login_error
    elif request.method == "POST":
        entered_username = request.form.get("username", "").strip()
        ok, message, user = user_procs.login(request)

        if ok and user:
            if user.otp_enabled and (not consume_recover_otp_skip(user)):
                prev_token = session.pop("otp_login_token", None)

                if prev_token:
                    otp_procs.clear_login_challenge(prev_token)

                token = otp_procs.create_login_challenge(user)

                if token:
                    session["otp_login_token"] = token
                    return redirect(url_for("login_otp"))

                message = "Could not start two-factor login, please try again"
            else:
                session.pop("otp_recover_skip", None)
                fill_session(user)
                return def_url()

    return render_template(
        "login.jinja",
        mode="login",
        message=message,
        message_ok=message_ok,
        entered_username=entered_username,
        main_title=config.main_title,
        otp_recover_enabled=recover_enabled(),
        captcha_enabled=utils.captcha_enabled("login"),
        **common_configs(register_enabled=bool(config.register_enabled or is_admin)),
    )


@app.route("/login/otp", methods=["GET", "POST"])
@limiter.limit(rate_limit(10))
@payload_check()
def login_otp() -> Any:
    current_user = get_user()
    is_admin = bool(current_user and current_user.admin)

    if (not config.login_enabled) and (not is_admin):
        return over()

    token = session.get("otp_login_token", "")
    challenge = otp_procs.get_login_challenge(token)

    if not challenge:
        session.pop("otp_login_token", None)

        if token:
            session["login_error"] = "Login session expired, please log in again"

        return redirect(url_for("login"))

    message = ""

    if request.method == "POST":
        otp_code = request.form.get("otp_code", "")

        ok, message, user, challenge_ended = otp_procs.verify_login_challenge(
            token, otp_code
        )

        if ok and user:
            session.pop("otp_login_token", None)
            fill_session(user)
            return def_url()

        if challenge_ended:
            session.pop("otp_login_token", None)
            session["login_error"] = message
            return redirect(url_for("login"))

    resp = make_response(
        render_template(
            "login_otp.jinja",
            mode="login_otp",
            message=message,
            entered_username=str(challenge.get("username", "")),
            main_title=config.main_title,
            **common_configs(),
        )
    )

    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/recover", methods=["GET", "POST"])
@limiter.limit(rate_limit(6))
@payload_check()
def recover() -> Any:
    current_user = get_user()
    is_admin = bool(current_user and current_user.admin)

    if (not recover_enabled()) or ((not config.login_enabled) and (not is_admin)):
        return over()

    message = ""
    entered_username = ""

    if request.method == "POST":
        entered_username = request.form.get("username", "").strip()
        ok, message, recovered_user = otp_procs.recover_password(request)

        if ok and recovered_user:
            session["login_notice"] = message
            session["login_username"] = entered_username

            # Allow OTP users to log in once with their new password within 2 minutes
            # without repeating OTP in the same browser session.
            if recovered_user.otp_enabled:
                session["otp_recover_skip"] = {
                    "user_id": recovered_user.id,
                    "pw_token": user_procs.session_token(
                        recovered_user, str(app.secret_key)
                    ),
                    "time": utils.now(),
                }
            else:
                session.pop("otp_recover_skip", None)

            return redirect(url_for("login"))

    return render_template(
        "recover.jinja",
        mode="recover",
        message=message,
        entered_username=entered_username,
        min_password_length=config.min_user_password_length,
        main_title=config.main_title,
        captcha_enabled=utils.captcha_enabled("recover"),
        **common_configs(login_enabled=bool(config.login_enabled or is_admin)),
    )


def json_no_store(payload: dict[str, Any], status: int = 200) -> Any:
    """Build a JSON response with Cache-Control: no-store for sensitive OTP payloads."""
    resp = make_response(jsonify(payload), status)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/otp/status", methods=["GET"])
@limiter.limit(rate_limit(30))
@payload_check()
@login_required
def otp_status() -> Any:
    user = get_user()

    if not user:
        return error_json

    return json_no_store(
        {
            "status": "ok",
            "enabled": bool(user.otp_enabled),
            "backup_remaining": otp_procs.count_backup_codes(user),
        }
    )


def verify_current_password(user: User, raw_body: Any) -> tuple[bool, str]:
    """Validate current_password from a JSON body for sensitive account actions."""
    data = raw_body if isinstance(raw_body, dict) else {}
    current_password = data.get("current_password", "")

    if (not isinstance(current_password, str)) or (not current_password):
        return False, "Current password required"

    if not user_procs.verify_user_password(user, current_password):
        return False, "Invalid current password"

    return True, ""


@app.route("/otp/setup", methods=["POST"])
@limiter.limit(rate_limit(10))
@payload_check()
@login_required
def otp_setup() -> Any:
    user = get_user()

    if not user:
        return error_json

    ok_pw, pw_msg = verify_current_password(user, request.get_json(silent=True))

    if not ok_pw:
        return utils.bad(pw_msg)

    ok, msg, data = otp_procs.start_setup(user)

    if not ok:
        return utils.bad(msg)

    return json_no_store({"status": "ok", **data})


@app.route("/otp/confirm", methods=["POST"])
@limiter.limit(rate_limit(10))
@payload_check()
@login_required
def otp_confirm() -> Any:
    user = get_user()

    if not user:
        return error_json

    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    raw_code = data.get("code", "")
    code = raw_code if isinstance(raw_code, str) else ""
    ok, msg, codes = otp_procs.confirm_setup(user, code)

    if not ok:
        return utils.bad(msg)

    # The OTP secret changed, so other sessions are invalidated; keep this one alive.
    session["pw_token"] = user_procs.session_token(user, str(app.secret_key))

    return json_no_store(
        {
            "status": "ok",
            "message": msg,
            "backup_codes": codes,
            "backup_remaining": otp_procs.count_backup_codes(user),
        }
    )


@app.route("/otp/backup_codes", methods=["POST"])
@limiter.limit(rate_limit(6))
@payload_check()
@login_required
def otp_backup_codes() -> Any:
    user = get_user()

    if not user:
        return error_json

    ok_pw, pw_msg = verify_current_password(user, request.get_json(silent=True))

    if not ok_pw:
        return utils.bad(pw_msg)

    ok, msg, codes = otp_procs.regenerate_backup_codes(user)

    if not ok:
        return utils.bad(msg)

    return json_no_store(
        {
            "status": "ok",
            "message": msg,
            "backup_codes": codes,
            "backup_remaining": len(codes),
        }
    )


@app.route("/otp/backup_codes/clear", methods=["POST"])
@limiter.limit(rate_limit(6))
@payload_check()
@login_required
def otp_backup_codes_clear() -> Any:
    user = get_user()

    if not user:
        return error_json

    ok_pw, pw_msg = verify_current_password(user, request.get_json(silent=True))

    if not ok_pw:
        return utils.bad(pw_msg)

    ok, msg = otp_procs.clear_backup_codes(user)

    if not ok:
        return utils.bad(msg)

    return json_no_store({"status": "ok", "message": msg, "backup_remaining": 0})


@app.route("/otp/disable", methods=["POST"])
@limiter.limit(rate_limit(6))
@payload_check()
@login_required
def otp_disable() -> Any:
    user = get_user()

    if not user:
        return error_json

    ok_pw, pw_msg = verify_current_password(user, request.get_json(silent=True))

    if not ok_pw:
        return utils.bad(pw_msg)

    ok, msg = otp_procs.disable_otp(user)

    if not ok:
        return utils.bad(msg)

    # The OTP secret changed, so other sessions are invalidated; keep this one alive.
    session["pw_token"] = user_procs.session_token(user, str(app.secret_key))

    return json_no_store(
        {
            "status": "ok",
            "message": msg,
            "backup_remaining": otp_procs.count_backup_codes(user),
        }
    )


@app.route("/register", methods=["GET", "POST"])
@limiter.limit(rate_limit(6))
@payload_check()
def register() -> Any:
    current_user = get_user()
    is_admin = bool(current_user and current_user.admin)

    if (not config.register_enabled) and (not is_admin):
        return over()

    message = ""
    entered_username = ""
    entered_name = ""
    entered_code = ""

    if request.method == "POST":
        entered_username = request.form.get("username", "").strip()
        entered_name = request.form.get("name", "").strip()
        entered_code = request.form.get("code", "")
        ok, message, user = user_procs.register(request)

        if ok and user:
            fill_session(user)
            return redirect(url_for("welcome"))

    return render_template(
        "register.jinja",
        mode="register",
        message=message,
        entered_username=entered_username,
        entered_name=entered_name,
        entered_code=entered_code,
        min_password_length=config.min_user_password_length,
        main_title=config.main_title,
        register_code=config.register_code,
        captcha_enabled=utils.captcha_enabled("register"),
        **common_configs(login_enabled=bool(config.login_enabled or is_admin)),
    )


@app.route("/welcome", methods=["GET"])
@payload_check()
@login_required
def welcome() -> Any:
    user = get_user()

    if not user:
        return redirect(url_for("login"))

    next_url = safe_next_url(request.args.get("next", ""))
    current_theme, _ = config.get_active_theme()
    theme_items: list[dict[str, Any]] = []

    for key, data in config.themes.items():
        colors = data.get("colors", {})
        bg = str(colors.get("background_color", "0, 0, 0"))
        tone = "dark" if is_dark_rgb(bg) else "light"

        theme_items.append(
            {
                "key": key,
                "name": data.get("name", key),
                "description": data.get("description", ""),
                "colors": colors,
                "tone": tone,
                "is_default": key == current_theme,
            }
        )

    dark_count = sum(1 for item in theme_items if item["tone"] == "dark")
    light_count = len(theme_items) - dark_count
    display_name = (user.name or "").strip() or user.username

    return render_template(
        "welcome.jinja",
        mode="welcome",
        main_title=config.main_title,
        display_name=display_name,
        next_url=next_url,
        current_theme=current_theme,
        theme_items=theme_items,
        dark_count=dark_count,
        light_count=light_count,
        **common_configs(user),
    )


@app.route("/logout", methods=["POST"])
@limiter.limit(rate_limit(5))
@payload_check()
def logout() -> Any:
    session.clear()
    g.current_user_loaded = True
    g.current_user = None
    return def_url()


# LIST


@app.route("/list/<string:what>", methods=["GET"])
@payload_check()
def show_list(what: str) -> Any:
    user = get_user()

    if user:
        admin = user.admin
        user_id = parse_int_arg(request.args.get("user_id", 0), default=0, min_val=0)
        history = user.id == user_id
    else:
        admin = False
        user_id = 0
        history = False

    if not history:
        if not config.list_enabled and (not admin):
            return def_url()

        if config.list_private and (not admin):
            if not user:
                return redirect(url_for("login"))

            if not user.reader:
                return def_url()

    page = parse_int_arg(request.args.get("page", 1), default=1, min_val=1)

    _, page_size, def_page_size, max_page_size = utils.resolve_page_size(
        request.args.get("page_size"), admin=False
    )

    sort = request.args.get("sort", "date_asc")
    query = request.args.get("query", "")
    random = request.args.get("random", "false") == "true"
    media_type = request.args.get("media_type", None)
    only_listed = not history
    items: list[Post] | list[Reaction]

    if admin or history:
        max_posts = 0
        max_reactions = 0
    else:
        max_posts = config.list_max_posts
        max_reactions = config.list_max_reactions

    if what == "posts":
        title = "Post History" if history else "List Posts"

        items, total, next_page = post_procs.get_posts(
            page,
            page_size,
            max_posts=max_posts,
            sort=sort,
            query=query,
            user_id=user_id,
            only_listed=only_listed,
            media_type=media_type,
            random=random,
            admin=False,
        )
    elif what == "reactions":
        title = "Reaction History" if history else "List Reactions"

        items, total, next_page = react_procs.get_reactions(
            page,
            page_size,
            max_reactions=max_reactions,
            only_listed=only_listed,
            user_id=user_id,
            query=query,
            sort=sort,
            media_type=media_type,
            random=random,
            admin=False,
        )
    else:
        return over()

    return render_template(
        f"admin_{what}.jinja",
        mode=f"list_{what}",
        items=items,
        total=total,
        page=page,
        title=title,
        next_page=next_page,
        page_size=page_size,
        media_type=media_type,
        def_page_size=def_page_size,
        max_page_size=max_page_size,
        used_user_id=user_id,
        sort=sort,
        back="/",
        **common_configs(user),
    )


@app.route("/fresh", methods=["GET"])
@payload_check()
def fresh_post() -> Any:
    ok, target_user_id = resolve_explore_user()

    if not ok:
        return def_url()

    db_post = database.get_latest_post(user_id=target_user_id)

    if not db_post:
        return stay() if target_user_id else over()

    reset_used_ids()
    return redirect(url_for("post", name=db_post.name))


@app.route("/fresh/<string:post_type>", methods=["GET"])
@payload_check()
def fresh_by_type(post_type: str) -> Any:
    ok, target_user_id = resolve_explore_user()

    if not ok:
        return def_url()

    if post_type not in MEDIA_TYPES:
        return over()

    db_post = database.get_latest_post(user_id=target_user_id, post_type=post_type)

    if db_post:
        return post_navigation_response(db_post)

    return stay()


# USERS


@app.route("/edit_user", defaults={"user_id": 0}, methods=["GET", "POST"])
@app.route("/edit_user/<int:user_id>", methods=["GET", "POST"])
@payload_check()
@admin_required
def edit_user(user_id: int = 0) -> Any:
    if user_id:
        mode = "edit"
    else:
        mode = "add"

    admin = get_user()

    def show_edit(message: str = "", loaded_user: User | None = None) -> Any:
        if mode == "edit":
            user = (
                loaded_user if loaded_user is not None else user_procs.get_user(user_id)
            )
        else:
            user = None

        if (not user) and (mode == "edit"):
            return redirect(url_for("admin", what="users"))

        if user and (mode == "edit"):
            title = "Edit User"
        else:
            title = "Add User"

        if message:
            title = f"{title} ({message})"

        return render_template(
            "edit_user.jinja",
            user=user or {},
            title=title,
            mode=mode,
            default_mage=config.default_mage,
            default_apiuser=config.default_apiuser,
            **common_configs(admin),
        )

    if not admin:
        return redirect(url_for("admin", what="users"))

    if request.method == "POST":
        ok, msg, _ = user_procs.edit_user(mode, request, admin, user_id)

        if ok:
            if mode == "add":
                return redirect(url_for("admin", what="users"))

            updated_user = user_procs.get_user(user_id)

            if updated_user and (user_id == admin.id):
                session["pw_token"] = user_procs.session_token(
                    updated_user, str(app.secret_key)
                )

            return show_edit("Updated", loaded_user=updated_user)

        return show_edit(msg)

    return show_edit()


@app.route("/delete_users", methods=["POST"])
@payload_check(max_post=16384)
@admin_required
def delete_users() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)

    if not ids:
        return error_json

    user = get_user()

    if not user:
        return error_json

    return user_procs.delete_users(ids, user)


@app.route("/delete_normal_users", methods=["POST"])
@limiter.limit(rate_limit(5))
@payload_check()
@admin_required
def delete_normal_users() -> Any:
    user = get_user()

    if not user:
        return error_json

    return user_procs.delete_normal_users(user)


@app.route("/delete_user_posts", methods=["POST"])
@payload_check()
@admin_required
def delete_user_posts() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    user_id = data.get("user_id", None)

    if not user_id:
        return error_json

    return post_procs.delete_user_posts(user_id)


@app.route("/delete_user_reactions", methods=["POST"])
@payload_check()
@admin_required
def delete_user_reactions() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    user_id = data.get("user_id", None)

    if not user_id:
        return error_json

    return react_procs.delete_user_reactions(user_id)


@app.route("/mod_user", methods=["POST"])
@payload_check(max_post=16384)
@login_required
def mod_user() -> Any:
    user = get_user()

    if not user:
        return error_json

    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)
    what = data.get("what", None)
    value = data.get("value", None)
    vtype = data.get("vtype", None)
    raw_current_password = data.get("current_password", "")

    current_password = (
        raw_current_password if isinstance(raw_current_password, str) else ""
    )

    if (not ids) or (not what) or (value is None) or (not vtype):
        return error_json

    resp, status = user_procs.mod_user(
        ids, what, value, vtype, user, current_password=current_password
    )

    # Password and OTP changes alter the session token, so rotate the active one.
    if (status == 200) and (what in ("password", "otp")):
        clean_ids = user_procs.parse_user_ids(ids)

        if clean_ids and (user.id in clean_ids):
            session["pw_token"] = user_procs.session_token(user, str(app.secret_key))

    return resp, status


# ICONS


@app.route("/get_icons", methods=["GET"])
@payload_check()
@login_required
def get_icons() -> Any:
    return {"icons": ICONS}


# REACTIONS


@app.route("/react", methods=["POST"])
@payload_check(max_post=9096)
@login_required
def add_reaction() -> Any:
    user = get_user()

    if not user:
        return error_json

    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    post_id = parse_int_arg(data.get("post_id", 0), default=0)

    if post_id <= 0:
        return error_json

    raw_post_name = data.get("post_name", "")
    post_name = raw_post_name.strip() if isinstance(raw_post_name, str) else ""
    text = str(data.get("text", ""))
    ip = utils.get_client_ip(request)
    return react_procs.add_reaction(post_id, text, user, ip=ip, post_name=post_name)


@app.route("/delete_reactions", methods=["POST"])
@payload_check(max_post=16384)
@admin_required
def delete_reactions() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)

    if (not isinstance(ids, list)) or (not ids):
        return error_json

    return react_procs.delete_reactions(ids)


@app.route("/delete_reaction", methods=["POST"])
@payload_check()
@login_required
def delete_reaction() -> Any:
    user = get_user()

    if not user:
        return error_json

    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    id_ = parse_int_arg(data.get("id", 0), default=0)

    if id_ <= 0:
        return error_json

    return react_procs.delete_reaction(id_, user)


@app.route("/edit_reaction", methods=["POST"])
@payload_check(max_post=9096)
@login_required
def edit_reaction() -> Any:
    user = get_user()

    if not user:
        return error_json

    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    id_ = parse_int_arg(data.get("id", 0), default=0)

    if id_ <= 0:
        return error_json

    text = str(data.get("text", ""))
    return react_procs.edit_reaction(id_, text, user)


@app.route("/delete_all_reactions", methods=["POST"])
@limiter.limit(rate_limit(5))
@payload_check()
@admin_required
def delete_all_reactions() -> Any:
    return react_procs.delete_all_reactions()


# DATA


@app.route("/data/<string:name>", methods=["GET"])
@payload_check()
@post_access_required()
def get_data(name: str) -> Any:
    return post_procs.get_data(name)


# LEGAL


info_page_cache: dict[str, tuple[float, str, Path]] = {}
INFO_PAGE_CACHE_TTL = 60.0


def resolve_pages_root() -> Path:
    """Return the active custom pages directory (custom_pages_path or static/pages)."""

    if config.custom_pages_path.strip():
        return utils.custom_pages_dir().resolve()

    return (Path(app.static_folder or "static") / "pages").resolve()


def send_info_page(filename: str) -> Any:
    """Serve an info page, preferring an override in custom_pages_path (or static/pages)."""
    now_mono = time.monotonic()
    raw_pages_path = config.custom_pages_path.strip()
    cached = info_page_cache.get(filename)

    if (
        cached
        and (cached[1] == raw_pages_path)
        and ((now_mono - cached[0]) <= INFO_PAGE_CACHE_TTL)
    ):
        target = cached[2]
    else:
        pages_root = resolve_pages_root()
        candidate = (pages_root / filename).resolve()

        if (
            pages_root.is_dir()
            and (candidate.parent == pages_root)
            and candidate.is_file()
        ):
            target = candidate
        else:
            static_root = Path(app.static_folder or "static")
            target = static_root / "info" / filename

        info_page_cache[filename] = (now_mono, raw_pages_path, target)

    if not target.is_file():
        abort(404)

    return prepare_file_response(
        target,
        max_age=app.get_send_file_max_age(target.name),
        harden=False,
    )


@app.route("/terms", methods=["GET"])
@payload_check()
def terms() -> Any:
    return send_info_page("terms.html")


@app.route("/privacy", methods=["GET"])
@payload_check()
def privacy() -> Any:
    return send_info_page("privacy.html")


@app.route("/robots.txt", methods=["GET"])
@payload_check()
def robots() -> Any:
    return send_info_page("robots.txt")


# CUSTOM ASSETS


@app.route("/custom_banner/<string:name>", methods=["GET"])
@payload_check()
def custom_banner(name: str) -> Any:
    """Serve a banner file from the configured custom_banners_path directory."""

    if not config.custom_banners_path.strip():
        abort(404)

    if (
        (not name)
        or name.startswith(".")
        or ("/" in name)
        or ("\\" in name)
        or (name in (".", ".."))
    ):
        abort(404)

    root = utils.custom_banners_dir().resolve()

    if not root.is_dir():
        abort(404)

    target = (root / name).resolve()

    if (target.parent != root) or (not target.is_file()):
        abort(404)

    return prepare_file_response(
        target,
        max_age=app.get_send_file_max_age(target.name),
    )


@app.route("/custom_favicon", methods=["GET"])
@payload_check()
def custom_favicon() -> Any:
    """Serve the configured custom_favicon_path file."""

    if not config.custom_favicon_path.strip():
        abort(404)

    target = utils.custom_favicon_file()

    if not target.is_file():
        abort(404)

    return prepare_file_response(
        target,
        max_age=app.get_send_file_max_age(target.name),
    )


@app.route("/pages/<path:name>", methods=["GET"])
@payload_check()
def custom_page(name: str) -> Any:
    """Serve a file from custom_pages_path (or static/pages when empty)."""

    if (not name) or name.startswith("/") or ("\\" in name):
        abort(404)

    parts = name.split("/")

    if any(
        (not part) or (part in (".", "..")) or part.startswith(".") for part in parts
    ):
        abort(404)

    root = resolve_pages_root()

    if not root.is_dir():
        abort(404)

    target = (root / name).resolve()

    if (not target.is_relative_to(root)) or (target == root) or (not target.is_file()):
        abort(404)

    return prepare_file_response(
        target,
        max_age=app.get_send_file_max_age(target.name),
        harden=False,
    )


# CONTACT & INBOX


@app.route("/contact", methods=["GET", "POST"])
@limiter.limit(rate_limit(6))
@payload_check(max_post=32768)
def contact() -> Any:
    if not config.contact_enabled:
        return over()

    user = get_user()
    msg = ""
    subject = ""
    contact_info = ""
    body = ""

    if request.method == "POST":
        subject = request.form.get("subject", "")
        contact_info = request.form.get("contact", "")
        body = request.form.get("body", "")
        ok, msg = contact_procs.submit_message(request, user)

        if ok:
            session["data"] = {
                "mode": "ok",
                "message": msg,
            }

            return redirect(url_for("message"))

    contact_email = (
        config.contact_email.strip() if isinstance(config.contact_email, str) else ""
    )

    return render_template(
        "contact.jinja",
        mode="contact",
        message=msg,
        subject=subject,
        contact_info=contact_info,
        body=body,
        contact_email=contact_email,
        captcha_enabled=utils.captcha_enabled("contact"),
        max_subject_length=config.contact_max_subject_length,
        max_contact_length=config.contact_max_contact_length,
        min_message_length=config.contact_min_message_length,
        max_message_length=config.contact_max_message_length,
        main_title=config.main_title,
        **common_configs(user),
    )


@app.route("/inbox", methods=["GET"])
@payload_check()
@admin_required
def inbox() -> Any:
    user = get_user()

    if not user:
        return over()

    query = request.args.get("query", "")
    sort = request.args.get("sort", "date_asc")
    status = request.args.get("status", "all")

    if status not in ("all", "unread", "read"):
        status = "all"

    random = request.args.get("random", "false") == "true"
    page = parse_int_arg(request.args.get("page", 1), default=1, min_val=1)

    _, page_size, def_page_size, max_page_size = utils.resolve_page_size(
        request.args.get("page_size"), admin=True
    )

    items, total, next_page, total_stored = contact_procs.get_messages(
        page=page,
        page_size=page_size,
        query=query,
        sort=sort,
        status=status,
        random=random,
    )

    return render_template(
        "admin_inbox.jinja",
        mode="inbox",
        items=items,
        total=total,
        total_stored=total_stored,
        max_messages=config.inbox_max_messages,
        page=page,
        title="Admin Inbox",
        next_page=next_page,
        page_size=page_size,
        status=status,
        def_page_size=def_page_size,
        max_page_size=max_page_size,
        sort=sort,
        **common_configs(user),
    )


@app.route("/inbox/read", methods=["POST"])
@payload_check(max_post=16384)
@admin_required
def inbox_mark_read() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)
    read = data.get("read", True)

    if not ids:
        return error_json

    return contact_procs.mark_messages_read(ids, read)


@app.route("/delete_messages", methods=["POST"])
@payload_check(max_post=16384)
@admin_required
def delete_messages() -> Any:
    raw_body = request.get_json(silent=True)
    data = raw_body if isinstance(raw_body, dict) else {}
    ids = data.get("ids", None)

    if not ids:
        return error_json

    return contact_procs.delete_messages(ids)


@app.route("/delete_all_messages", methods=["POST"])
@limiter.limit(rate_limit(5))
@payload_check()
@admin_required
def delete_all_messages() -> Any:
    return contact_procs.delete_all_messages()
