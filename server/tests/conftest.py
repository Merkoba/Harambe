from __future__ import annotations

# Standard
import copy
import os
import sys
import tempfile
import time
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

# Libraries
import pytest
from flask.testing import FlaskClient
from limits import RateLimitItemPerMinute
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter
from werkzeug.security import generate_password_hash

# Ensure `server/` is importable and active as cwd before loading app modules.
SERVER_DIR = Path(__file__).resolve().parent.parent

if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

os.chdir(SERVER_DIR)


class FakePipeline:
    """In-memory Redis pipeline recording queued hash mutations."""

    def __init__(self, client: FakeRedis) -> None:
        self.client = client
        self.ops: list[tuple[str, tuple[Any, ...]]] = []

    def hincrby(self, name: str, key: str, amount: int = 1) -> FakePipeline:
        """Queue a hash integer increment."""
        self.ops.append(("hincrby", (name, key, amount)))
        return self

    def hset(self, name: str, key: str, value: Any) -> FakePipeline:
        """Queue a hash field assignment."""
        self.ops.append(("hset", (name, key, value)))
        return self

    def execute(self) -> list[Any]:
        """Run all queued operations and return their results."""
        results: list[Any] = []

        for op, args in self.ops:
            if op == "hincrby":
                results.append(self.client.hincrby(*args))
            elif op == "hset":
                results.append(self.client.hset(*args))

        self.ops.clear()
        return results


class FakeRedis:
    """Minimal in-memory Redis stand-in covering the subset used by the server."""

    def __init__(self) -> None:
        self.store: dict[str, tuple[bytes, float | None]] = {}
        self.hashes: dict[str, dict[str, bytes]] = {}

    def purge_if_expired(self, key: str) -> None:
        """Remove a key if its TTL deadline has passed."""
        entry = self.store.get(key)

        if entry is None:
            return

        _, expires_at = entry

        if (expires_at is not None) and (time.monotonic() >= expires_at):
            del self.store[key]

    def to_bytes(self, value: Any) -> bytes:
        """Normalize stored values to bytes like redis-py returns."""

        if isinstance(value, bytes):
            return value

        return str(value).encode("utf-8")

    def set(
        self,
        key: str,
        value: Any,
        ex: float | None = None,
        nx: bool = False,
    ) -> bool:
        """Store a value with optional expiry and NX semantics."""
        self.purge_if_expired(key)

        if nx and (key in self.store):
            return False

        expires_at = (time.monotonic() + float(ex)) if ex else None
        self.store[key] = (self.to_bytes(value), expires_at)
        return True

    def get(self, key: str) -> bytes | None:
        """Return the stored bytes for a key, or None if missing or expired."""
        self.purge_if_expired(key)
        entry = self.store.get(key)
        return entry[0] if entry is not None else None

    def getdel(self, key: str) -> bytes | None:
        """Atomically fetch and delete a key."""
        self.purge_if_expired(key)
        entry = self.store.pop(key, None)
        return entry[0] if entry is not None else None

    def delete(self, *keys: str) -> int:
        """Delete one or more string or hash keys."""
        removed = 0

        for key in keys:
            if key in self.store:
                del self.store[key]
                removed += 1

            if key in self.hashes:
                del self.hashes[key]
                removed += 1

        return removed

    def exists(self, key: str) -> int:
        """Return 1 if key exists and is not expired, otherwise 0."""
        self.purge_if_expired(key)
        return 1 if ((key in self.store) or (key in self.hashes)) else 0

    def incr(self, key: str, amount: int = 1) -> int:
        """Increment an integer string key and return the updated value."""
        raw = self.get(key)
        current = int(raw.decode("utf-8")) if raw is not None else 0
        updated = current + amount
        self.set(key, str(updated))
        return updated

    def hget(self, name: str, key: str) -> bytes | None:
        """Return a single field value from a hash."""
        bucket = self.hashes.get(name)

        if bucket is None:
            return None

        return bucket.get(str(key))

    def hmget(self, name: str, keys: list[str]) -> list[bytes | None]:
        """Return a list of field values from a hash."""
        bucket = self.hashes.get(name, {})
        return [bucket.get(str(k)) for k in keys]

    def hincrby(self, name: str, key: str, amount: int = 1) -> int:
        """Increment an integer field in a hash and return the new value."""
        bucket = self.hashes.setdefault(name, {})
        field = str(key)
        raw = bucket.get(field)
        current = int(raw.decode("utf-8")) if raw is not None else 0
        updated = current + amount
        bucket[field] = str(updated).encode("utf-8")
        return updated

    def hset(self, name: str, key: str, value: Any) -> int:
        """Set a field in a hash."""
        bucket = self.hashes.setdefault(name, {})
        field = str(key)
        is_new = field not in bucket
        bucket[field] = self.to_bytes(value)
        return 1 if is_new else 0

    def hgetall(self, name: str) -> dict[bytes, bytes]:
        """Return all field-value pairs from a hash."""
        bucket = self.hashes.get(name, {})
        return {k.encode("utf-8"): v for k, v in bucket.items()}

    def pipeline(self, transaction: bool = False) -> FakePipeline:
        """Create a fake pipeline bound to this instance."""
        del transaction
        return FakePipeline(self)

    def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> Any:
        """Emulate DRAIN_VIEWS_LUA used by utils.flush_pending_views."""
        del script

        if (numkeys == 2) and (len(keys_and_args) >= 2):
            pending_key = str(keys_and_args[0])
            dates_key = str(keys_and_args[1])
            pending_map = self.hashes.get(pending_key, {})
            dates_map = self.hashes.get(dates_key, {})
            pending_flat: list[bytes] = []

            for k, v in pending_map.items():
                pending_flat.append(k.encode("utf-8"))
                pending_flat.append(v)

            dates_flat: list[bytes] = []

            for k, v in dates_map.items():
                dates_flat.append(k.encode("utf-8"))
                dates_flat.append(v)

            if pending_flat:
                self.delete(pending_key, dates_key)

            return [pending_flat, dates_flat]

        return None


def init_test_db(db_file: Path) -> None:
    """Create all required SQLite tables and indexes at db_file."""
    database.db_path = str(db_file)
    connection = database.get_conn()
    conn, cursor = connection.tuple()

    try:
        cursor.execute("PRAGMA journal_mode = WAL;")

        for table in ("posts", "users", "reactions", "messages"):
            cursor.execute(
                f"create table if not exists {table} ({database.get_schema(table)})"
            )

        for cmds in database.indexes.values():
            for cmd in cmds:
                cursor.execute(cmd)

        conn.commit()
    finally:
        conn.close()


# Bootstrap modules against a throwaway SQLite DB and FakeRedis before importing `app`
# so `database.check_db()`, `get_secret_key()`, and `start_view_flusher()` never touch
# the real database, `.secret_key`, or live Redis.
# `utils` must be imported before `database` due to module-level circular imports.
import utils
import database
from config import config

BOOTSTRAP_DIR = tempfile.TemporaryDirectory(prefix="harambe_test_bootstrap_")
init_test_db(Path(BOOTSTRAP_DIR.name) / "bootstrap.sqlite3")
config.app_key = "test-secret-key-for-pytest-suite-only"
utils.redis_client = FakeRedis()  # type: ignore[assignment]
utils.start_view_flusher = lambda: None  # type: ignore[assignment]

import app as app_module
import post_procs
import user_procs

app_module.app.config["TESTING"] = True
app_module.limiter.enabled = False


def memory_decr_limit(
    limiter: FixedWindowRateLimiter,
    item: RateLimitItemPerMinute,
    key: str,
) -> None:
    """Decrement a MemoryStorage counter for auth attempt refunds during tests."""
    storage: Any = limiter.storage
    storage.decr(item.key_for(key))


def snapshot_config() -> dict[str, Any]:
    """Capture mutable config attributes so tests cannot leak config changes."""
    skip = {
        "reference",
        "path",
        "themes",
        "icons",
        "media_icons",
    }

    saved: dict[str, Any] = {}

    for attr in dir(config):
        if attr.startswith("_") or (attr in skip):
            continue

        val = getattr(config, attr)

        if callable(val):
            continue

        saved[attr] = copy.deepcopy(val)

    return saved


def restore_config(saved: dict[str, Any]) -> None:
    """Restore previously captured config attributes."""

    for attr, val in saved.items():
        setattr(config, attr, val)


def apply_test_config_defaults(files_dir: Path, samples_dir: Path) -> None:
    """Set deterministic config defaults independent of local config.toml overrides."""
    config.files_dir = str(files_dir)
    config.samples_dir = str(samples_dir)
    config.custom_banners_path = ""
    config.custom_favicon_path = ""
    config.custom_pages_path = ""
    config.replace_links = False
    config.custom_links_position = "bottom"
    config.captcha_enabled = False
    config.login_captcha_enabled = False
    config.register_captcha_enabled = False
    config.recover_captcha_enabled = False
    config.contact_captcha_enabled = False
    config.upload_captcha_enabled = False
    config.recover_captcha_items = 4
    config.recover_captcha_digits = 1
    config.recover_captcha_decoys = 4
    config.login_enabled = True
    config.otp_recover_enabled = True
    config.register_enabled = True
    config.register_code = ""
    config.web_upload_enabled = True
    config.api_upload_enabled = True
    config.public_posts = True
    config.allow_hotlinks = True
    config.allow_edit = True
    config.allow_delete = True
    config.allow_name_edit = True
    config.allow_password_edit = True
    config.list_enabled = True
    config.list_private = False
    config.reactions_enabled = True
    config.remove_metadata = False
    config.samples_enabled = True
    config.allow_same_hash = False
    config.allow_same_talk = False
    config.allow_same_value = False
    config.pastebin_enabled = True
    config.mark_private_posts = False
    config.view_delay = 0
    config.default_lister = True
    config.default_poster = True
    config.default_reacter = True
    config.default_mage = False
    config.default_apiuser = False
    config.default_privacy_lister = "public"
    config.default_privacy_non_lister = "private"
    config.max_size_user = 10
    config.requests_per_minute = 100
    config.auth_fails_per_user = 5
    config.auth_fails_per_ip = 20
    config.auth_fail_window = 15
    config.post_reaction_limit = 20
    config.max_user_reactions = 5
    config.max_posts = 1000
    config.max_storage = 1000
    config.show_overview = True
    config.contact_enabled = True
    config.inbox_max_messages = 100
    config.contact_rate_limit_hour = 20
    config.contact_min_message_length = 10
    config.contact_max_message_length = 5_000
    config.contact_max_subject_length = 150
    config.contact_max_contact_length = 150
    config.max_captcha_time = 180
    config.max_archive_files = 100
    config.version += 1


@pytest.fixture(autouse=True)
def isolated_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[FakeRedis, None, None]:
    """Isolate SQLite DB, upload/sample directories, Redis, rate limiters, and config per test."""
    saved_config = snapshot_config()
    files_dir = tmp_path / "files"
    samples_dir = tmp_path / "samples"
    files_dir.mkdir()
    samples_dir.mkdir()
    init_test_db(tmp_path / "test.sqlite3")
    apply_test_config_defaults(files_dir, samples_dir)
    fake_redis = FakeRedis()
    memory_limiter = FixedWindowRateLimiter(MemoryStorage())
    monkeypatch.setattr(utils, "redis_client", fake_redis)
    monkeypatch.setattr(user_procs, "get_auth_limiter", lambda: memory_limiter)
    monkeypatch.setattr(user_procs, "decr_limit", memory_decr_limit)
    monkeypatch.setitem(app_module.app.config, "USE_X_SENDFILE", False)
    app_module.limiter.enabled = False
    app_module.info_page_cache.clear()
    utils.invalidate_static_asset_caches()
    post_procs.invalidate_storage_cache()

    try:
        yield fake_redis
    finally:
        restore_config(saved_config)
        app_module.info_page_cache.clear()
        utils.invalidate_static_asset_caches()
        app_module.limiter.enabled = False


@pytest.fixture
def client() -> FlaskClient:
    """Return a fresh Flask test client for each test."""
    return app_module.app.test_client()


@pytest.fixture
def make_user() -> Callable[..., user_procs.User]:
    """Factory fixture that inserts a user into the isolated SQLite DB."""

    def factory(
        username: str = "alice",
        password: str = "secret123",
        *,
        admin: bool = False,
        name: str = "",
        rpm: int = 0,
        max_size: int = 0,
        reader: bool = True,
        mark: str = "",
        lister: bool = True,
        poster: bool = True,
        reacter: bool = True,
        mage: bool = False,
        apiuser: bool = False,
    ) -> user_procs.User:
        user_id = database.add_user(
            mode="add",
            username=username,
            password=generate_password_hash(password),
            admin=admin,
            name=name or username,
            rpm=rpm,
            max_size=max_size,
            reader=reader,
            mark=mark,
            lister=lister,
            poster=poster,
            reacter=reacter,
            mage=mage,
            apiuser=apiuser,
        )

        created = user_procs.get_user(user_id=user_id)
        assert created is not None
        return created

    return factory


@pytest.fixture
def login_as() -> Callable[[FlaskClient, user_procs.User], None]:
    """Authenticate a Flask test client as the given user via signed session cookie."""

    def helper(test_client: FlaskClient, user: user_procs.User) -> None:
        token = user_procs.session_token(user, str(app_module.app.secret_key))

        with test_client.session_transaction() as sess:
            sess["user_id"] = user.id
            sess["pw_token"] = token

    return helper


@pytest.fixture
def api_upload_url() -> str:
    """Return the configured API upload endpoint path."""
    endpoint = config.api_upload_endpoint.strip().lstrip("/")
    return f"/api/{endpoint}"


@pytest.fixture
def file_route_prefix() -> str:
    """Return the configured file download route prefix."""
    return f"/{config.file_path}"
