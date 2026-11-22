from __future__ import annotations

# Standard
import os
import mimetypes
from dataclasses import dataclass, asdict, InitVar
from pathlib import Path
from typing import Any

# Libraries
from flask import jsonify

# Modules
import utils
import database
import react_procs
from config import config
from database import Post as DbPost
from user_procs import User
from react_procs import Reaction


# SECURITY: `Post` is passed to templates, JSON serializers, search, and sort.
# `ip` is stored via an `InitVar` (not a dataclass field) and only populated
# when `admin=True` on `@admin_required` routes, so it can never leak via
# `asdict()` / `tojson`, public templates, or non-admin search/sort.
POST_SORT_FIELDS = {
    "id",
    "name",
    "sample_icon",
    "title",
    "post_title",
    "media_type",
    "media_type_str",
    "mtype",
    "size",
    "uploader",
    "uploader_str",
    "username",
    "date",
    "views",
    "num_reactions",
    "listed",
    "privacy",
}


def valid_post_sort(sort: str, admin: bool = False) -> str:
    parts = sort.split("_") if isinstance(sort, str) else []
    allowed = (POST_SORT_FIELDS | {"ip"}) if admin else POST_SORT_FIELDS

    if len(parts) >= 2:
        key = "_".join(parts[:-1])
        order = parts[-1]

        if (key in allowed) and (order in ("asc", "desc")):
            return sort

    return "date_asc"


@dataclass
class Post:
    @staticmethod
    def is_image(mtype: str) -> bool:
        return mtype.startswith("image/")

    @staticmethod
    def is_video(mtype: str) -> bool:
        return mtype.startswith("video/")

    @staticmethod
    def is_audio(mtype: str) -> bool:
        return mtype.startswith("audio/")

    @staticmethod
    def is_flash(mtype: str) -> bool:
        return mtype.startswith("application/") and ("flash" in mtype)

    @staticmethod
    def is_doc(mtype: str) -> bool:
        return mtype.startswith(("application/pdf", "application/epub"))

    @staticmethod
    def is_pdf(mtype: str) -> bool:
        return mtype.startswith("application/pdf")

    @staticmethod
    def is_text(mtype: str) -> bool:
        return mtype.startswith("text/") or (mtype == "application/json")

    @staticmethod
    def is_archive(mtype: str, file_path: str | None = None) -> bool:
        if not file_path:
            return False

        return any(file_path.endswith(ext) for ext in utils.archive_extensions)

    @staticmethod
    def is_talk(mtype: str) -> bool:
        return mtype == "mode/talk"

    @staticmethod
    def is_url(mtype: str) -> bool:
        return mtype == "mode/url"

    @staticmethod
    def check_media(
        mtype: str, obj: Post | None = None, file_path: str | None = None
    ) -> tuple[str, str, str]:
        media_type: str = ""
        sample_icon: str = ""

        if Post.is_text(mtype):
            media_type = "text"
            sample_icon = config.media_icons["text"]
        elif Post.is_image(mtype):
            media_type = "image"
            sample_icon = config.media_icons["image"]
        elif Post.is_video(mtype):
            media_type = "video"
            sample_icon = config.media_icons["video"]
        elif Post.is_audio(mtype):
            media_type = "audio"
            sample_icon = config.media_icons["audio"]
        elif Post.is_flash(mtype):
            media_type = "flash"
            sample_icon = config.media_icons["flash"]
        elif Post.is_doc(mtype):
            media_type = "doc"
            sample_icon = config.media_icons["doc"]
        elif Post.is_talk(mtype):
            media_type = "talk"
            sample_icon = config.media_icons["talk"]
        elif Post.is_url(mtype):
            media_type = "url"
            sample_icon = config.media_icons["url"]
        elif Post.is_archive(mtype, file_path):
            media_type = "zip"
            sample_icon = config.media_icons["zip"]
        else:
            media_type = "unknown"
            sample_icon = config.media_icons["any"]

        media_type_str = media_type
        media_type_raw = media_type

        if media_type_raw == "unknown":
            media_type_raw = ""

        if obj:
            if media_type:
                media_type_str = media_type_raw or obj.ext or "?"
                obj.media_type = media_type
                obj.media_type_str = media_type_str

            if sample_icon:
                obj.sample_icon = sample_icon

        return media_type, sample_icon, media_type_str

    id: int
    user_id: int
    name: str
    ext: str
    full: str
    original: str
    original_full: str
    date: int
    date_1: str
    date_2: str
    date_3: str
    ago: str
    size: int
    size_str: str
    title: str
    views: int
    username: str
    uploader: str
    mtype: str
    show: str
    listed: bool
    listed_str: str
    post_title: str
    reactions: list[Reaction]
    num_reactions: int
    uploader_str: str
    mtype_str: str
    image_embed: bool
    video_embed: bool
    audio_embed: bool
    flash_embed: bool
    iframe_embed: bool
    markdown_embed: bool
    zip_embed: bool
    last_reaction: str
    last_reaction_uploader: str
    file_hash: str
    text: str
    privacy: str
    privacy_str: str
    description: str
    value: str
    has_url: bool
    youtube_id: str
    media_type: str = ""
    media_type_str: str = ""
    sample_icon: str = ""
    _ip: InitVar[str] = ""

    def __post_init__(self, _ip: str) -> None:
        self._ip_value = _ip

    @property
    def ip(self) -> str:
        return self._ip_value


def get_full_name(dbpost: DbPost) -> str:
    if dbpost.ext:
        return f"{dbpost.name}.{dbpost.ext}"

    return dbpost.name


def get_original_name(original: str, dbpost: DbPost) -> str:
    full = utils.clean_filename(original).lower()

    if dbpost.ext:
        full = f"{full}.{dbpost.ext}"

    return full


SAMPLE_EXTS = ("jpg", "mp3", "txt", "png", "webp", "gif")
POST_CACHE_TTL = 120
POST_MISS_TTL = 30
REFRESH_CACHE_TTL = 60
REFRESH_MISS_TTL = 15
FILE_CACHE_TTL = 300
FILE_MISS_TTL = 30
SAMPLE_CACHE_TTL = 300
SAMPLE_MISS_TTL = 30
MAX_CACHED_POST_TEXT_BYTES = 256 * 1024


def make_post(
    post: DbPost,
    now: int,
    all_data: bool = False,
    include_ip: bool = False,
    load_text: bool = True,
) -> Post:
    name = post.name
    ext = post.ext
    full = get_full_name(post)
    title = utils.unescape_html(post.title)
    date = post.date
    size = post.size
    views = post.views
    mtype = post.mtype
    username = post.author.username if post.author else "Anon"
    uploader = post.author.name if post.author else "Anon"
    lister = post.author.lister if post.author else False
    listed = (post.privacy == "public") and lister
    otl = config.original_title_length
    original = post.original or title[:otl].strip() or post.name
    original_full = get_original_name(original, post)
    ago = utils.time_ago(date, now)
    date_1 = utils.nice_date(date, "date")
    date_2 = utils.nice_date(date, "time")
    date_3 = utils.nice_date(date)
    size_str = utils.get_size(size)
    listed_str = "Yes" if listed else "No"
    post_title = title or original or name
    uploader_str = uploader or "Anon"
    mtype_str = mtype or ext or "?"
    num_reactions = post.num_reactions
    privacy = post.privacy
    privacy_str = "Public" if privacy == "public" else "Private"
    lister_str = "Lister" if lister else "Not Lister"
    privacy_str += f" | {lister_str}"

    if all_data:
        description = post.description
    else:
        description = utils.striplimit(post.description, 280)

    value = post.value

    if post.reactions:
        lrp = post.reactions[-1]
        last_reaction = lrp.value

        if lrp.author:
            last_reaction_uploader = lrp.author.name
        else:
            last_reaction_uploader = ""
    else:
        last_reaction = ""
        last_reaction_uploader = ""

    if all_data:
        reactions = [react_procs.make_reaction(r, now) for r in post.reactions]
        reactions.sort(key=lambda x: x.date, reverse=False)
    else:
        reactions = []

    show = f"{name} {ext}".strip()

    def embed_size(mtype: str) -> bool:
        max_size = int(getattr(config, f"embed_max_size_{mtype}"))

        if max_size <= 0:
            return True

        return size <= (max_size * 1_000_000)

    image_embed = Post.is_image(mtype) and embed_size("image")
    video_embed = Post.is_video(mtype) and embed_size("video")
    audio_embed = Post.is_audio(mtype) and embed_size("audio")
    flash_embed = Post.is_flash(mtype) and embed_size("flash")
    iframe_embed = Post.is_pdf(mtype) and embed_size("pdf")
    is_text = Post.is_text(mtype)
    is_doc = Post.is_doc(mtype)

    if is_text:
        markdown_embed = ("markdown" in mtype) and embed_size("markdown")
    else:
        markdown_embed = False

    # Use libarchive to check if it's actually an archive
    file_path = str(utils.files_dir() / full) if full else None
    zip_embed = Post.is_archive(mtype, file_path)
    file_hash = post.file_hash
    text = ""

    if (
        all_data
        and load_text
        and (not is_doc)
        and (not Post.is_image(mtype))
        and (not Post.is_video(mtype))
        and (not Post.is_audio(mtype))
        and (not Post.is_flash(mtype))
        and (not Post.is_talk(mtype))
    ):
        if Post.is_url(mtype) and post.value:
            text = post.value
        else:
            text_file: Path | None = None

            if zip_embed:
                candidate = utils.samples_dir() / f"{name}.txt"

                if candidate.is_file():
                    text_file = candidate
            else:
                if is_text:
                    candidate = utils.files_dir() / full

                    if candidate.is_file():
                        text_file = candidate

                if not text_file:
                    candidate = utils.files_dir() / f"{name}.txt"

                    if candidate.is_file():
                        text_file = candidate

                if not text_file:
                    candidate = utils.samples_dir() / f"{name}.txt"

                    if candidate.is_file():
                        text_file = candidate

            if text_file:
                max_bytes = config.embed_max_size_text * 1024 * 1024

                with text_file.open("r", encoding="utf-8", errors="replace") as f:
                    text = f.read(max_bytes) if max_bytes > 0 else f.read()

    has_url = utils.is_url(text)
    youtube_id = ""

    if has_url:
        yt_info = utils.get_youtube_id(text)

        if yt_info and (yt_info[0] == "video"):
            youtube_id = yt_info[1]

    obj = Post(
        post.id,
        post.user,
        name,
        ext,
        full,
        original,
        original_full,
        date,
        date_1,
        date_2,
        date_3,
        ago,
        size,
        size_str,
        title,
        views,
        username,
        uploader,
        mtype,
        show,
        listed,
        listed_str,
        post_title,
        reactions,
        num_reactions,
        uploader_str,
        mtype_str,
        image_embed,
        video_embed,
        audio_embed,
        flash_embed,
        iframe_embed,
        markdown_embed,
        zip_embed,
        last_reaction,
        last_reaction_uploader,
        file_hash,
        text,
        privacy,
        privacy_str,
        description,
        value,
        has_url,
        youtube_id,
        _ip=post.ip if include_ip else "",
    )

    Post.check_media(obj.mtype, obj, file_path)
    return obj


POST_SQL_SORT_COLS = {
    "id": "p.id",
    "name": "p.name",
    "title": "p.title",
    "mtype": "p.mtype",
    "size": "p.size",
    "date": "p.date",
    "privacy": "p.privacy",
    "ip": "p.ip",
    "username": "u.username",
    "uploader": "u.name",
}


def get_postlist(
    user_id: int | None = None,
    full_reactions: bool = False,
    only_public: bool = False,
    only_listed: bool = False,
    include_ip: bool = False,
    include_reactions: bool = True,
    include_last_reaction: bool = True,
    include_pending_views: bool = True,
) -> list[Post]:
    now = utils.now()

    posts = database.get_posts(
        user_id=user_id,
        full_reactions=full_reactions,
        only_public=only_public,
        only_listed=only_listed,
        include_reactions=include_reactions,
        include_last_reaction=include_last_reaction,
        include_pending_views=include_pending_views,
    )

    return [make_post(post, now, include_ip=include_ip) for post in posts]


def parse_sort_parts(sort: str, different: set[str]) -> tuple[str, bool]:
    parts = sort.split("_")
    key = "_".join(parts[:-1])
    order = parts[-1]
    descending = (key in different) ^ (order == "desc")
    return key, descending


def get_posts(
    page: int = 1,
    page_size: str = "default",
    query: str = "",
    sort: str = "date_asc",
    max_posts: int = 0,
    user_id: int | None = None,
    only_listed: bool = False,
    media_type: str | None = None,
    random: bool = False,
    admin: bool = False,
) -> tuple[list[Post], str, bool]:
    page = max(1, page)
    psize = 0

    if page_size == "default":
        psize = config.admin_page_size
    elif page_size == "all":
        pass  # Don't slice later
    else:
        try:
            psize = int(page_size)
        except (TypeError, ValueError):
            psize = config.admin_page_size

        if psize <= 0:
            psize = config.admin_page_size

    query = utils.decode(query)
    query = utils.clean_query(query)
    safe_sort = valid_post_sort(sort, admin=admin)
    sort_key, sort_desc = parse_sort_parts(safe_sort, {"date"})

    # Fast path: filter, sort, and paginate directly in SQL when no free-text query
    # or Python-only sort/media filter is active, hydrating only the current page.
    if (
        (not query)
        and (not random)
        and (sort_key in POST_SQL_SORT_COLS)
        and (database.media_type_sql_condition(media_type) is not None)
    ):
        offset = (page - 1) * psize if psize > 0 else 0
        db_posts, total_count, total_size = database.get_posts_page(
            limit=psize,
            offset=offset,
            sort_col=POST_SQL_SORT_COLS[sort_key],
            descending=sort_desc,
            user_id=user_id,
            only_listed=only_listed,
            media_type=media_type,
            max_posts=max_posts,
        )

        now = utils.now()
        page_posts = [make_post(p, now, include_ip=admin) for p in db_posts]
        total_size_str = utils.get_size(total_size)
        total_str = f"{total_size_str} ({total_count})"
        effective_total = min(total_count, max_posts) if max_posts > 0 else total_count
        has_next_page = (psize > 0) and ((offset + psize) < effective_total)
        return page_posts, total_str, has_next_page

    # Fallback path for search queries, random order, or Python-computed sorts.
    # Avoid fetching last_reactions (and reaction counts / pending views unless sorted on)
    # for the entire table; hydrate them only for the final page slice.
    need_counts_all = (not random) and (sort_key == "num_reactions")
    need_pending_all = (not random) and (sort_key == "views")
    now = utils.now()
    db_all = database.get_posts(
        user_id=user_id,
        only_listed=only_listed,
        include_reactions=need_counts_all,
        include_last_reaction=False,
        include_pending_views=need_pending_all,
    )

    matched: list[tuple[Post, DbPost]] = []
    total_size = 0

    for db_post in db_all:
        post = make_post(db_post, now, include_ip=admin)

        if only_listed and (not post.listed):
            continue

        props = [
            "username",
            "full",
            "original",
            "title",
            "uploader",
            "date_3",
            "size_str",
            "mtype",
            "uploader_str",
            "ago",
            "listed_str",
            "privacy_str",
            "description",
            "value",
        ]

        if admin:
            props.append("ip")

        if not utils.do_query(post, query, props):
            continue

        if media_type not in [None, "all"]:
            mtype = post.media_type
            mtypes = [media_type]

            if media_type == "text":
                mtypes.append("markdown")

            if mtype not in mtypes:
                continue

        total_size += post.size
        matched.append((post, db_post))

    total_size_str = utils.get_size(total_size)
    total_str = f"{total_size_str} ({len(matched)})"

    if random:
        import random as py_random

        py_random.shuffle(matched)
    else:
        matched.sort(key=lambda pair: getattr(pair[0], sort_key), reverse=sort_desc)

    if max_posts > 0:
        matched = matched[:max_posts]

    if psize > 0:
        start_index = (page - 1) * psize
        end_index = start_index + psize
        has_next_page = end_index < len(matched)
        page_slice = matched[start_index:end_index]
    else:
        has_next_page = False
        page_slice = matched

    page_db_posts = [pair[1] for pair in page_slice]

    if page_db_posts:
        database.hydrate_posts_metadata(
            page_db_posts,
            include_counts=not need_counts_all,
            include_last=True,
            include_pending=not need_pending_all,
        )

        result_posts = [make_post(p, now, include_ip=admin) for p in page_db_posts]
    else:
        result_posts = []

    return result_posts, total_str, has_next_page


def get_post(
    post_id: int | None = None,
    name: str | None = None,
    full: bool = False,
    increase: bool = False,
    full_reactions: bool = False,
    load_text: bool = True,
    extra: bool = True,
    pending_out: dict[int, int] | None = None,
) -> Post | None:
    if (not post_id) and (not name):
        return None

    names: list[str] | None = None

    if name:
        names = [name]

    posts = database.get_posts(
        post_id=post_id,
        names=names,
        extra=extra,
        full_reactions=full_reactions,
        increase=increase,
        pending_out=pending_out,
    )

    post = posts[0] if posts else None

    if post:
        return make_post(post, utils.now(), full, load_text=load_text)

    return None


def post_cache_key(name: str, epoch: str | None = None) -> str:
    ep = utils.get_cache_epoch() if epoch is None else epoch
    return f"{utils.POST_CACHE_PREFIX}{ep}:{name}"


def refresh_cache_key(post_id: int, epoch: str | None = None) -> str:
    ep = utils.get_cache_epoch() if epoch is None else epoch
    return f"{utils.REFRESH_CACHE_PREFIX}{ep}:{post_id}"


def file_cache_key(name: str, epoch: str | None = None) -> str:
    ep = utils.get_cache_epoch() if epoch is None else epoch
    return f"{utils.FILE_CACHE_PREFIX}{ep}:{name}"


def sample_cache_key(name: str, epoch: str | None = None) -> str:
    ep = utils.get_cache_epoch() if epoch is None else epoch
    return f"{utils.SAMPLE_CACHE_PREFIX}{ep}:{name}"


def invalidate_post_cache(post_id: int | None = None, name: str | None = None) -> None:
    if post_id and (not name):
        name = database.get_post_name_by_id(post_id)

    epoch = utils.get_cache_epoch()
    keys: list[str] = []

    if name:
        keys.append(post_cache_key(name, epoch))
        keys.append(file_cache_key(name, epoch))
        keys.append(sample_cache_key(name, epoch))

    if post_id:
        keys.append(refresh_cache_key(post_id, epoch))

    if keys:
        utils.cache_delete(*keys)


def post_to_cache_dict(post: Post) -> dict[str, Any]:
    data = asdict(post)
    data["reactions"] = [r.to_dict() for r in post.reactions]
    return data


def post_from_cache_dict(data: dict[str, Any], now: int) -> Post | None:
    try:
        raw_reactions = data.get("reactions") or []
        reactions: list[Reaction] = []

        for item in raw_reactions:
            if not isinstance(item, dict):
                continue

            r_dict = dict(item)
            r_dict["ago"] = utils.time_ago(int(r_dict.get("date", 0)), now)
            reactions.append(Reaction(**r_dict))

        p_dict = dict(data)
        p_dict["reactions"] = reactions
        p_dict["ago"] = utils.time_ago(int(p_dict.get("date", 0)), now)
        return Post(**p_dict)
    except Exception as e:
        utils.error(e)
        return None


def get_post_cached(name: str, increase: bool = True) -> Post | None:
    if not name:
        return None

    cache_key = post_cache_key(name)
    cached = utils.cache_get_json(cache_key)

    if isinstance(cached, dict):
        if cached.get("missing"):
            return None

        raw_post = cached.get("post")

        if isinstance(raw_post, dict):
            post = post_from_cache_dict(raw_post, utils.now())

            if post is not None:
                cur_pending: int | None = None

                if increase:
                    recorded, cur_pending = utils.record_post_view_with_pending(post.id)

                    if recorded is None:
                        database.increase_post_views(post.id)
                        post.views += 1
                        cur_pending = 0

                if cur_pending is None:
                    cur_pending = utils.get_pending_views(post.id)

                cached_pending = int(cached.get("cached_pending", 0))

                if cur_pending > cached_pending:
                    post.views += cur_pending - cached_pending

                return post

    pending_map: dict[int, int] = {}
    post = get_post(
        name=name,
        full=True,
        increase=increase,
        full_reactions=True,
        pending_out=pending_map,
    )

    if not post:
        utils.cache_set_json(cache_key, {"missing": True}, POST_MISS_TTL)
        return None

    if len(post.text) <= MAX_CACHED_POST_TEXT_BYTES:
        utils.cache_set_json(
            cache_key,
            {
                "post": post_to_cache_dict(post),
                "cached_pending": pending_map.get(post.id, 0),
            },
            POST_CACHE_TTL,
        )

    return post


def get_file_info(name: str) -> tuple[int, str, str] | None:
    if not name:
        return None

    cache_key = file_cache_key(name)
    cached = utils.cache_get_json(cache_key)

    if isinstance(cached, dict):
        if cached.get("missing"):
            return None

        pid = cached.get("id")
        full = cached.get("full")
        privacy = cached.get("privacy")

        if isinstance(pid, int) and isinstance(full, str) and isinstance(privacy, str):
            return pid, full, privacy

    info = database.get_post_file_info(name)

    if not info:
        utils.cache_set_json(cache_key, {"missing": True}, FILE_MISS_TTL)
        return None

    pid, full, privacy = info

    utils.cache_set_json(
        cache_key,
        {"id": pid, "full": full, "privacy": privacy},
        FILE_CACHE_TTL,
    )

    return info


def get_next_post(post_id: int, user_id: int | None = None) -> Post | None:
    db_post = database.get_next_post(post_id, user_id=user_id)

    if db_post:
        return make_post(db_post, utils.now())

    return None


def get_next_post_by_type(
    post_type: str, post_id: int, user_id: int | None = None
) -> Post | None:
    func = getattr(database, f"get_next_{post_type}_post")
    db_post = func(post_id, user_id=user_id)

    if db_post:
        return make_post(db_post, utils.now())

    return None


def get_random_post(used_ids: list[int], user_id: int | None = None) -> Post | None:
    db_post = database.get_random_post(used_ids, user_id=user_id)

    if db_post:
        return make_post(db_post, utils.now())

    return None


def get_random_post_by_type(
    post_type: str, ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    func = getattr(database, f"get_random_{post_type}_post")
    db_post = func(ignore_ids, user_id=user_id)

    if db_post:
        return make_post(db_post, utils.now())

    return None


def parse_post_ids(ids: list[Any]) -> list[int]:
    clean: list[int] = []
    seen: set[int] = set()

    for raw_id in ids:
        if isinstance(raw_id, bool):
            continue

        try:
            pid = int(raw_id)
        except (TypeError, ValueError):
            continue

        if (pid > 0) and (pid not in seen):
            seen.add(pid)
            clean.append(pid)

    return clean


def do_delete_db_post(db_post: DbPost) -> None:
    if not config.allow_delete:
        return

    database.delete_post(db_post.id)
    try_delete_file(get_full_name(db_post))
    delete_sample(db_post.name)
    invalidate_post_cache(post_id=db_post.id, name=db_post.name)
    invalidate_storage_cache()


def delete_posts(ids: list[int]) -> tuple[str, int]:
    if not ids:
        return utils.bad("Post ids were not provided")

    clean_ids = parse_post_ids(ids)

    if not clean_ids:
        return utils.bad("Post ids were not provided")

    posts_map = database.get_posts_by_ids(clean_ids)

    for post_id in clean_ids:
        db_post = posts_map.get(post_id)

        if db_post:
            do_delete_db_post(db_post)

    return utils.ok("Post deleted successfully")


def delete_post(post_id: int, user: User) -> tuple[str, int]:
    if not post_id:
        return utils.bad("Post id was not provided")

    if (not user.admin) and (not config.allow_edit):
        return utils.bad("Editing is disabled")

    clean_ids = parse_post_ids([post_id])

    if not clean_ids:
        return utils.bad("Post not found")

    db_post = database.get_posts_by_ids(clean_ids).get(clean_ids[0])

    if not db_post:
        return utils.bad("Post not found")

    if (not user.admin) and (db_post.user != user.id):
        return utils.bad("You are not the uploader")

    do_delete_db_post(db_post)
    return utils.ok("Post deleted successfully")


def do_delete_post(post: Post) -> None:
    if not config.allow_delete:
        return

    if not post:
        return

    database.delete_post(post.id)
    file_name = post.full
    try_delete_file(file_name)
    delete_sample(post.name)
    invalidate_post_cache(post_id=post.id, name=post.name)
    invalidate_storage_cache()


def delete_sample(name: str) -> None:
    if not utils.valid_file_name(name):
        return

    samples_dir = utils.samples_dir()

    for ext in SAMPLE_EXTS:
        candidate = samples_dir / f"{name}.{ext}"

        if candidate.is_file():
            try_delete_file(candidate.name, "sample")
            break

    utils.cache_delete(sample_cache_key(name))


# Be extra careful with this function!
def try_delete_file(file_name: str, kind: str = "file") -> None:
    if not file_name:
        return

    if file_name.startswith("."):
        return

    if not utils.valid_file_name(file_name):
        return

    if kind == "file":
        rootdir = utils.files_dir()
    elif kind == "sample":
        rootdir = utils.samples_dir()
    else:
        return

    if not utils.check_dir(str(rootdir)):
        return

    path = rootdir / file_name
    file = Path(path)

    if file.exists() and file.is_file():
        file.unlink()


def delete_all_posts() -> tuple[str, int]:
    database.delete_all_posts()
    database.delete_all_reactions()
    delete_all_files()
    utils.bump_cache_epoch()
    invalidate_storage_cache()
    return utils.ok("All posts deleted")


def delete_all_files() -> None:
    fd = utils.files_dir()

    if not utils.check_dir(str(fd)):
        return

    for _, _, filenames in os.walk(fd):
        for name in filenames:
            try_delete_file(name)

    sd = utils.samples_dir()

    if not utils.check_dir(str(sd)):
        return

    for _, _, filenames in os.walk(sd):
        for name in filenames:
            try_delete_file(name, "sample")


STORAGE_CACHE_KEY = "storage:usage"
STORAGE_CACHE_TTL = 300


def scan_dir_files(directory: Path) -> list[tuple[Path, int, float]]:
    entries: list[tuple[Path, int, float]] = []

    if not directory.is_dir():
        return entries

    stack: list[Path] = [directory]

    while stack:
        current = stack.pop()

        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            st = entry.stat(follow_symlinks=False)
                            entries.append((Path(entry.path), st.st_size, st.st_mtime))
                    except OSError:
                        continue
        except OSError:
            continue

    return entries


def scan_dir_size(directory: Path) -> int:
    total = 0

    if not directory.is_dir():
        return total

    stack: list[Path] = [directory]

    while stack:
        current = stack.pop()

        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue

    return total


def invalidate_storage_cache() -> None:
    utils.cache_delete(STORAGE_CACHE_KEY)


# Remove old files if limits are exceeded
def check_storage(incoming_size: int = 0) -> None:
    max_posts = config.max_posts
    max_storage = config.get_max_storage()

    now = utils.now()
    cached = utils.cache_get_json(STORAGE_CACHE_KEY)

    if isinstance(cached, dict):
        c_files = cached.get("files")
        c_size = cached.get("size")
        scanned_at = cached.get("scanned_at")

        if (
            isinstance(c_files, int)
            and isinstance(c_size, int)
            and isinstance(scanned_at, int)
            and ((now - scanned_at) < STORAGE_CACHE_TTL)
        ):
            if ((c_files + 1) <= max_posts) and (
                (c_size + incoming_size) <= max_storage
            ):
                remaining_ttl = max(1, STORAGE_CACHE_TTL - (now - scanned_at))

                utils.cache_set_json(
                    STORAGE_CACHE_KEY,
                    {
                        "files": c_files + 1,
                        "size": c_size + max(0, incoming_size),
                        "scanned_at": scanned_at,
                    },
                    remaining_ttl,
                )

                return

    directory = utils.files_dir()
    files = scan_dir_files(directory)
    total_files = len(files)
    total_size = sum(item[1] for item in files)

    sd = utils.samples_dir()

    if utils.check_dir(str(sd)):
        total_size += scan_dir_size(sd)

    def exceeds() -> bool:
        return (total_files + 1 > max_posts) or (
            (total_size + incoming_size) > max_storage
        )

    if exceeds():
        files.sort(key=lambda x: x[2])

        while exceeds():
            if not files:
                break

            oldest_file = files.pop(0)
            total_files -= 1
            total_size -= oldest_file[1]
            name = oldest_file[0].name.split(".")[0]
            post = get_post(name=name)

            if post:
                sample_file = get_sample(post.name)

                if sample_file and sample_file.exists():
                    total_size -= sample_file.stat().st_size

                do_delete_post(post)
            else:
                try_delete_file(oldest_file[0].name)
                delete_sample(name)

    utils.cache_set_json(
        STORAGE_CACHE_KEY,
        {
            "files": total_files + 1,
            "size": max(0, total_size) + max(0, incoming_size),
            "scanned_at": utils.now(),
        },
        STORAGE_CACHE_TTL,
    )


def fetch_editable_posts(ids: list[int], user: User) -> tuple[bool, str, list[DbPost]]:
    clean_ids = parse_post_ids(ids)

    if not clean_ids:
        return False, "Missing ids", []

    if (not user.admin) and (not config.allow_edit):
        return False, "You can't edit this", []

    posts_map = database.get_posts_by_ids(clean_ids)
    ordered: list[DbPost] = []

    for post_id in clean_ids:
        db_post = posts_map.get(post_id)

        if not db_post:
            if not user.admin:
                return False, "You can't edit this", []

            return False, "Post not found", []

        if (not user.admin) and (db_post.user != user.id):
            return False, "You can't edit this", []

        ordered.append(db_post)

    return True, "", ordered


def edit_post_title(ids: list[int], title: str, user: User) -> tuple[str, int]:
    if not ids:
        return utils.bad("Missing ids")

    title = utils.unescape_html(title).strip()

    if not title:
        return utils.bad("Missing title")

    if utils.is_url(title, True):
        return utils.bad("Title can't be a URL")

    if len(title) > config.max_title_length:
        return utils.bad("Title is too long")

    ok, err, posts = fetch_editable_posts(ids, user)

    if not ok:
        return utils.bad(err)

    database.edit_posts_title([p.id for p in posts], title)

    for post in posts:
        invalidate_post_cache(post_id=post.id, name=post.name)

    return utils.ok("Title updated", {"title": title})


def edit_post_description(
    ids: list[int], description: str, user: User
) -> tuple[str, int]:
    if not ids:
        return utils.bad("Missing ids")

    description = utils.clean_description(description)

    if len(description) > config.max_description_length:
        return utils.bad("Description is too long")

    ok, err, posts = fetch_editable_posts(ids, user)

    if not ok:
        return utils.bad(err)

    for post in posts:
        if (not description) and (post.mtype == "mode/talk"):
            return utils.bad("Description can't be empty")

    database.edit_posts_description([p.id for p in posts], description)

    for post in posts:
        invalidate_post_cache(post_id=post.id, name=post.name)

    return utils.ok("Description updated", {"description": description})


def edit_post_filename(ids: list[int], filename: str, user: User) -> tuple[str, int]:
    if not ids:
        return utils.bad("Missing ids")

    if not isinstance(filename, str):
        return utils.bad("Invalid filename")

    filename = utils.clean_full_filename(filename)

    if not filename:
        return utils.bad("Filename can't be empty")

    if len(filename) > config.max_filename_length:
        return utils.bad("Filename is too long")

    ok, err, posts = fetch_editable_posts(ids, user)

    if not ok:
        return utils.bad(err)

    split = utils.ext_split(filename)
    original = split[0]
    ext = split[1] if len(split) > 1 else ""

    if not original:
        return utils.bad("Filename can't be empty")

    for post in posts:
        new_mtype: str | None = None

        if ext:
            mtype, _ = mimetypes.guess_type(filename)
            mtype = mtype or "text/plain"

            if mtype and (mtype != post.mtype):
                new_mtype = mtype

        # SECURITY: On-disk files are keyed by `<post.name>.<ext>`, never by
        # `post.original`. Only rename the post's own `<post.name>.<old_ext>`
        # file when its extension actually changes.
        if ext and (ext != post.ext):
            old_full = get_full_name(post)
            new_full = f"{post.name}.{ext}"

            if not rename_file(old_full, new_full):
                return utils.bad("Could not rename file")

        database.edit_post_file_fields(
            post.id,
            original=original or None,
            ext=ext or None,
            mtype=new_mtype,
        )

        invalidate_post_cache(post_id=post.id, name=post.name)

    final_ext = ext or (posts[0].ext if posts else "")
    final_original = original or (posts[0].original if posts else "")
    final_full = (
        f"{final_original}.{final_ext}" if (final_original and final_ext) else filename
    )

    return utils.ok(
        "Filename updated",
        {"original": final_original, "original_full": final_full, "ext": final_ext},
    )


def edit_post_privacy(ids: list[int], privacy: str, user: User) -> tuple[str, int]:
    if not ids:
        return utils.bad("Missing ids")

    if privacy not in ["public", "private"]:
        return utils.bad("Invalid privacy setting")

    ok, err, posts = fetch_editable_posts(ids, user)

    if not ok:
        return utils.bad(err)

    database.edit_posts_privacy([p.id for p in posts], privacy)

    for post in posts:
        invalidate_post_cache(post_id=post.id, name=post.name)

    return utils.ok("Privacy updated")


def get_latest_post(user_id: int | None = None) -> Post | None:
    post = database.get_latest_post(user_id=user_id)

    if post:
        return make_post(post, utils.now(), False)

    return None


def get_latest_post_by_type(post_type: str, user_id: int | None = None) -> Post | None:
    func = getattr(database, f"get_latest_{post_type}_post")
    db_post = func(user_id=user_id)

    if db_post:
        return make_post(db_post, utils.now())

    return None


def get_post_update(post_id: int, name: str = "") -> tuple[bool, dict[str, Any]]:
    if isinstance(post_id, bool):
        return False, {}

    try:
        pid = int(post_id)
    except (TypeError, ValueError):
        return False, {}

    if (pid <= 0) or (not isinstance(name, str)):
        return False, {}

    clean_name = name.strip()

    if not clean_name:
        return False, {}

    cache_key = refresh_cache_key(pid)
    cached = utils.cache_get_json(cache_key)

    if isinstance(cached, dict):
        if cached.get("missing"):
            return False, {}

        # SECURITY: Require the caller to supply the post's unguessable name so
        # sequential post_id probing cannot enumerate private posts or leak slugs.
        cached_name = cached.get("name")

        if (not isinstance(cached_name, str)) or (cached_name != clean_name):
            return False, {}

        raw_update = cached.get("update")

        if isinstance(raw_update, dict):
            update = dict(raw_update)
            cached_pending = int(cached.get("cached_pending", 0))
            cur_pending = utils.get_pending_views(pid)

            if cur_pending > cached_pending:
                update["views"] = int(update.get("views", 0)) + (
                    cur_pending - cached_pending
                )

            now = utils.now()
            raw_reactions = update.get("reactions")

            if isinstance(raw_reactions, list):
                refreshed: list[dict[str, Any]] = []

                for item in raw_reactions:
                    if isinstance(item, dict):
                        r_copy = dict(item)
                        r_copy["ago"] = utils.time_ago(int(r_copy.get("date", 0)), now)
                        refreshed.append(r_copy)

                update["reactions"] = refreshed

            return True, update

    pending_map: dict[int, int] = {}
    post = get_post(
        name=clean_name,
        full=True,
        increase=False,
        full_reactions=True,
        load_text=False,
        pending_out=pending_map,
    )

    if post and (post.id == pid):
        update_payload: dict[str, Any] = {
            "title": post.title,
            "post_title": post.post_title,
            "uploader": post.uploader,
            "reactions": [r.to_dict() for r in post.reactions],
            "views": post.views,
        }

        utils.cache_set_json(
            cache_key,
            {
                "name": post.name,
                "update": update_payload,
                "cached_pending": pending_map.get(pid, 0),
            },
            REFRESH_CACHE_TTL,
        )

        return True, update_payload

    return False, {}


def get_sample(name: str) -> Path | None:
    if not utils.valid_file_name(name):
        return None

    samples_dir = utils.samples_dir()
    cache_key = sample_cache_key(name)
    cached = utils.cache_get_json(cache_key)

    if isinstance(cached, dict):
        if cached.get("missing"):
            return None

        fname = cached.get("file")

        if isinstance(fname, str) and utils.valid_file_name(fname):
            candidate = samples_dir / fname

            if candidate.is_file():
                return candidate

    for ext in SAMPLE_EXTS:
        candidate = samples_dir / f"{name}.{ext}"

        if candidate.is_file():
            utils.cache_set_json(cache_key, {"file": candidate.name}, SAMPLE_CACHE_TTL)
            return candidate

    utils.cache_set_json(cache_key, {"missing": True}, SAMPLE_MISS_TTL)
    return None


def get_overview(
    media_type: str, limit: int = 3, user_id: int | None = None
) -> list[dict[str, str]]:
    posts = database.get_random_posts(media_type, limit, user_id=user_id)
    samples: list[dict[str, str]] = []
    files_dir = utils.files_dir()

    for info in posts:
        title = utils.unescape_html(info.title) or info.original or info.name
        full = get_full_name(info)
        file_path = str(files_dir / full) if full else None
        post_media_type, _, _ = Post.check_media(info.mtype, file_path=file_path)

        if post_media_type in ("video", "image"):
            file = get_sample(info.name)
            sample = f"/sample/{file.stem}" if file else "/static/img/cover.jpg"
        else:
            sample = "/static/img/cover.jpg"

        samples.append(
            {
                "name": info.name,
                "title": title,
                "sample": sample,
                "url": f"/post/{info.name}",
            }
        )

        if len(samples) >= limit:
            break

    return samples


def can_edit_post(ids: list[int], user: User) -> bool:
    if user.admin:
        return True

    if not config.allow_edit:
        return False

    clean_ids = parse_post_ids(ids)

    if not clean_ids:
        return False

    posts_map = database.get_posts_by_ids(clean_ids)

    for post_id in clean_ids:
        db_post = posts_map.get(post_id)

        if (not db_post) or (db_post.user != user.id):
            return False

    return True


def get_data(name: str) -> Any:
    if not name:
        return jsonify({"error": "Post id is required"})

    post = get_post(name=name, extra=False, load_text=False)

    if not post:
        return jsonify({"error": "Post not found"})

    return post_to_json(post)


def post_to_json(post: Post) -> Any:
    return jsonify(
        {
            "id": post.id,
            "name": post.name,
            "full": post.full,
            "ext": post.ext,
            "mtype": post.mtype,
            "size": post.size,
            "views": post.views,
            "title": post.title,
            "description": post.description,
            "privacy": post.privacy,
            "filename": post.original_full,
        }
    )


def rename_file(old_name: str, new_name: str) -> bool:
    if (not utils.valid_file_name(old_name)) or (not utils.valid_file_name(new_name)):
        return False

    files_root = utils.files_dir().resolve()
    old_path = (files_root / old_name).resolve()
    new_path = (files_root / new_name).resolve()

    if (old_path.parent != files_root) or (new_path.parent != files_root):
        return False

    if not old_path.exists():
        return True

    if old_path == new_path:
        return True

    if new_path.exists():
        return False

    try:
        old_path.rename(new_path)
    except OSError as e:
        utils.log(f"Error renaming file {old_name} to {new_name}: {e}")
        return False

    return True
