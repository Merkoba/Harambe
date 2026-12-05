from __future__ import annotations

# Standard
import os
import re
import html
import math
import time
import json
import atexit
import base64
import hashlib
import logging
import random
import secrets
import threading
import urllib.parse
import unicodedata
import subprocess
import mimetypes
import socket
import ipaddress
import requests
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, TYPE_CHECKING
from io import BytesIO

# Libraries
import redis
import certifi
import urllib3
import libarchive  # type: ignore
from flask import jsonify, Request, has_request_context, request as flask_request
from werkzeug.datastructures import FileStorage
from PIL import Image, ImageDraw, ImageFont
from captcha.image import DEFAULT_FONTS as CAPTCHA_DEFAULT_FONTS

# Modules
from config import config
from post_procs import Post
from react_procs import Reaction
from user_procs import User


if TYPE_CHECKING:
    from contact_procs import ContactMessage

SERVER_DIR = Path(__file__).resolve().parent
SQLITE_MAX_INT = (1 << 63) - 1
SQLITE_MIN_INT = -(1 << 63)
Items = list[Post] | list[Reaction] | list[User] | list["ContactMessage"]
CAPTCHA_PURPOSES = ("login", "register", "recover", "contact", "upload")
SAMPLE_EXTS = ("jpg", "mp3", "txt", "png", "webp", "gif")
CAPTCHA_KEY_PREFIX = "captcha_"
CAPTCHA_KEY_RE = re.compile(r"^captcha_[0-9a-f]{32}$")
URL_CACHE_PREFIX = "url_cache:"
MAX_CACHED_THUMBNAIL_BYTES = 2 * 1024 * 1024
MAX_URL_INFO_BYTES = 256 * 1024
MAX_URL_INFO_SECONDS = 5.0
URL_FETCH_USER_AGENT = "Mozilla/5.0 (compatible; Harambe link preview)"
MAX_EXTENSION_LENGTH = 20
METADATA_TIMEOUT = 30.0
VIEW_PENDING_KEY = "post_views:pending"
VIEW_DATE_KEY = "post_views:dates"
VIEW_DELAY_PREFIX = "post_views:delay:"
VIEW_FLUSH_LOCK_KEY = "post_views:flush_lock"
CACHE_EPOCH_KEY = "app_cache:epoch"
POST_CACHE_PREFIX = "post_cache:"
FILE_CACHE_PREFIX = "file_cache:"
SAMPLE_CACHE_PREFIX = "sample_cache:"

DRAIN_VIEWS_LUA = """
local pending = redis.call("HGETALL", KEYS[1])
local dates = redis.call("HGETALL", KEYS[2])
if #pending > 0 then
    redis.call("DEL", KEYS[1], KEYS[2])
end
return {pending, dates}
"""

STATIC_ASSET_CACHE_TTL = 60.0
DEFAULT_BANNERS_DIR = SERVER_DIR / "static" / "img" / "banners"
DEFAULT_CUSTOM_BANNERS_DIR = SERVER_DIR / "static" / "img" / "custom_banners"
DEFAULT_CUSTOM_FAVICON_PATH = SERVER_DIR / "static" / "img" / "custom_favicon.png"
DEFAULT_CUSTOM_PAGES_DIR = SERVER_DIR / "static" / "pages"
DEFAULT_FAVICON_URL = "/static/img/favicon.png"
BANNER_CACHE: dict[str, Any] = {"ts": 0.0, "path": None, "items": []}
FAVICON_CACHE: dict[str, Any] = {"ts": 0.0, "path": None, "value": DEFAULT_FAVICON_URL}
FLUSHER_STATE: dict[str, int] = {"pid": 0}
FLUSHER_LOCK = threading.Lock()

# SECURITY: Keep app/captcha keys in Redis DB 1 so they are isolated from
# rate-limiter counters in DB 0, and respect config.redis_port.
redis_client = redis.Redis(host="localhost", port=config.redis_port, db=1)

CAPTCHA_PROMPTS: dict[str, str] = {
    "box": "Add the boxed numbers",
    "circle": "Add the circled numbers",
}

CAPTCHA_BG_COLORS: tuple[tuple[int, int, int], ...] = (
    (244, 247, 250),
    (248, 246, 240),
    (243, 248, 244),
    (248, 244, 247),
    (245, 245, 249),
)

# Shared across boxed, circled, and plain numbers so simple
# color-thresholding scripts cannot separate targets from decoys.
CAPTCHA_INK_COLORS: tuple[tuple[int, int, int], ...] = (
    (32, 42, 54),
    (28, 56, 94),
    (30, 74, 58),
    (76, 36, 72),
    (92, 48, 24),
    (62, 42, 92),
)

CAPTCHA_FONT_CACHE: dict[int, ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
CAPTCHA_FONT_LOCK = threading.Lock()
CAPTCHA_RNG = secrets.SystemRandom()

TLDS = [
    "com",
    "org",
    "net",
    "io",
    "me",
    "tv",
    "gov",
    "edu",
    "info",
    "co",
]

archive_extensions = [
    ".zip",
    ".tar",
    ".tar.gz",
    ".tar.bz2",
    ".tar.xz",
    ".tar.lz",
    ".tar.Z",
    ".tgz",
    ".tbz2",
    ".txz",
    ".tlz",
    ".tZ",
    ".gz",
    ".bz2",
    ".xz",
    ".lz",
    ".7z",
    ".rar",
    ".cab",
    ".iso",
    ".lha",
    ".lzh",
    ".ar",
    ".deb",
    ".rpm",
    ".dmg",
    ".hfs",
    ".cpio",
    ".shar",
    ".pax",
    ".ustar",
]


def now() -> int:
    return int(time.time())


def get_client_ip(req: Any = None) -> str:
    # SECURITY: Rely on Werkzeug's remote_addr (rewritten by ProxyFix when
    # config.proxy_count > 0) rather than raw X-Forwarded-For headers that a
    # client could spoof.
    raw: Any = None

    if req is not None:
        raw = getattr(req, "remote_addr", None)
    elif has_request_context():
        raw = flask_request.remote_addr

    if not isinstance(raw, str):
        return ""

    return raw.strip()[:64]


def get_size(n: int) -> str:
    if n < 1_000_000:
        return f"{round(n / 1_000, 2)} kb"

    if n < 1_000_000_000:
        return f"{round(n / 1_000_000, 2)} mb"

    return f"{round(n / 1_000_000_000, 2)} gb"


def singular_or_plural(num: float, singular: str, plural: str) -> str:
    if num == 1:
        return singular

    return plural


def time_ago(start_time: int, end_time: int) -> str:
    seconds = end_time - start_time

    if seconds < 5:
        return "Just now"

    if seconds < 60:
        word = singular_or_plural(seconds, "sec", "secs")
        return f"{seconds} {word} ago"

    minutes = seconds // 60

    if minutes < 60:
        word = singular_or_plural(minutes, "min", "mins")
        return f"{minutes} {word} ago"

    hours = minutes / 60

    if hours < 24:
        word = singular_or_plural(hours, "hr", "hrs")
        return f"{hours:.1f} {word} ago"

    days = hours / 24

    if days < 30:
        word = singular_or_plural(days, "day", "days")
        return f"{days:.1f} {word} ago"

    months = days / 30

    if months < 12:
        word = singular_or_plural(months, "month", "months")
        return f"{months:.1f} {word} ago"

    years = months / 12

    if years < 10:
        word = singular_or_plural(years, "year", "years")
        return f"{years:.1f} {word} ago"

    decades = years / 10

    if decades < 10:
        word = singular_or_plural(decades, "decade", "decades")
        return f"{decades:.1f} {word} ago"

    centuries = decades / 10

    if centuries < 10:
        word = singular_or_plural(centuries, "century", "centuries")
        return f"{centuries:.1f} {word} ago"

    millennia = centuries / 10
    word = singular_or_plural(millennia, "millennium", "millennia")
    return f"{millennia:.1f} {word} ago"


def files_dir() -> Path:
    path = Path(config.files_dir)
    return path if path.is_absolute() else (SERVER_DIR / path)


def samples_dir() -> Path:
    path = Path(config.samples_dir)
    return path if path.is_absolute() else (SERVER_DIR / path)


def resolve_config_path(raw: str, default: Path) -> Path:
    """Resolve an optional config path relative to SERVER_DIR, or return default if empty."""
    cleaned = raw.strip()

    if not cleaned:
        return default

    path = Path(cleaned).expanduser()
    return path if path.is_absolute() else (SERVER_DIR / path)


def custom_banners_dir() -> Path:
    """Return the configured custom banners directory, or the default directory if empty."""
    return resolve_config_path(config.custom_banners_path, DEFAULT_CUSTOM_BANNERS_DIR)


def custom_favicon_file() -> Path:
    """Return the configured custom favicon file path, or the default file path if empty."""
    return resolve_config_path(config.custom_favicon_path, DEFAULT_CUSTOM_FAVICON_PATH)


def custom_pages_dir() -> Path:
    """Return the configured custom pages directory, or the default directory if empty."""
    return resolve_config_path(config.custom_pages_path, DEFAULT_CUSTOM_PAGES_DIR)


def static_url_for(path: Path) -> str | None:
    """Return the /static/... URL if path resides inside SERVER_DIR/static, else None."""
    static_root = (SERVER_DIR / "static").resolve()

    try:
        rel = path.resolve().relative_to(static_root)
    except ValueError:
        return None

    encoded = "/".join(urllib.parse.quote(part) for part in rel.parts)
    return f"/static/{encoded}"


def invalidate_static_asset_caches() -> None:
    """Clear cached banner and favicon lookups."""
    BANNER_CACHE["ts"] = 0.0
    BANNER_CACHE["path"] = None
    BANNER_CACHE["items"] = []
    FAVICON_CACHE["ts"] = 0.0
    FAVICON_CACHE["path"] = None
    FAVICON_CACHE["value"] = DEFAULT_FAVICON_URL


def get_logger() -> logging.Logger:
    """Return Gunicorn's error logger under Gunicorn, else a stderr app logger."""
    gunicorn_logger = logging.getLogger("gunicorn.error")

    if gunicorn_logger.handlers:
        return gunicorn_logger

    app_logger = logging.getLogger("harambe")

    if (not app_logger.handlers) and (not logging.getLogger().handlers):
        handler = logging.StreamHandler()

        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )

        app_logger.addHandler(handler)
        app_logger.setLevel(logging.INFO)

    return app_logger


def log(s: str) -> None:
    get_logger().info("%s", s)


def error(e: Exception | str) -> None:
    if isinstance(e, BaseException):
        get_logger().error("%s", e, exc_info=(type(e), e, e.__traceback__))
    else:
        get_logger().error("%s", e)


def get_dtime(date: int) -> datetime:
    return datetime.fromtimestamp(date)


def nice_date(date: int, mode: str = "full") -> str:
    dtime = get_dtime(date)

    if mode == "date":
        return dtime.strftime("%d %B %Y")

    if mode == "time":
        return dtime.strftime("%I:%M %p")

    return dtime.strftime("%d %B %Y | %I:%M %p")


def valid_file_name(name: str) -> bool:
    if not name:
        return False

    if name.startswith("."):
        return False

    if "/" in name:
        return False

    if "\\" in name:
        return False

    try:
        if not Path(name).stem:
            return False
    except Exception:
        return False

    return True


def clean_string(
    text: str, n: int = 0, mode: str = "single", strip_mode: str = "both"
) -> str:
    if mode == "single":
        text = re.sub(r"\s+", " ", text)
    else:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = re.sub(r"[^\S\n]+", " ", text)
        text = re.sub(r" ?\n ?", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)

    if strip_mode in ("both", "left"):
        text = text.lstrip()

    if n > 0:
        text = text[:n]

    if strip_mode in ("both", "right"):
        text = text.rstrip()

    return text


def clean_title(title: str) -> str:
    return clean_string(title, config.max_title_length)


def load_icons() -> list[str]:
    icons = [icon.stem for icon in (SERVER_DIR / "static" / "icons").glob("*.gif")]
    icons.sort()
    return icons


def single_line(s: str) -> str:
    return " ".join(s.split()).strip()


def unescape_html(text: str) -> str:
    if not text:
        return ""

    return html.unescape(text)


def count_graphemes(s: str) -> int:
    count = 0
    i = 0

    while i < len(s):
        char = s[i]
        combining = unicodedata.combining(char)

        if combining == 0:
            count += 1
            i += 1
        else:
            i += 1

            while (i < len(s)) and (unicodedata.combining(s[i]) > 0):
                i += 1

    return count


def clean_query(s: Any) -> str:
    return re.sub(r"[\s:]", "", str(s).lower())


def bad(message: str = "") -> tuple[Any, int]:
    return jsonify({"status": "error", "message": message}), 400


def ok(message: str = "", data: dict[str, Any] | None = None) -> tuple[Any, int]:
    data = data or {}
    return jsonify({"status": "ok", "message": message, **data}), 200


def contains_url(text: str) -> bool:
    if bool(re.search(r"(https?://|www\.)\S+", text, re.IGNORECASE)):
        return True

    pattern = r"\b\w+\.(" + "|".join(TLDS) + r")\b"
    return bool(re.search(pattern, text, re.IGNORECASE))


def space_string(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def check_dir(direc: str) -> bool:
    if not direc:
        return False

    if direc == "/":
        return False

    if direc == ".":
        return False

    if (direc == "~") or (direc == "~/"):
        return False

    return direc != "/home"


def get_banners() -> list[str]:
    """Return URL paths for active banner images, preferring custom banners over defaults."""
    now_mono = time.monotonic()
    raw_path = config.custom_banners_path.strip()
    items: list[str] = BANNER_CACHE["items"]
    ts: float = BANNER_CACHE["ts"]

    if (
        (not items)
        or (BANNER_CACHE["path"] != raw_path)
        or ((now_mono - ts) > STATIC_ASSET_CACHE_TTL)
    ):
        fresh: list[str] = []

        if not raw_path:
            if DEFAULT_CUSTOM_BANNERS_DIR.is_dir():
                fresh = sorted(
                    f"/static/img/custom_banners/{urllib.parse.quote(f.name)}"
                    for f in DEFAULT_CUSTOM_BANNERS_DIR.iterdir()
                    if (not f.name.startswith(".")) and f.is_file()
                )
        else:
            custom_dir = custom_banners_dir()

            if custom_dir.is_dir():
                root = custom_dir.resolve()

                for f in sorted(custom_dir.iterdir(), key=lambda p: p.name):
                    if f.name.startswith(".") or (not f.is_file()):
                        continue

                    resolved = f.resolve()

                    if resolved.parent != root:
                        continue

                    static_url = static_url_for(resolved)

                    if static_url is not None:
                        fresh.append(static_url)
                    else:
                        fresh.append(f"/custom_banner/{urllib.parse.quote(f.name)}")

        if (not fresh) and DEFAULT_BANNERS_DIR.is_dir():
            fresh = sorted(
                f"/static/img/banners/{urllib.parse.quote(f.name)}"
                for f in DEFAULT_BANNERS_DIR.iterdir()
                if (not f.name.startswith(".")) and f.is_file()
            )

        BANNER_CACHE["items"] = fresh
        BANNER_CACHE["path"] = raw_path
        BANNER_CACHE["ts"] = now_mono
        items = fresh

    return items


def clean_filename(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "", name)[:50].strip()


def clean_extension(ext: str) -> str:
    """Return a safe lowercase file extension without leading dots or path characters."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", ext.lstrip("."))
    return cleaned[:MAX_EXTENSION_LENGTH].lower()


def ext_split(name: str) -> list[str]:
    return name.rsplit(".", 1)


def clean_full_filename(name: str) -> str:
    split = ext_split(name)

    if len(split) == 1:
        return clean_filename(split[0])

    stem, ext = split
    stem = clean_filename(stem)
    ext = clean_filename(ext).lower()

    if not ext:
        return stem

    return f"{stem}.{ext}"


def decode(s: str) -> str:
    return str(urllib.parse.unquote(s))


TEXT_CONTROL_ALLOWLIST = frozenset((8, 9, 10, 12, 13, 27))


def is_text_file(path: Path) -> bool:
    """Determine whether a file looks like valid UTF-8 text rather than binary data."""
    chunk_size = 8192

    with path.open("rb") as f:
        chunk = f.read(chunk_size)

    if not chunk:
        return True

    if b"\x00" in chunk:
        return False

    # Trim up to 3 trailing bytes if the fixed-size read split a multi-byte UTF-8 char.
    decoded = False

    for trim in range(4 if len(chunk) == chunk_size else 1):
        view = chunk[: len(chunk) - trim] if trim else chunk

        try:
            view.decode("utf-8")
            decoded = True
            break
        except UnicodeDecodeError:
            continue

    if not decoded:
        return False

    bad_controls = sum(
        1
        for b in chunk
        if ((b < 32) and (b not in TEXT_CONTROL_ALLOWLIST)) or (b == 127)
    )

    return (bad_controls / len(chunk)) <= 0.05


def get_checkbox(request: Request, key: str) -> bool:
    return str(request.form.get(key, "off")) == "on"


def run_cmd(
    command: list[str], timeout: float | None = None
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.CalledProcessError as e:
        error(f"Error: {e.stderr.strip()}")
        raise
    except subprocess.TimeoutExpired:
        error(f"Error: command timed out after {timeout}s: {command[0]}")
        raise


def sort_key_value(value: Any) -> Any:
    """Normalize a sort attribute so strings compare case-insensitively."""

    if isinstance(value, str):
        return value.lower()

    return value


def do_sort(
    items: Items,
    sort: str,
    different: list[str],
    key_map: dict[str, str] | None = None,
    key_getters: dict[str, Callable[[Any], Any]] | None = None,
) -> None:
    """Sort items in place by field name, matching SQL case-insensitive order and id tie-breaking."""
    split = sort.split("_")
    key = "_".join(split[0:-1])
    order = split[-1]
    reverse = key in different

    if order == "desc":
        reverse = not reverse

    getter = key_getters.get(key) if key_getters else None
    attr = key_map.get(key, key) if key_map else key

    if getter is not None:
        items.sort(
            key=lambda x: (sort_key_value(getter(x)), getattr(x, "id", 0)),
            reverse=reverse,
        )
    else:
        items.sort(
            key=lambda x: (sort_key_value(getattr(x, attr)), getattr(x, "id", 0)),
            reverse=reverse,
        )


def captcha_setting(purpose: str, setting: str) -> Any:
    """Read a per-form captcha option like `login_captcha_items` (unknown forms use register's)."""

    if purpose not in CAPTCHA_PURPOSES:
        purpose = "register"

    return getattr(config, f"{purpose}_captcha_{setting}")


def captcha_enabled(purpose: str) -> bool:
    """Return whether captcha is enabled for the given form ('login', 'register', 'recover', 'contact', or 'upload')."""

    if (not config.captcha_enabled) or (purpose not in CAPTCHA_PURPOSES):
        return False

    return bool(captcha_setting(purpose, "enabled"))


def captcha_items(purpose: str) -> int:
    """Return the configured number of target numbers to sum for the given form (2-12)."""
    return max(2, min(int(captcha_setting(purpose, "items")), 12))


def captcha_digits(purpose: str) -> int:
    """Return the configured number of digits per captcha number for the given form (1-6)."""
    return max(1, min(int(captcha_setting(purpose, "digits")), 6))


def captcha_decoys(purpose: str) -> int:
    """Return the configured number of decoy numbers for the given form (0-12)."""
    return max(0, min(int(captcha_setting(purpose, "decoys")), 12))


def load_captcha_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load and cache the bundled monospace TrueType font at the requested pixel size."""

    with CAPTCHA_FONT_LOCK:
        cached = CAPTCHA_FONT_CACHE.get(size)

        if cached is not None:
            return cached

        font: ImageFont.FreeTypeFont | ImageFont.ImageFont | None = None

        if CAPTCHA_DEFAULT_FONTS:
            try:
                font = ImageFont.truetype(CAPTCHA_DEFAULT_FONTS[0], size=size)
            except OSError:
                font = None

        if font is None:
            font = ImageFont.load_default(size=size)

        CAPTCHA_FONT_CACHE[size] = font
        return font


def shift_rgb(color: tuple[int, int, int], delta: int) -> tuple[int, int, int]:
    """Shift an RGB tuple by delta, clamped to valid 0-255 channel values."""
    return (
        max(0, min(255, color[0] + delta)),
        max(0, min(255, color[1] + delta)),
        max(0, min(255, color[2] + delta)),
    )


def render_captcha_token(
    text: str,
    kind: str,
    font_size: int,
    scale: int,
) -> Image.Image:
    """Render a single captcha number with optional box or circle enclosure as a rotated RGBA tile."""
    ink = CAPTCHA_RNG.choice(CAPTCHA_INK_COLORS)
    font = load_captcha_font(font_size * scale)
    glyphs: list[tuple[str, tuple[float, float, float, float], int]] = []
    letter_gap = 2 * scale
    text_w = 0
    text_h = 0

    for idx, ch in enumerate(text):
        bbox = font.getbbox(ch)
        ch_w = int(bbox[2] - bbox[0])
        ch_h = int(bbox[3] - bbox[1])
        y_jitter = CAPTCHA_RNG.randint(-2 * scale, 2 * scale)
        glyphs.append((ch, bbox, y_jitter))
        text_w += ch_w

        if idx > 0:
            text_w += letter_gap

        text_h = max(text_h, ch_h)

    if kind == "box":
        pad_x = 12 * scale
        pad_y = 8 * scale
    elif kind == "circle":
        extra_chars = max(0, len(text) - 2)
        pad_x = (16 + (extra_chars * 3)) * scale
        pad_y = (12 + (extra_chars * 2)) * scale
    else:
        pad_x = 8 * scale
        pad_y = 6 * scale

    margin = 8 * scale
    inner_w = text_w + (2 * pad_x)
    inner_h = text_h + (2 * pad_y)

    tile = Image.new(
        "RGBA", (inner_w + (2 * margin), inner_h + (2 * margin)), (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(tile)
    cursor_x = margin + pad_x
    base_y = margin + pad_y

    for ch, bbox, y_jitter in glyphs:
        ch_w = int(bbox[2] - bbox[0])
        ch_h = int(bbox[3] - bbox[1])
        draw_x = cursor_x - int(bbox[0])
        draw_y = base_y + ((text_h - ch_h) // 2) - int(bbox[1]) + y_jitter
        draw.text((draw_x, draw_y), ch, font=font, fill=(*ink, 255))
        cursor_x += ch_w + letter_gap

    stroke = max(2, int(2.6 * scale))
    x0 = margin
    y0 = margin
    x1 = margin + inner_w
    y1 = margin + inner_h

    if kind == "box":
        # Slight hand-drawn corner jitter breaks axis-aligned rectangle detection
        # while keeping crisp 90-degree corners clearly distinct from ovals.
        jitter = max(1, int(1.4 * scale))

        corners = [
            (
                x0 + CAPTCHA_RNG.randint(-jitter, jitter),
                y0 + CAPTCHA_RNG.randint(-jitter, jitter),
            ),
            (
                x1 + CAPTCHA_RNG.randint(-jitter, jitter),
                y0 + CAPTCHA_RNG.randint(-jitter, jitter),
            ),
            (
                x1 + CAPTCHA_RNG.randint(-jitter, jitter),
                y1 + CAPTCHA_RNG.randint(-jitter, jitter),
            ),
            (
                x0 + CAPTCHA_RNG.randint(-jitter, jitter),
                y1 + CAPTCHA_RNG.randint(-jitter, jitter),
            ),
        ]

        draw.polygon(corners, outline=(*ink, 255), width=stroke)
    elif kind == "circle":
        draw.ellipse((x0, y0, x1, y1), outline=(*ink, 255), width=stroke)

    angle = CAPTCHA_RNG.uniform(-9.0, 9.0)
    return tile.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)


def draw_captcha_noise(
    draw: ImageDraw.ImageDraw,
    width: int,
    top: int,
    height: int,
    bg: tuple[int, int, int],
    scale: int,
    front: bool,
) -> None:
    """Draw subtle background or foreground noise lines and speckles inside the puzzle region."""
    bottom = height - (4 * scale)

    if bottom <= top:
        return

    if not front:
        dot_color = shift_rgb(bg, -24)
        dot_count = max(45, (width * (bottom - top)) // (1800 * scale * scale))

        for _ in range(dot_count):
            dx = CAPTCHA_RNG.randint(4 * scale, width - (4 * scale))
            dy = CAPTCHA_RNG.randint(top + (2 * scale), bottom)
            radius = CAPTCHA_RNG.randint(1, max(1, scale))

            draw.ellipse(
                (dx - radius, dy - radius, dx + radius, dy + radius), fill=dot_color
            )

        line_color = shift_rgb(bg, -26)

        for _ in range(4):
            x0 = CAPTCHA_RNG.randint(0, width // 3)
            y0 = CAPTCHA_RNG.randint(top, bottom)
            x1 = CAPTCHA_RNG.randint((2 * width) // 3, width)
            y1 = CAPTCHA_RNG.randint(top, bottom)
            draw.line((x0, y0, x1, y1), fill=line_color, width=max(1, scale))
    else:
        line_color = shift_rgb(bg, -32)

        for _ in range(2):
            x0 = CAPTCHA_RNG.randint(0, width // 4)
            y0 = CAPTCHA_RNG.randint(top, bottom)
            x1 = CAPTCHA_RNG.randint((3 * width) // 4, width)
            y1 = CAPTCHA_RNG.randint(top, bottom)
            draw.line((x0, y0, x1, y1), fill=line_color, width=max(1, scale))


def render_captcha_image(
    tokens: list[tuple[int, str]],
    num_digits: int,
    target_kind: str = "box",
) -> BytesIO:
    """Render a supersampled boxed/circled-number captcha puzzle into a PNG BytesIO stream."""
    scale = 2
    total = len(tokens)
    prompt = CAPTCHA_PROMPTS.get(target_kind, CAPTCHA_PROMPTS["box"])

    if num_digits <= 2:
        max_cols = 4
    elif num_digits == 3:
        max_cols = 3
    else:
        max_cols = 2

    rows = max(1, math.ceil(total / max_cols))
    base_cols, extra = divmod(total, rows)
    row_counts = [base_cols + (1 if r < extra else 0) for r in range(rows)]
    cols = max(row_counts)
    header_h = 34
    pad_x = 14
    pad_y = 10
    cell_h = 62 if num_digits <= 3 else 70
    min_cell_w = max(96, (num_digits * 22) + 56)
    width = max(420, (cols * min_cell_w) + (2 * pad_x))
    height = header_h + (rows * cell_h) + (2 * pad_y)
    canvas_w = width * scale
    canvas_h = height * scale
    bg = CAPTCHA_RNG.choice(CAPTCHA_BG_COLORS)
    canvas = Image.new("RGB", (canvas_w, canvas_h), bg)
    draw = ImageDraw.Draw(canvas)

    # Subtle header band separating the instruction from the puzzle grid.
    header_px = header_h * scale
    draw.rectangle((0, 0, canvas_w, header_px), fill=shift_rgb(bg, -9))
    draw.line((0, header_px, canvas_w, header_px), fill=shift_rgb(bg, -28), width=scale)
    prompt_font = load_captcha_font(17 * scale)
    prompt_bbox = prompt_font.getbbox(prompt)
    prompt_w = int(prompt_bbox[2] - prompt_bbox[0])
    prompt_h = int(prompt_bbox[3] - prompt_bbox[1])
    prompt_x = ((canvas_w - prompt_w) // 2) - int(prompt_bbox[0])
    prompt_y = ((header_px - prompt_h) // 2) - int(prompt_bbox[1])
    draw.text((prompt_x, prompt_y), prompt, font=prompt_font, fill=(34, 42, 54))

    draw_captcha_noise(
        draw, canvas_w, header_px + scale, canvas_h, bg, scale, front=False
    )

    font_sizes: tuple[int, ...]

    if num_digits >= 5:
        font_sizes = (22, 24)
    elif num_digits == 4:
        font_sizes = (24, 26)
    else:
        font_sizes = (26, 28, 30)

    token_idx = 0
    usable_w = (width - (2 * pad_x)) * scale
    cell_h_px = cell_h * scale

    for row_idx, row_cols in enumerate(row_counts):
        cell_w_px = usable_w // row_cols
        row_top = header_px + (pad_y * scale) + (row_idx * cell_h_px)

        for col_idx in range(row_cols):
            num, kind = tokens[token_idx]
            token_idx += 1

            tile = render_captcha_token(
                str(num), kind, CAPTCHA_RNG.choice(font_sizes), scale
            )

            cell_left = (pad_x * scale) + (col_idx * cell_w_px)
            max_jx = min(10 * scale, max(0, (cell_w_px - tile.width) // 3))
            max_jy = min(6 * scale, max(0, (cell_h_px - tile.height) // 3))
            jx = CAPTCHA_RNG.randint(-max_jx, max_jx) if max_jx > 0 else 0
            jy = CAPTCHA_RNG.randint(-max_jy, max_jy) if max_jy > 0 else 0
            paste_x = cell_left + ((cell_w_px - tile.width) // 2) + jx
            paste_y = row_top + ((cell_h_px - tile.height) // 2) + jy
            canvas.paste(tile, (paste_x, paste_y), tile)

    draw_captcha_noise(
        draw, canvas_w, header_px + scale, canvas_h, bg, scale, front=True
    )

    final_image = canvas.resize((width, height), Image.Resampling.LANCZOS)
    stream = BytesIO()
    final_image.save(stream, format="PNG", optimize=True)
    stream.seek(0)
    return stream


def get_captcha(
    items: int | None = None,
    purpose: str = "register",
    digits: int | None = None,
    decoys: int | None = None,
) -> tuple[BytesIO, str]:
    """Generate a boxed/circled-number sum captcha image, persist its answer in Redis, and return (image, key)."""

    # Clamp counts so misconfigured values never crash or produce trivial/oversized puzzles.
    count = max(2, min(int(items), 12)) if items is not None else captcha_items(purpose)

    num_digits = (
        max(1, min(int(digits), 6)) if digits is not None else captcha_digits(purpose)
    )

    decoy_count = (
        max(0, min(int(decoys), 12)) if decoys is not None else captcha_decoys(purpose)
    )

    min_num = 10 ** (num_digits - 1)
    max_num = (10**num_digits) - 1
    span = (max_num - min_num) + 1
    target_nums = [secrets.randbelow(span) + min_num for _ in range(count)]
    decoy_nums = [secrets.randbelow(span) + min_num for _ in range(decoy_count)]

    # Randomly choose boxes or circles as the target shape, and mix the opposite
    # shape with plain decoys so CV solvers must also read the in-image prompt.
    target_kind = CAPTCHA_RNG.choice(("box", "circle"))
    other_kind = "circle" if target_kind == "box" else "box"

    if decoy_count == 1:
        shaped_decoy_count = secrets.randbelow(2)
    else:
        shaped_decoy_count = decoy_count // 2

    tokens: list[tuple[int, str]] = [(num, target_kind) for num in target_nums]

    for idx, num in enumerate(decoy_nums):
        decoy_kind = other_kind if idx < shaped_decoy_count else "plain"
        tokens.append((num, decoy_kind))

    CAPTCHA_RNG.shuffle(tokens)
    n = now()
    answer = sum(target_nums)

    # SECURITY: Use a random key so captcha keys can't be predicted or collide,
    # and bind each key to its purpose ('login', 'register', 'recover', 'contact', 'upload')
    # so an easier captcha cannot be replayed against a harder endpoint.
    key = f"{CAPTCHA_KEY_PREFIX}{secrets.token_hex(16)}"

    redis_save(
        key,
        {"answer": answer, "time": n, "purpose": purpose},
        config.max_captcha_time,
    )

    image = render_captcha_image(tokens, num_digits, target_kind)
    return image, key


def valid_captcha_key(key: str) -> bool:
    return bool(CAPTCHA_KEY_RE.fullmatch(key))


def consume_captcha(key: str) -> dict[str, Any] | None:
    # SECURITY: Only allow keys in the captcha namespace so untrusted input
    # cannot read or delete arbitrary Redis keys.
    if not valid_captcha_key(key):
        return None

    try:
        value = redis_get(key, delete=True)
    except Exception as e:
        error(e)
        return None

    if (not isinstance(value, dict)) or (not value):
        return None

    return value


def verify_captcha(request: Request, purpose: str) -> tuple[bool, str]:
    """Validate and atomically consume the submitted captcha for the given purpose."""

    if not captcha_enabled(purpose):
        return True, ""

    solution = request.form.get("solution", "").strip()
    captcha_key = request.form.get("captcha_key", "").strip()

    if not solution:
        return False, "Missing solution"

    if not captcha_key:
        return False, "Missing captcha key"

    try:
        solv = int(solution)
    except ValueError:
        return False, "Invalid solution"

    captcha_value = consume_captcha(captcha_key)

    if not captcha_value:
        return False, "Invalid captcha"

    captcha_answer = captcha_value.get("answer", 0)
    captcha_time = captcha_value.get("time", 0)
    captcha_purpose = captcha_value.get("purpose", "")

    if (
        isinstance(captcha_answer, bool)
        or (not isinstance(captcha_answer, int))
        or isinstance(captcha_time, bool)
        or (not isinstance(captcha_time, int))
        or (captcha_purpose != purpose)
    ):
        return False, "Invalid captcha"

    if (captcha_answer < 0) or (not captcha_time):
        return False, "Invalid captcha"

    if (now() - captcha_time) > config.max_captcha_time:
        return False, "Captcha expired"

    if solv != captcha_answer:
        return False, "Invalid solution"

    return True, ""


def redis_save(key: str, value: dict[str, Any], expire: int | None = None) -> None:
    s = json.dumps(value)

    if expire:
        redis_client.set(key, s, ex=expire)
    else:
        redis_client.set(key, s)


def redis_get(key: str, delete: bool = False) -> Any:
    if delete:
        # SECURITY: Atomic GETDEL prevents TOCTOU replay races
        value = redis_client.getdel(key)
    else:
        value = redis_client.get(key)

    if value is not None:
        try:
            return json.loads(value)
        except Exception:
            pass

    return {}


def redis_delete(key: str) -> None:
    redis_client.delete(key)


def get_cache_epoch() -> str:
    try:
        val = redis_client.get(CACHE_EPOCH_KEY)

        if val is not None:
            return val.decode("utf-8") if isinstance(val, bytes) else str(val)
    except Exception as e:
        error(e)

    return "0"


def bump_cache_epoch() -> None:
    try:
        redis_client.incr(CACHE_EPOCH_KEY)
    except Exception as e:
        error(e)


def cache_get_json(key: str) -> Any:
    try:
        raw = redis_client.get(key)

        if raw is None:
            return None

        return json.loads(raw)
    except Exception as e:
        error(e)
        return None


def cache_set_json(key: str, value: Any, ttl: int) -> None:
    if ttl <= 0:
        return

    try:
        redis_client.set(key, json.dumps(value), ex=ttl)
    except Exception as e:
        error(e)


def cache_delete(*keys: str) -> None:
    clean = [k for k in keys if k]

    if not clean:
        return

    try:
        redis_client.delete(*clean)
    except Exception as e:
        error(e)


def record_post_view_with_pending(post_id: int) -> tuple[bool | None, int | None]:
    """Buffer a post view in Redis, respecting config.view_delay.

    Returns (counted, pending_views): counted is True if counted, False if
    throttled/skipped, or None if Redis failed. pending_views is the new
    pending count when counted is True, otherwise None.
    """

    if has_request_context() and (flask_request.method == "HEAD"):
        return False, None

    try:
        delay = max(0, int(config.view_delay))

        if delay > 0:
            allowed = redis_client.set(
                f"{VIEW_DELAY_PREFIX}{post_id}", "1", ex=delay, nx=True
            )

            if not allowed:
                return False, None

        pipe = redis_client.pipeline(transaction=False)
        pipe.hincrby(VIEW_PENDING_KEY, str(post_id), 1)
        pipe.hset(VIEW_DATE_KEY, str(post_id), str(now()))
        results = pipe.execute()

        if FLUSHER_STATE["pid"] != os.getpid():
            start_view_flusher()

        pending_val = int(results[0]) if results and (results[0] is not None) else None
        return True, pending_val
    except Exception as e:
        error(e)
        return None, None


def record_post_view(post_id: int) -> bool | None:
    """Buffer a post view in Redis, respecting config.view_delay.

    Returns True if counted, False if throttled/skipped, or None if Redis failed.
    """

    recorded, _ = record_post_view_with_pending(post_id)
    return recorded


def get_pending_views(post_id: int) -> int:
    try:
        raw = redis_client.hget(VIEW_PENDING_KEY, str(post_id))

        if raw is None:
            return 0

        return int(raw)
    except Exception:
        return 0


def get_pending_views_many(post_ids: list[int]) -> dict[int, int]:
    if not post_ids:
        return {}

    try:
        raw_values = redis_client.hmget(
            VIEW_PENDING_KEY, [str(pid) for pid in post_ids]
        )

        result: dict[int, int] = {}

        if isinstance(raw_values, list):
            for pid, raw in zip(post_ids, raw_values, strict=False):
                if raw is not None:
                    val = int(raw)

                    if val > 0:
                        result[pid] = val

        return result
    except Exception:
        return {}


def pairs_to_int_dict(raw: Any) -> dict[int, int]:
    result: dict[int, int] = {}

    if not isinstance(raw, list):
        return result

    for i in range(0, len(raw) - 1, 2):
        try:
            k = int(raw[i])
            v = int(raw[i + 1])
            result[k] = v
        except (TypeError, ValueError):
            continue

    return result


def flush_pending_views(force: bool = False) -> int:
    """Drain Redis-buffered post views into SQLite in a single batched transaction."""
    import database

    try:
        if not force:
            acquired = redis_client.set(VIEW_FLUSH_LOCK_KEY, "1", ex=25, nx=True)

            if not acquired:
                return 0

        drained: Any = redis_client.eval(
            DRAIN_VIEWS_LUA, 2, VIEW_PENDING_KEY, VIEW_DATE_KEY
        )

        if (not isinstance(drained, list)) or (len(drained) < 2):
            return 0

        pending_map = pairs_to_int_dict(drained[0])

        if not pending_map:
            return 0

        dates_map = pairs_to_int_dict(drained[1])
        ts_now = now()

        increments = {
            pid: (delta, dates_map.get(pid, ts_now))
            for pid, delta in pending_map.items()
            if delta > 0
        }

        if not increments:
            return 0

        try:
            database.increase_post_views_batch(increments)
        except Exception as db_err:
            error(db_err)

            # Re-queue drained counts so views are not lost on transient DB errors
            try:
                pipe = redis_client.pipeline(transaction=False)

                for pid, (delta, vdate) in increments.items():
                    pipe.hincrby(VIEW_PENDING_KEY, str(pid), delta)
                    pipe.hset(VIEW_DATE_KEY, str(pid), str(vdate))

                pipe.execute()
            except Exception as re_err:
                error(re_err)

            return 0

        return len(increments)
    except Exception as e:
        error(e)
        return 0


def start_view_flusher(interval: float = 30.0) -> None:
    """Start a background daemon thread that flushes buffered post views to SQLite."""
    pid = os.getpid()

    with FLUSHER_LOCK:
        if FLUSHER_STATE["pid"] == pid:
            return

        FLUSHER_STATE["pid"] = pid

    def run_flusher() -> None:
        while True:
            time.sleep(interval)
            flush_pending_views(force=False)

    thread = threading.Thread(target=run_flusher, name="view-flusher", daemon=True)
    thread.start()
    atexit.register(flush_pending_views, True)


def url_cache_get(key: str) -> dict[str, Any] | None:
    if config.url_cache_time <= 0:
        return None

    try:
        value = redis_get(key)
    except Exception as e:
        error(e)
        return None

    if isinstance(value, dict) and value:
        return value

    return None


def url_cache_set(key: str, value: dict[str, Any], expire: int | None = None) -> None:
    ttl = config.url_cache_time if expire is None else expire

    if ttl <= 0:
        return

    try:
        redis_save(key, value, ttl)
    except Exception as e:
        error(e)


def get_content_type(file: FileStorage) -> str:
    """Return a normalized MIME type, falling back to filename guessing for generic uploads."""
    ct = (file.content_type or "").split(";", 1)[0].strip().lower()

    if (not ct) or (ct == "application/octet-stream"):
        guessed = mimetypes.guess_type(file.filename or "")[0]

        if guessed:
            ct = guessed.lower()

    return ct


def is_media_file(what: str, file: FileStorage, ignore: list[str]) -> bool:
    ct = get_content_type(file)
    return ct.startswith(f"{what}/") and (not any(ct == f"{what}/{g}" for g in ignore))


def is_image_file(
    file: FileStorage, lossless: bool = False, ignore_gif: bool = False
) -> bool:
    # Copy so the config list is never mutated
    if lossless:
        ignore = list(config.magic_image_ignore)
    else:
        ignore = []

    if ignore_gif:
        ignore.append("gif")

    return is_media_file("image", file, ignore)


def is_audio_file(file: FileStorage, lossless: bool = False) -> bool:
    if lossless:
        ignore = config.magic_audio_ignore
    else:
        ignore = []

    return is_media_file("audio", file, ignore)


def is_video_file(file: FileStorage, lossless: bool = False) -> bool:
    if lossless:
        ignore = config.magic_video_ignore
    else:
        ignore = []

    return is_media_file("video", file, ignore)


def is_gif_file(file: FileStorage) -> bool:
    return get_content_type(file) == "image/gif"


def fix_filename(name: str) -> str:
    """Sanitize a pastebin filename and ensure it has a safe non-empty stem and extension."""
    if "." not in name:
        stem = clean_filename(name) or "paste"
        return f"{stem}.txt"

    split = name.rsplit(".", 1)
    stem = clean_filename(split[0]) or "paste"
    ext = clean_extension(split[1])

    if not ext:
        return f"{stem}.txt"

    return f"{stem}.{ext}"


def get_youtube_id(url: str) -> list[Any] | None:
    split = re.split(r"(vi\/|v%3D|v=|\/v\/|youtu\.be\/|\/embed\/|\/live\/)", url)

    if len(split) > 2:
        id_part = re.split(r"[^0-9a-z_-]", split[2], flags=re.IGNORECASE)[0]
    else:
        id_part = split[0]

    v_id = id_part if len(id_part) == 11 else ""
    list_match = re.search(r"(?:\?|&)(list=[0-9A-Za-z_-]+)", url)
    index_match = re.search(r"(?:\?|&)(index=[0-9]+)", url)

    if list_match:
        list_id = list_match.group(1).replace("list=", "")
    else:
        list_id = ""

    if list_id and (not v_id):
        index = 0

        if index_match:
            index = int(index_match.group(1).replace("index=", "")) - 1

        return ["list", [list_id, index]]

    if v_id:
        return ["video", v_id]

    return None


def is_youtube_url(url: str) -> bool:
    return is_url(url) and bool(get_youtube_id(url))


def is_url(s: str) -> bool:
    if (not isinstance(s, str)) or (not s):
        return False

    if len(s) > config.max_url_length:
        return False

    if any(c.isspace() for c in s) or any(c in s for c in ('"', "'", "<", ">")):
        return False

    parsed = urllib.parse.urlparse(s)

    if (parsed.scheme.lower() not in ("http", "https")) or (not parsed.netloc):
        return False

    return not s.endswith("]")


def get_youtube_info(url: str) -> tuple[str, str, bytes | None] | None:
    if not config.youtube_key:
        return None

    yt_info = get_youtube_id(url)

    if not yt_info:
        return None

    if yt_info[0] != "video":
        return None

    vid = yt_info[1]
    cache_key = f"{URL_CACHE_PREFIX}yt:{vid}"
    cached = url_cache_get(cache_key)

    if cached is not None:
        if cached.get("missing"):
            return None

        title = str(cached.get("title", ""))
        description = str(cached.get("description", ""))
        thumb_b64 = cached.get("thumbnail")
        thumbnail: bytes | None = None

        if isinstance(thumb_b64, str) and thumb_b64:
            try:
                thumbnail = base64.b64decode(thumb_b64)
            except Exception:
                thumbnail = None

        return title, description, thumbnail

    try:
        key = config.youtube_key
        api_url = "https://www.googleapis.com/youtube/v3/videos"
        api_url = f"{api_url}?id={vid}&key={key}&part=snippet"
        response = requests.get(api_url, timeout=5)

        if response.status_code == 200:
            data = response.json()

            if data.get("items"):
                snippet = data["items"][0]["snippet"]
                title = snippet.get("title", "")
                description = snippet.get("description", "")
                thumbnail = None
                thumbnails = snippet.get("thumbnails", {})
                thumbnail_url = None

                for quality in ["maxres", "high", "medium", "default"]:
                    if quality in thumbnails:
                        thumbnail_url = thumbnails[quality]["url"]
                        break

                if thumbnail_url:
                    thumb_fetch = fetch_public_url(
                        thumbnail_url,
                        max_bytes=MAX_CACHED_THUMBNAIL_BYTES,
                        max_seconds=MAX_URL_INFO_SECONDS,
                    )

                    thumbnail = thumb_fetch[1] if thumb_fetch else None

                thumb_payload = (
                    base64.b64encode(thumbnail).decode("ascii")
                    if thumbnail and (len(thumbnail) <= MAX_CACHED_THUMBNAIL_BYTES)
                    else None
                )

                url_cache_set(
                    cache_key,
                    {
                        "title": title,
                        "description": description,
                        "thumbnail": thumb_payload,
                    },
                )

                return title, description, thumbnail

            url_cache_set(
                cache_key,
                {"missing": True},
                expire=min(config.url_cache_time, 300),
            )
        else:
            return None
    except Exception:
        return None

    return None


def resolve_public_ip(url: str) -> str | None:
    """Resolve an http(s) URL's host and return an IP to connect to, or None if not public.

    SECURITY: Blocks SSRF. Every resolved address must be public, otherwise a URL
    like http://127.0.0.1:xxxx/ or http://169.254.169.254/ would make the server
    fetch internal services and leak their <title>/description into a public post.
    """

    try:
        parsed = urllib.parse.urlparse(url)

        if (parsed.scheme not in ("http", "https")) or (not parsed.hostname):
            return None

        infos = socket.getaddrinfo(parsed.hostname, parsed.port or None)

        if not infos:
            return None

        for info in infos:
            ip = ipaddress.ip_address(info[4][0])

            if (
                (not ip.is_global)
                or ip.is_multicast
                or ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_reserved
                or ip.is_unspecified
            ):
                return None

        return str(infos[0][4][0])
    except Exception:
        return None


def is_public_url(url: str) -> bool:
    return resolve_public_ip(url) is not None


def fetch_public_url(
    url: str,
    max_bytes: int,
    max_seconds: float,
    truncate: bool = False,
    allowed_types: tuple[str, ...] = (),
) -> tuple[str, bytes] | None:
    """GET a public URL with SSRF, size, and time limits and return (content_type, body).

    SECURITY: The host is resolved and vetted once, then the connection goes to that
    exact IP (sending the real Host header, SNI, and verifying the certificate for the
    hostname). Resolving again inside the HTTP client would let a DNS rebinding server
    answer the check with a public IP and the request with an internal one.
    Redirects are never followed, so a public URL can't bounce to an internal one.

    With truncate=True, hitting the byte/time cap returns the partial body instead of None.
    allowed_types (substrings) rejects other Content-Types before reading the body.
    """
    ip = resolve_public_ip(url)

    if not ip:
        return None

    parsed = urllib.parse.urlsplit(url)
    hostname = parsed.hostname or ""
    https = parsed.scheme == "https"
    port = parsed.port or (443 if https else 80)
    path = urllib.parse.urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
    host_header = parsed.netloc.rsplit("@", 1)[-1]
    timeout = urllib3.Timeout(connect=3, read=5)
    pool: urllib3.HTTPConnectionPool

    if https:
        pool = urllib3.HTTPSConnectionPool(
            ip,
            port,
            timeout=timeout,
            retries=False,
            cert_reqs="CERT_REQUIRED",
            ca_certs=certifi.where(),
            server_hostname=hostname,
            assert_hostname=hostname,
        )
    else:
        pool = urllib3.HTTPConnectionPool(ip, port, timeout=timeout, retries=False)

    try:
        response = pool.urlopen(
            "GET",
            path,
            headers={"Host": host_header, "User-Agent": URL_FETCH_USER_AGENT},
            redirect=False,
            preload_content=False,
        )

        try:
            if response.status != 200:
                return None

            ctype = (response.headers.get("Content-Type") or "").lower()

            if allowed_types and ctype and (not any(t in ctype for t in allowed_types)):
                return None

            buf = bytearray()
            deadline = time.monotonic() + max_seconds

            for chunk in response.stream(8192):
                if (len(buf) + len(chunk)) > max_bytes:
                    if not truncate:
                        return None

                    buf.extend(chunk[: max_bytes - len(buf)])
                    break

                buf.extend(chunk)

                if time.monotonic() > deadline:
                    if not truncate:
                        return None

                    break

            return ctype, bytes(buf)
        finally:
            response.release_conn()
    except Exception:
        return None
    finally:
        pool.close()


def decode_body(body: bytes, content_type: str) -> str:
    """Decode an HTTP body using the Content-Type charset (UTF-8 when missing or unknown)."""
    match = re.search(r"charset=[\"']?([\w.:-]+)", content_type, re.IGNORECASE)

    if match:
        try:
            return body.decode(match.group(1), errors="replace")
        except LookupError:
            pass

    return body.decode("utf-8", errors="replace")


def get_url_info(url: str) -> tuple[str, str] | None:
    try:
        url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()
        cache_key = f"{URL_CACHE_PREFIX}web:{url_hash}"
        cached = url_cache_get(cache_key)

        if cached is not None:
            return str(cached.get("title", "")), str(cached.get("description", ""))

        fetched = fetch_public_url(
            url,
            max_bytes=MAX_URL_INFO_BYTES,
            max_seconds=MAX_URL_INFO_SECONDS,
            truncate=True,
            allowed_types=("html", "xml", "text/"),
        )

        if not fetched:
            return None

        ctype, raw_body = fetched
        body = decode_body(raw_body, ctype)
        title = ""
        description = ""

        title_match = re.search(
            r"<title>(.*?)</title>", body, re.IGNORECASE | re.DOTALL
        )

        if title_match:
            title = single_line(unescape_html(title_match.group(1)))

        desc_match = re.search(
            r'<meta\s+name=["\']description["\']\s+content=["\'](.*?)["\']\s*/?>',
            body,
            re.IGNORECASE,
        )

        if not desc_match:
            desc_match = re.search(
                r'<meta\s+content=["\'](.*?)["\']\s+name=["\']description["\']\s*/?>',
                body,
                re.IGNORECASE,
            )

        if desc_match:
            description = unescape_html(desc_match.group(1)).strip()

        url_cache_set(cache_key, {"title": title, "description": description})
        return title, description
    except Exception:
        pass

    return None


def clean_description(s: str) -> str:
    return untab_string(clean_string(s, config.max_description_length, "multi"))


def clean_pastebin(s: str) -> str:
    return untab_string(s[: config.max_pastebin_length].rstrip())


def do_query(
    obj: Post | Reaction | User | ContactMessage, query: str, props: list[str]
) -> bool:
    if not query:
        return True

    for prop in props:
        if query in clean_query(getattr(obj, prop)):
            return True

    return False


def untab_string(s: str) -> str:
    s = s.replace("\t", "  ")
    lines = s.split("\n")

    if len(lines) <= 1:
        return s

    # Remove the common leading indentation (only when every non-blank line is indented)
    pos = -1

    for line in lines:
        if not line.strip():
            continue

        m = re.match(r"^\s+", line)

        if not m:
            return s

        n = len(m.group(0))

        if (pos == -1) or (n < pos):
            pos = n

    if pos <= 0:
        return s

    spaces = " " * pos
    return "\n".join(line.removeprefix(spaces) for line in lines)


def remove_metadata(path: Path, timeout: float = METADATA_TIMEOUT) -> None:
    """Strip embedded metadata from a file with exiftool using a bounded timeout."""
    cmd = [
        "exiftool",
        "-all=",  # Remove all metadata
        "-tagsfromfile",
        "@",  # Copy tags from the original file
        "-orientation",  # Preserve orientation
        "-rotation",  # Preserve rotation
        "-overwrite_original",  # Don't create backup files
        str(path),
    ]

    try:
        result = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        error(f"Error: exiftool timed out after {timeout}s")
        return

    if result.returncode != 0:
        stderr = result.stderr.strip()

        if (
            ("is not supported" not in stderr)
            and ("is not yet supported" not in stderr)
            and ("File is empty" not in stderr)
        ):
            error(f"Error: {stderr}")


def striplimit(s: str, n: int) -> str:
    return s.strip()[:n].strip()


def shuffle(items: Items) -> None:
    random.shuffle(items)


def read_archive(
    source: str | Path | bytes,
    filename: str,
    max_file_size: int = 10 * 1024 * 1024,
    max_total_size: int = 50 * 1024 * 1024,
    max_entries: int = 10_000,
    max_seconds: float = 10.0,
) -> list[tuple[str, bytes, int]] | None:
    lower_name = filename.lower()

    # Compare lowercased on both sides (".tar.Z" / ".tZ" could never match before)
    if not any(lower_name.endswith(ext.lower()) for ext in archive_extensions):
        return None

    try:
        # Select the appropriate libarchive reader
        if isinstance(source, bytes):
            reader = libarchive.memory_reader(source)
        else:
            file_path = Path(source)

            if not file_path.exists():
                return None

            reader = libarchive.file_reader(str(file_path))

        files_list: list[tuple[str, bytes, int]] = []
        total_bytes = 0
        num_entries = 0
        deadline = time.monotonic() + max_seconds

        with reader as archive:
            for entry in archive:
                # Count *every* entry (dirs + skipped ones too). Before, skipped
                # entries didn't count, so an archive with millions of oversized
                # or empty-dir entries would loop (and decompress) forever.
                num_entries += 1

                if num_entries > max_entries:
                    break

                if time.monotonic() > deadline:
                    break

                if len(files_list) >= config.max_archive_files:
                    break

                if total_bytes >= max_total_size:
                    break

                # Skip directories
                if entry.isdir:
                    continue

                entry_name = entry.name
                entry_size = entry.size or 0

                # Fast-fail if declared size is already over the limit
                if entry_size > max_file_size:
                    continue

                # Read file content safely with hard byte caps
                try:
                    chunks = bytearray()
                    exceeded = False
                    total_exceeded = False

                    for block in entry.get_blocks():
                        if len(chunks) + len(block) > max_file_size:
                            exceeded = True
                            break

                        if total_bytes + len(chunks) + len(block) > max_total_size:
                            total_exceeded = True
                            break

                        # A single huge entry (e.g. highly compressed zeros)
                        # can take a long time even under the byte caps
                        if time.monotonic() > deadline:
                            total_exceeded = True
                            break

                        chunks.extend(block)

                    if total_exceeded:
                        # Total budget is gone, no point in reading further entries
                        break

                    if exceeded:
                        continue

                    file_content = bytes(chunks)
                    total_bytes += len(file_content)
                    files_list.append((entry_name, file_content, len(file_content)))
                except Exception:
                    # If we can't read the content, skip this file
                    continue

        if not files_list:
            return None

        return files_list
    except Exception as e:
        error(e)
        return None


def resolve_page_size(
    page_size: str | int | None,
    *,
    admin: bool = False,
) -> tuple[int, str, bool, int]:
    """Resolve and clamp a requested page size against config defaults and limits.

    Returns (psize, normalized_page_size, is_default, max_size), where
    1 <= psize <= max_size.
    """

    raw_default: Any = config.admin_page_size if admin else config.list_page_size
    raw_max: Any = config.admin_max_page_size if admin else config.list_max_page_size

    if isinstance(raw_max, bool):
        max_size = 250
    else:
        try:
            max_size = int(raw_max)
        except (TypeError, ValueError):
            max_size = 250

    if max_size <= 0:
        max_size = 250

    if isinstance(raw_default, bool):
        default_size = 50
    else:
        try:
            default_size = int(raw_default)
        except (TypeError, ValueError):
            default_size = 50

    if default_size <= 0:
        default_size = 50

    default_size = min(default_size, max_size)

    raw = (
        ""
        if (page_size is None) or isinstance(page_size, bool)
        else str(page_size).strip().lower()
    )

    if (not raw) or (raw == "default"):
        psize = default_size
    else:
        try:
            psize = int(raw)
        except (TypeError, ValueError):
            psize = default_size

        if psize <= 0:
            psize = default_size
        else:
            psize = min(psize, max_size)

    return psize, str(psize), psize == default_size, max_size


def get_favicon() -> str:
    """Return the URL path for the active favicon, preferring the custom favicon if present."""
    now_mono = time.monotonic()
    raw_path = config.custom_favicon_path.strip()
    ts: float = FAVICON_CACHE["ts"]

    if (
        (ts <= 0.0)
        or (FAVICON_CACHE["path"] != raw_path)
        or ((now_mono - ts) > STATIC_ASSET_CACHE_TTL)
    ):
        if not raw_path:
            value = (
                "/static/img/custom_favicon.png"
                if DEFAULT_CUSTOM_FAVICON_PATH.is_file()
                else DEFAULT_FAVICON_URL
            )
        else:
            target = custom_favicon_file()

            if target.is_file():
                static_url = static_url_for(target)
                value = static_url if (static_url is not None) else "/custom_favicon"
            else:
                value = DEFAULT_FAVICON_URL

        FAVICON_CACHE["value"] = value
        FAVICON_CACHE["path"] = raw_path
        FAVICON_CACHE["ts"] = now_mono

    return str(FAVICON_CACHE["value"])
