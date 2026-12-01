from __future__ import annotations

# Standard
import hmac
from dataclasses import dataclass, asdict, InitVar
from typing import Any

# Modules
import utils
import database
import post_procs
from config import config
from database import Reaction as DbReaction
from user_procs import User


# SECURITY: `Reaction` is serialized with `asdict()` / `tojson` in templates,
# `/react`, and `/edit_reaction`, and sorted via `?sort=...`.
# `ip` is stored via an `InitVar` (not a dataclass field) and only populated
# when `admin=True` on `@admin_required` routes, so it can never leak via
# serialization or non-admin search/sort.
REACTION_SORT_FIELDS = {
    "id",
    "sample_icon",
    "pname",
    "ptitle",
    "value",
    "uname",
    "username",
    "date",
    "media_type",
}


def valid_reaction_sort(sort: str, admin: bool = False) -> str:
    parts = sort.split("_") if isinstance(sort, str) else []
    allowed = (REACTION_SORT_FIELDS | {"ip"}) if admin else REACTION_SORT_FIELDS

    if len(parts) >= 2:
        key = "_".join(parts[:-1])
        order = parts[-1]

        if (key in allowed) and (order in ("asc", "desc")):
            return sort

    return "date_asc"


@dataclass
class Reaction:
    id: int
    post_id: int
    user_id: int
    pname: str
    username: str
    uname: str
    value: str
    listed: bool
    date: int
    ago: str
    value_sample: str
    date_str: str
    pshow: str
    pmtype: str
    ptitle: str
    pfull: str
    poriginal: str
    media_type: str
    media_type_str: str
    sample_icon: str
    _ip: InitVar[str] = ""

    def __post_init__(self, _ip: str) -> None:
        self._ip_value = _ip

    @property
    def ip(self) -> str:
        return self._ip_value

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def make_reaction(reaction: DbReaction, now: int, include_ip: bool = False) -> Reaction:
    ago = utils.time_ago(reaction.date, now)
    value_sample = utils.space_string(reaction.value)[:140]
    date_str = utils.nice_date(reaction.date)

    if reaction.parent:
        pname = reaction.parent.name
        pshow = f"{reaction.parent.name} {reaction.parent.ext}".strip()
        pmtype = reaction.parent.mtype
        ptitle = reaction.parent.title
        poriginal = reaction.parent.original
        pfull = post_procs.get_full_name(reaction.parent)
    else:
        pname = "?"
        pshow = "?"
        pmtype = "?"
        ptitle = "?"
        pfull = "?"
        poriginal = "?"

    if reaction.author:
        username = reaction.author.username
        uname = reaction.author.name or "Anon"
        listed = reaction.author.lister
    else:
        username = "Anon"
        uname = "Anon"
        listed = False

    # SECURITY: The public reaction list showed reactions on *private* posts,
    # which leaked the private post's name (= its URL). Only list reactions
    # whose parent post is public.
    if (not reaction.parent) or (reaction.parent.privacy != "public"):
        listed = False

    media_type = "unknown"
    media_type_str = media_type
    sample_icon = config.media_icons["any"]

    if reaction.parent and reaction.parent.mtype:
        media_type, sample_icon, media_type_str = post_procs.Post.check_media(
            reaction.parent.mtype, file_path=pfull or None
        )

    return Reaction(
        reaction.id,
        reaction.post,
        reaction.user,
        pname,
        username,
        uname,
        reaction.value,
        listed,
        reaction.date,
        ago,
        value_sample,
        date_str,
        pshow,
        pmtype,
        ptitle,
        pfull,
        poriginal,
        media_type,
        media_type_str,
        sample_icon,
        _ip=reaction.ip if include_ip else "",
    )


def can_react_to_post(post: database.Post, user: User, post_name: str = "") -> bool:
    """Return True if the caller may react to this post without leaking unlisted posts."""
    if user.admin or (post.user == user.id):
        return True

    # Holding the unguessable post slug matches /post/<name> link-sharing access.
    if post_name and hmac.compare_digest(
        post_name.encode("utf-8"), post.name.encode("utf-8")
    ):
        return True

    # Without the slug, only allow posts publicly listed and visible to this caller.
    if post.privacy != "public":
        return False

    if (not post.author) or (not post.author.lister):
        return False

    return config.list_enabled and ((not config.list_private) or user.reader)


def add_reaction(
    post_id: int,
    text: str,
    user: User,
    ip: str | None = None,
    post_name: str = "",
) -> tuple[str, int]:
    if not user:
        return utils.bad("You are not logged in")

    if post_id <= 0:
        return utils.bad("Missing values")

    # SECURITY: These were only checked in the UI (can_react), not on the endpoint
    if (not config.reactions_enabled) or (not user.reacter):
        return utils.bad("You can't react")

    # SECURITY: Verify the post exists and is visible to this caller before
    # reading reaction counts or inserting, so sequential post_id probing
    # cannot harvest private/unlisted posts or trigger FK IntegrityError 500s.
    posts = database.get_posts(
        post_id=post_id,
        include_reactions=False,
        include_pending_views=False,
    )

    post = posts[0] if posts else None

    if (not post) or (not can_react_to_post(post, user, post_name)):
        return utils.bad("Post not found")

    total_count, user_count = database.get_reaction_counts_for_post(post_id, user.id)

    if total_count >= config.post_reaction_limit:
        return utils.bad("Reaction limit reached")

    text = utils.remove_multiple_lines(text).strip()

    if not text:
        return utils.bad("Missing values")

    if not check_reaction(text):
        return utils.bad("Invalid reaction")

    if user_count >= config.max_user_reactions:
        return utils.bad("You can't add more reactions")

    client_ip = utils.get_client_ip() if ip is None else ip
    reaction_id = database.add_reaction(post_id, user.id, text, ip=client_ip)

    if not reaction_id:
        return utils.bad("Reaction failed")

    reaction = get_reaction(reaction_id)

    if reaction:
        database.update_user_last_date(user.id)
        pname = reaction.pname if reaction.pname != "?" else None
        post_procs.invalidate_post_cache(post_id=post_id, name=pname)
        return utils.ok(data={"reaction": reaction})

    return utils.bad("Reaction failed")


def get_reaction(reaction_id: int) -> Reaction | None:
    if not reaction_id:
        return None

    reactions = database.get_reactions(reaction_id)
    reaction = reactions[0] if reactions else None

    if not reaction:
        return None

    return make_reaction(reaction, utils.now())


# SQL expressions sort by displayed post title/original and user name fallbacks
# case-insensitively so Post and User sorts match what the table shows.
REACTION_SQL_SORT_COLS = {
    "id": "r.id",
    "date": "r.date",
    "value": "coalesce(r.value, '') collate nocase",
    "ip": "coalesce(r.ip, '') collate nocase",
    "pname": "coalesce(nullif(p.title, ''), nullif(p.original, ''), p.name, '?') collate nocase",
    "ptitle": "coalesce(nullif(p.title, ''), nullif(p.original, ''), p.name, '?') collate nocase",
    "username": "case when u.username is not null and u.username != '' then u.username else 'Anon' end collate nocase",
    "uname": "case when u.name is not null and u.name != '' then u.name else 'Anon' end collate nocase",
}


def reaction_post_display_name(reaction: Reaction) -> str:
    """Return the displayed Post label used when sorting reactions by post."""
    return reaction.ptitle or reaction.poriginal or reaction.pname


def get_reactionlist(
    user_id: int | None = None,
    include_ip: bool = False,
    only_listed: bool = False,
) -> list[Reaction]:
    now = utils.now()
    reactions = database.get_reactions(user_id=user_id, only_listed=only_listed)

    return [
        make_reaction(reaction, now, include_ip=include_ip) for reaction in reactions
    ]


def get_reactions(
    page: int = 1,
    page_size: str = "default",
    query: str = "",
    sort: str = "date_asc",
    admin: bool = False,
    user_id: int | None = None,
    max_reactions: int = 0,
    only_listed: bool = False,
    media_type: str | None = None,
    media_type_str: str | None = None,
    random: bool = False,
) -> tuple[list[Reaction], str, bool]:
    page = max(1, page)
    psize, _, _, _ = utils.resolve_page_size(page_size, admin=admin)
    query = utils.decode(query)
    query = utils.clean_query(query)
    safe_sort = valid_reaction_sort(sort, admin=admin)
    parts = safe_sort.split("_")
    sort_key = "_".join(parts[:-1])
    sort_order = parts[-1]
    sort_desc = (sort_key == "date") ^ (sort_order == "desc")

    if (
        (not query)
        and (not random)
        and (sort_key in REACTION_SQL_SORT_COLS)
        and (database.media_type_sql_condition(media_type) is not None)
    ):
        offset = (page - 1) * psize

        db_reactions, total_count = database.get_reactions_page(
            limit=psize,
            offset=offset,
            sort_col=REACTION_SQL_SORT_COLS[sort_key],
            descending=sort_desc,
            user_id=user_id,
            only_listed=only_listed,
            media_type=media_type,
            max_reactions=max_reactions,
        )

        now = utils.now()
        page_reactions = [make_reaction(r, now, include_ip=admin) for r in db_reactions]

        effective_total = (
            min(total_count, max_reactions) if max_reactions > 0 else total_count
        )

        has_next_page = (offset + psize) < effective_total
        return page_reactions, f"{total_count}", has_next_page

    reactions = []

    for reaction in get_reactionlist(
        user_id, include_ip=admin, only_listed=only_listed
    ):
        if only_listed:
            if not reaction.listed:
                continue

        props = [
            "username",
            "pname",
            "uname",
            "value",
            "date_str",
            "ago",
            "pshow",
        ]

        if admin:
            props.append("ip")

        if not utils.do_query(reaction, query, props):
            continue

        if media_type not in [None, "all"]:
            mtype = reaction.media_type
            mtypes = [media_type]

            if media_type == "text":
                mtypes.append("markdown")

            if mtype not in mtypes:
                continue

        reactions.append(reaction)

    total_str = f"{len(reactions)}"

    if random:
        utils.shuffle(reactions)
    else:
        utils.do_sort(
            reactions,
            safe_sort,
            ["date"],
            key_getters={
                "pname": reaction_post_display_name,
                "ptitle": reaction_post_display_name,
            },
        )

    if max_reactions > 0:
        reactions = reactions[:max_reactions]

    start_index = (page - 1) * psize
    end_index = start_index + psize
    has_next_page = end_index < len(reactions)
    reactions = reactions[start_index:end_index]
    return reactions, total_str, has_next_page


def parse_reaction_ids(ids: Any) -> list[int]:
    """Parse a JSON list of positive reaction IDs within SQLite's 64-bit range."""

    if not isinstance(ids, list):
        return []

    clean: list[int] = []
    seen: set[int] = set()

    for raw_id in ids:
        if isinstance(raw_id, bool):
            continue

        try:
            rid = int(raw_id)
        except (TypeError, ValueError):
            continue

        if (0 < rid <= utils.SQLITE_MAX_INT) and (rid not in seen):
            seen.add(rid)
            clean.append(rid)

    return clean


def delete_reactions(ids: Any) -> tuple[str, int]:
    clean_ids = parse_reaction_ids(ids)

    if not clean_ids:
        return utils.bad("Ids were not provided")

    database.delete_reactions(clean_ids)
    utils.bump_cache_epoch()
    return utils.ok("Reaction deleted successfully")


def delete_reaction(reaction_id: Any, user: User) -> tuple[str, int]:
    clean_ids = parse_reaction_ids([reaction_id])

    if not clean_ids:
        return utils.bad("Id was not provided")

    rid = clean_ids[0]

    if not user:
        return utils.bad("You are not logged in")

    reaction = get_reaction(rid)

    if not reaction:
        return utils.bad("Reaction not found")

    if not user.admin:
        if not config.allow_edit:
            return utils.bad("Editing is disabled")

        if reaction.user_id != user.id:
            if not user.admin:
                return utils.bad("You can't delete this reaction")

    do_delete_reaction(rid)
    pname = reaction.pname if reaction.pname != "?" else None
    post_procs.invalidate_post_cache(post_id=reaction.post_id, name=pname)
    return utils.ok("Reaction deleted successfully")


def do_delete_reaction(reaction_id: int) -> None:
    if not reaction_id:
        return

    database.delete_reaction(reaction_id)


def delete_user_reactions(user_id: Any) -> tuple[Any, int]:
    """Delete all reactions made by a specific user."""
    clean_ids = parse_reaction_ids([user_id])

    if not clean_ids:
        return utils.bad("User id was not provided")

    uid = clean_ids[0]

    if not database.get_users(user_id=uid):
        return utils.bad("User not found")

    deleted = database.delete_user_reactions(uid)

    if deleted > 0:
        utils.bump_cache_epoch()

    return utils.ok("User reactions deleted", {"deleted": deleted})


def delete_all_reactions() -> tuple[str, int]:
    database.delete_all_reactions()
    utils.bump_cache_epoch()
    return utils.ok("All reactions deleted")


def edit_reaction(reaction_id: int, text: str, user: User) -> tuple[str, int]:
    if not reaction_id:
        return utils.bad("Id was not provided")

    if not user:
        return utils.bad("You are not logged in")

    if not text:
        return utils.bad("Missing values")

    text = utils.remove_multiple_lines(text).strip()

    if not text:
        return utils.bad("Missing values")

    if not check_reaction(text):
        return utils.bad("Invalid reaction")

    reaction = get_reaction(reaction_id)

    if not reaction:
        return utils.bad("Reaction not found")

    if not user.admin:
        if not config.allow_edit:
            return utils.bad("Editing is disabled")

        if reaction.user_id != user.id:
            return utils.bad("You can't edit this reaction")

    database.edit_reaction(reaction_id, text)
    pname = reaction.pname if reaction.pname != "?" else None
    post_procs.invalidate_post_cache(post_id=reaction.post_id, name=pname)
    reaction.value = text
    reaction.value_sample = utils.space_string(text)[:140]
    return utils.ok(data={"reaction": reaction})


def check_reaction(text: str) -> bool:
    if len(text) > max(config.max_reaction_length, 1):
        return False

    if utils.contains_url(text):
        return False

    return utils.count_graphemes(text) <= config.max_reaction_length
