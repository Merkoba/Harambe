from __future__ import annotations

# Standard
import sys
import sqlite3
from typing import Any
from pathlib import Path
from dataclasses import dataclass, field

# Modules
import utils
from config import config


schemas = {
    "posts": {
        "id": "integer primary key autoincrement",
        "name": "text unique default ''",
        "ext": "text default ''",
        "date": "integer default 0",
        "title": "text default ''",
        "description": "text default ''",
        "views": "integer default 0",
        "original": "text default ''",
        "mtype": "text default ''",
        "view_date": "integer default 0",
        "size": "integer default 0",
        "value": "text default ''",
        "file_hash": "text default 'none'",
        "privacy": "text default 'public'",
        "ip": "text default ''",
        # Foreign keys
        "user": "integer",
        # On Delete
        "foreign key(user)": "references users(id) on delete cascade",
    },
    "reactions": {
        "id": "integer primary key autoincrement",
        "value": "text default ''",
        "date": "int default 0",
        "ip": "text default ''",
        # Foreign keys
        "post": "integer",
        "user": "integer",
        # On Delete
        "foreign key(post)": "references posts(id) on delete cascade",
        "foreign key(user)": "references users(id) on delete cascade",
    },
    "users": {
        "id": "integer primary key autoincrement",
        "username": "text unique default ''",
        "password": "text default ''",
        "admin": "integer default 0",
        "name": "text default ''",
        "rpm": "integer default 0",
        "max_size": "integer default 0",
        "reader": "integer default 1",
        "mark": "text default ''",
        "register_date": "integer default 0",
        "last_date": "integer default 0",
        "lister": "integer default 1",
        "poster": "integer default 1",
        "reacter": "integer default 1",
        "mage": "integer default 0",
    },
    "messages": {
        "id": "integer primary key autoincrement",
        "subject": "text default ''",
        "contact": "text default ''",
        "body": "text default ''",
        "username": "text default ''",
        "date": "integer default 0",
        "read": "integer default 0",
    },
}


indexes = {
    "posts": [
        "CREATE INDEX IF NOT EXISTS idx_posts_id ON posts(id);",
        "CREATE INDEX IF NOT EXISTS idx_posts_name ON posts(name);",
        "CREATE INDEX IF NOT EXISTS idx_posts_user ON posts(user);",
        "CREATE INDEX IF NOT EXISTS idx_posts_date ON posts(date);",
        "CREATE INDEX IF NOT EXISTS idx_posts_file_hash ON posts(file_hash);",
        "CREATE INDEX IF NOT EXISTS idx_posts_ip ON posts(ip);",
        "CREATE INDEX IF NOT EXISTS idx_posts_privacy_date ON posts(privacy, date DESC);",
        "CREATE INDEX IF NOT EXISTS idx_posts_privacy_ext_date ON posts(privacy, ext, date DESC);",
        "CREATE INDEX IF NOT EXISTS idx_posts_privacy_mtype_date ON posts(privacy, mtype, date DESC);",
        "CREATE INDEX IF NOT EXISTS idx_posts_user_date ON posts(user, date DESC);",
    ],
    "reactions": [
        "CREATE INDEX IF NOT EXISTS idx_reactions_id ON reactions(id);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_post ON reactions(post);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_user ON reactions(user);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_date ON reactions(date);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_ip ON reactions(ip);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_post_date ON reactions(post, date DESC);",
    ],
    "users": [
        "CREATE INDEX IF NOT EXISTS idx_users_id ON users(id);",
        "CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);",
    ],
    "messages": [
        "CREATE INDEX IF NOT EXISTS idx_messages_id ON messages(id);",
        "CREATE INDEX IF NOT EXISTS idx_messages_date ON messages(date);",
        "CREATE INDEX IF NOT EXISTS idx_messages_read ON messages(read);",
    ],
}


def get_schema(what: str) -> str:
    schema = schemas[what]
    return ",".join([f"{k} {v}" for k, v in schema.items()]).strip()


@dataclass
class Post:
    id: int
    user: int
    name: str
    ext: str
    date: int
    title: str
    views: int
    original: str
    mtype: str
    view_date: int
    size: int
    file_hash: str
    privacy: str
    description: str
    value: str
    ip: str = field(default="", repr=False)
    reactions: list[Reaction] = field(default_factory=list)
    num_reactions: int = 0
    author: User | None = None


@dataclass
class Reaction:
    id: int
    post: int
    user: int
    value: str
    date: int
    ip: str = field(default="", repr=False)
    parent: Post | None = None
    author: User | None = None


@dataclass
class User:
    id: int
    username: str
    password: str
    admin: bool
    name: str
    rpm: int
    max_size: int
    reader: bool
    mark: str
    register_date: int
    last_date: int
    lister: bool
    poster: bool
    reacter: bool
    mage: bool
    num_posts: int | None = None
    num_reactions: int | None = None


@dataclass
class Message:
    id: int
    subject: str
    contact: str
    body: str
    username: str
    date: int
    read: bool


@dataclass
class Connection:
    conn: sqlite3.Connection
    c: sqlite3.Cursor

    def tuple(self) -> tuple[sqlite3.Connection, sqlite3.Cursor]:
        return (self.conn, self.c)


db_path = "database.sqlite3"
text_exts = ["txt", "md"]
image_exts = ["jpg", "jpeg", "png", "gif", "webp"]
audio_exts = ["mp3", "ogg", "flac", "wav"]
video_exts = ["mp4", "webm"]
flash_exts = ["swf"]
zip_exts = ["zip"]
doc_exts = ["pdf", "epub"]
talk_mtype = "mode/talk"


def check_db() -> None:
    msg = "Database not found or incomplete. Run schema.py"
    path = Path(db_path)

    if not path.exists():
        sys.exit(msg)

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("select name from sqlite_master where type='table'")
        tables = [table[0] for table in c.fetchall()]

        if (
            ("posts" not in tables)
            or ("reactions" not in tables)
            or ("users" not in tables)
            or ("messages" not in tables)
        ):
            sys.exit(msg)

        try:
            c.execute("PRAGMA journal_mode = WAL;")

            for cmds in indexes.values():
                for cmd in cmds:
                    c.execute(cmd)

            conn.commit()
        except sqlite3.OperationalError:
            pass
    finally:
        conn.close()


def get_conn(connection: Connection | None = None) -> Connection:
    if not connection:
        conn = sqlite3.connect(db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("PRAGMA foreign_keys = ON;")
        c.execute("PRAGMA busy_timeout = 5000;")
        c.execute("PRAGMA synchronous = NORMAL;")
        c.execute("PRAGMA cache_size = -32000;")
        c.execute("PRAGMA temp_store = MEMORY;")
        return Connection(conn, c)

    return connection


def chunked(values: list[int], size: int = 500) -> list[list[int]]:
    return [values[i : i + size] for i in range(0, len(values), size)]


def fetch_users_by_ids(user_ids: set[int], oconn: Connection) -> dict[int, User]:
    if not user_ids:
        return {}

    _, c = oconn.tuple()
    result: dict[int, User] = {}

    for chunk in chunked(list(user_ids)):
        placeholders = ", ".join("?" for _ in chunk)
        c.execute(f"select * from users where id in ({placeholders})", chunk)

        for row in c.fetchall():
            user = make_user(dict(row))
            result[user.id] = user

    return result


def fetch_posts_by_ids(post_ids: set[int], oconn: Connection) -> dict[int, Post]:
    if not post_ids:
        return {}

    _, c = oconn.tuple()
    result: dict[int, Post] = {}

    for chunk in chunked(list(post_ids)):
        placeholders = ", ".join("?" for _ in chunk)
        c.execute(f"select * from posts where id in ({placeholders})", chunk)

        for row in c.fetchall():
            post = make_post(dict(row))
            result[post.id] = post

    return result


def fetch_reaction_counts_by_posts(
    post_ids: list[int], oconn: Connection
) -> dict[int, int]:
    if not post_ids:
        return {}

    _, c = oconn.tuple()
    counts: dict[int, int] = {}

    for chunk in chunked(post_ids):
        placeholders = ", ".join("?" for _ in chunk)
        c.execute(
            f"select post, count(*) from reactions where post in ({placeholders}) group by post",
            chunk,
        )

        for row in c.fetchall():
            counts[int(row[0])] = int(row[1])

    return counts


def fetch_last_reactions_by_posts(
    post_ids: list[int],
    oconn: Connection,
    known_users: dict[int, User] | None = None,
) -> dict[int, Reaction]:
    if not post_ids:
        return {}

    _, c = oconn.tuple()
    last_map: dict[int, Reaction] = {}

    for chunk in chunked(post_ids):
        placeholders = ", ".join("?" for _ in chunk)
        c.execute(
            f"""
            select id, post, user, value, date, ip
            from (
                select *,
                       row_number() over (partition by post order by date desc, id desc) as rn
                from reactions
                where post in ({placeholders})
            )
            where rn = 1
            """,
            chunk,
        )

        for row in c.fetchall():
            reaction = make_reaction(dict(row))
            last_map[reaction.post] = reaction

    if not last_map:
        return last_map

    users_map: dict[int, User] = dict(known_users) if known_users else {}
    missing_user_ids = {
        r.user for r in last_map.values() if r.user and (r.user not in users_map)
    }

    if missing_user_ids:
        users_map.update(fetch_users_by_ids(missing_user_ids, oconn))

    for reaction in last_map.values():
        reaction.author = users_map.get(reaction.user)

    return last_map


def fetch_reactions_by_posts(
    posts: list[Post],
    oconn: Connection,
    known_users: dict[int, User] | None = None,
) -> dict[int, list[Reaction]]:
    if not posts:
        return {}

    _, c = oconn.tuple()
    posts_by_id = {post.id: post for post in posts}
    grouped: dict[int, list[Reaction]] = {post.id: [] for post in posts}
    all_reactions: list[Reaction] = []

    for chunk in chunked(list(posts_by_id.keys())):
        placeholders = ", ".join("?" for _ in chunk)
        c.execute(f"select * from reactions where post in ({placeholders})", chunk)

        for row in c.fetchall():
            reaction = make_reaction(dict(row))
            reaction.parent = posts_by_id.get(reaction.post)
            grouped[reaction.post].append(reaction)
            all_reactions.append(reaction)

    if not all_reactions:
        return grouped

    users_map: dict[int, User] = dict(known_users) if known_users else {}
    missing_user_ids = {
        r.user for r in all_reactions if r.user and (r.user not in users_map)
    }

    if missing_user_ids:
        users_map.update(fetch_users_by_ids(missing_user_ids, oconn))

    for reaction in all_reactions:
        reaction.author = users_map.get(reaction.user)

    return grouped


def fetch_user_counts(
    user_ids: list[int], oconn: Connection
) -> tuple[dict[int, int], dict[int, int]]:
    if not user_ids:
        return {}, {}

    _, c = oconn.tuple()
    post_counts: dict[int, int] = {}
    reaction_counts: dict[int, int] = {}

    for chunk in chunked(user_ids):
        placeholders = ", ".join("?" for _ in chunk)
        c.execute(
            f"select user, count(*) from posts where user in ({placeholders}) group by user",
            chunk,
        )

        for row in c.fetchall():
            if row[0] is not None:
                post_counts[int(row[0])] = int(row[1])

        c.execute(
            f"select user, count(*) from reactions where user in ({placeholders}) group by user",
            chunk,
        )

        for row in c.fetchall():
            if row[0] is not None:
                reaction_counts[int(row[0])] = int(row[1])

    return post_counts, reaction_counts


def row_conn() -> tuple[sqlite3.Connection, sqlite3.Cursor]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    return conn, c


def add_post(
    user_id: int,
    name: str,
    ext: str,
    title: str,
    original: str,
    mtype: str,
    size: int,
    file_hash: str,
    privacy: str,
    description: str,
    value: str,
    ip: str = "",
) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    date = utils.now()

    values = [
        user_id,
        name,
        ext,
        date,
        title,
        0,
        original,
        mtype,
        date,
        size,
        file_hash,
        privacy,
        description,
        value,
        ip,
    ]

    placeholders = ", ".join(["?"] * len(values))
    query = f"insert into posts (user, name, ext, date, title, views, original, mtype, view_date, size, file_hash, privacy, description, value, ip) values ({placeholders})"

    try:
        c.execute(query, values)
        conn.commit()
    finally:
        conn.close()


def make_post(row: dict[str, Any]) -> Post:
    return Post(
        id=int(row.get("id") or 0),
        user=int(row.get("user") or 0),
        name=row["name"],
        ext=row["ext"],
        date=row["date"],
        title=row.get("title") or "",
        views=int(row.get("views") or 0),
        original=row.get("original") or "",
        mtype=row.get("mtype") or "",
        view_date=int(row.get("view_date") or 0),
        size=int(row.get("size") or 0),
        file_hash=row.get("file_hash") or "none",
        privacy=row.get("privacy") or "none",
        description=row.get("description") or "",
        value=row.get("value") or "",
        ip=row.get("ip") or "",
    )


def get_posts(
    post_id: int | None = None,
    name: str | None = None,
    user_id: int | None = None,
    file_hash: str | None = None,
    title: str | None = None,
    description: str | None = None,
    value: str | None = None,
    extra: bool = True,
    full_reactions: bool = False,
    increase: bool = False,
    names: list[str] | None = None,
    ignore_ids: list[int] | None = None,
    only_public: bool = False,
    only_listed: bool = False,
    include_reactions: bool = True,
    include_last_reaction: bool = True,
    include_pending_views: bool = True,
    pending_out: dict[int, int] | None = None,
    oconn: Connection | None = None,
) -> list[Post]:
    connection = get_conn(oconn)
    conn, c = connection.tuple()
    pub = " and p.privacy = 'public'" if (only_public or only_listed) else ""
    from_clause = "posts p join users u on p.user = u.id" if only_listed else "posts p"
    listed_cond = " and u.lister = 1" if only_listed else ""

    try:
        if post_id:
            c.execute(
                f"select p.* from {from_clause} where p.id = ?{pub}{listed_cond}",
                (post_id,),
            )
            rows = [c.fetchone()]
        elif names:
            placeholders = ", ".join("?" for _ in names)
            c.execute(
                f"select p.* from {from_clause} where p.name in ({placeholders}){pub}{listed_cond}",
                names,
            )
            rows = c.fetchall()
        elif name:
            c.execute(
                f"select p.* from {from_clause} where p.name = ?{pub}{listed_cond}",
                (name,),
            )
            rows = [c.fetchone()]
        elif user_id:
            c.execute(
                f"select p.* from {from_clause} where p.user = ?{pub}{listed_cond}",
                (user_id,),
            )
            rows = c.fetchall()
        elif file_hash:
            c.execute(
                f"select p.* from {from_clause} where p.file_hash = ?{pub}{listed_cond}",
                (file_hash,),
            )
            rows = c.fetchall()
        elif title and description:
            c.execute(
                f"select p.* from {from_clause} where p.title = ? and p.description = ?{pub}{listed_cond}",
                (title, description),
            )

            rows = c.fetchall()
        elif title:
            c.execute(
                f"select p.* from {from_clause} where p.title = ?{pub}{listed_cond}",
                (title,),
            )
            rows = c.fetchall()
        elif value:
            c.execute(
                f"select p.* from {from_clause} where p.value = ?{pub}{listed_cond}",
                (value,),
            )
            rows = c.fetchall()
        elif only_listed:
            c.execute(
                "select p.* from posts p join users u on p.user = u.id where p.privacy = 'public' and u.lister = 1"
            )
            rows = c.fetchall()
        elif only_public:
            c.execute("select * from posts where privacy = 'public'")
            rows = c.fetchall()
        else:
            c.execute("select * from posts")
            rows = c.fetchall()

        rows = [row for row in rows if row]

        if ignore_ids:
            ignore_set = set(ignore_ids)
            rows = [row for row in rows if row["id"] not in ignore_set]

        posts = [make_post(dict(row)) for row in rows]

        if extra and posts:
            author_ids = {post.user for post in posts if post.user}
            authors = fetch_users_by_ids(author_ids, connection)

            for post in posts:
                post.author = authors.get(post.user)

            if full_reactions:
                grouped = fetch_reactions_by_posts(
                    posts, connection, known_users=authors
                )

                for post in posts:
                    post_reactions = grouped.get(post.id, [])
                    post.reactions = post_reactions
                    post.num_reactions = len(post_reactions)
            elif include_reactions:
                post_ids = [post.id for post in posts]
                counts = fetch_reaction_counts_by_posts(post_ids, connection)

                last_reactions = (
                    fetch_last_reactions_by_posts(
                        post_ids, connection, known_users=authors
                    )
                    if include_last_reaction
                    else {}
                )

                for post in posts:
                    post.num_reactions = counts.get(post.id, 0)
                    last_reaction = last_reactions.get(post.id)
                    post.reactions = [last_reaction] if last_reaction else []

        recorded_pending: dict[int, int] = {}

        if increase and posts:
            now = utils.now()

            for post in posts:
                recorded, pending_val = utils.record_post_view_with_pending(post.id)

                if recorded is None:
                    diff = now - post.view_date

                    if diff > config.view_delay:
                        increase_post_views(post.id, oconn=connection)
                        post.views += 1
                elif pending_val is not None:
                    recorded_pending[post.id] = pending_val

        if posts and include_pending_views:
            missing_ids = [post.id for post in posts if post.id not in recorded_pending]
            pending: dict[int, int] = dict(recorded_pending)

            if missing_ids:
                pending.update(utils.get_pending_views_many(missing_ids))

            if pending:
                for post in posts:
                    extra_views = pending.get(post.id, 0)

                    if extra_views:
                        post.views += extra_views

            if pending_out is not None:
                pending_out.update(pending)

        return posts
    finally:
        if not oconn:
            conn.close()


def get_posts_by_ids(post_ids: list[int]) -> dict[int, Post]:
    if not post_ids:
        return {}

    connection = get_conn()
    try:
        return fetch_posts_by_ids(set(post_ids), connection)
    finally:
        connection.conn.close()


def hydrate_posts_metadata(
    posts: list[Post],
    *,
    include_counts: bool = True,
    include_last: bool = True,
    include_pending: bool = True,
) -> None:
    if not posts:
        return

    post_ids = [post.id for post in posts]
    known_users: dict[int, User] = {
        post.author.id: post.author for post in posts if post.author
    }

    if include_counts or include_last:
        connection = get_conn()
        try:
            if include_counts:
                counts = fetch_reaction_counts_by_posts(post_ids, connection)

                for post in posts:
                    post.num_reactions = counts.get(post.id, 0)

            if include_last:
                last_reactions = fetch_last_reactions_by_posts(
                    post_ids, connection, known_users=known_users
                )

                for post in posts:
                    last_reaction = last_reactions.get(post.id)
                    post.reactions = [last_reaction] if last_reaction else []
        finally:
            connection.conn.close()

    if include_pending:
        pending = utils.get_pending_views_many(post_ids)

        if pending:
            for post in posts:
                extra_views = pending.get(post.id, 0)

                if extra_views:
                    post.views += extra_views


def media_type_sql_condition(media_type: str | None) -> tuple[str, list[Any]] | None:
    if media_type in (None, "all"):
        return "", []

    if media_type == "image":
        return "p.mtype like 'image/%'", []

    if media_type == "video":
        return "p.mtype like 'video/%'", []

    if media_type == "audio":
        return "p.mtype like 'audio/%'", []

    if media_type == "text":
        return "(p.mtype like 'text/%' or p.mtype = 'application/json')", []

    if media_type == "talk":
        return "p.mtype = 'mode/talk'", []

    if media_type == "url":
        return "p.mtype = 'mode/url'", []

    if media_type == "flash":
        return "(p.mtype like 'application/%' and p.mtype like '%flash%')", []

    if media_type == "doc":
        return (
            "(p.mtype like 'application/pdf%' or p.mtype like 'application/epub%')",
            [],
        )

    return None


def get_posts_page(
    *,
    limit: int,
    offset: int,
    sort_col: str,
    descending: bool,
    user_id: int | None = None,
    only_listed: bool = False,
    media_type: str | None = None,
    max_posts: int = 0,
) -> tuple[list[Post], int, int]:
    where_parts: list[str] = []
    params: list[Any] = []
    needs_user_join = only_listed or (sort_col in ("u.name", "u.username", "u.lister"))

    if only_listed:
        where_parts.append("p.privacy = 'public'")
        where_parts.append("u.lister = 1")

    if user_id:
        where_parts.append("p.user = ?")
        params.append(user_id)

    mt_cond = media_type_sql_condition(media_type)

    if mt_cond is not None:
        cond_sql, cond_params = mt_cond

        if cond_sql:
            where_parts.append(cond_sql)
            params.extend(cond_params)

    join_sql = " left join users u on p.user = u.id" if needs_user_join else ""

    if only_listed:
        join_sql = " join users u on p.user = u.id"

    where_sql = f" where {' and '.join(where_parts)}" if where_parts else ""
    order_dir = "desc" if descending else "asc"
    order_sql = f" order by {sort_col} {order_dir}, p.id {order_dir}"

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute(
            f"select count(*), coalesce(sum(p.size), 0) from posts p{join_sql}{where_sql}",
            params,
        )
        agg = c.fetchone()
        total_count = int(agg[0]) if agg and (agg[0] is not None) else 0
        total_size = int(agg[1]) if agg and (agg[1] is not None) else 0

        effective_total = min(total_count, max_posts) if max_posts > 0 else total_count

        if (total_count == 0) or (offset >= effective_total):
            return [], total_count, total_size

        if limit > 0:
            actual_limit = min(limit, effective_total - offset)
            c.execute(
                f"select p.* from posts p{join_sql}{where_sql}{order_sql} limit ? offset ?",
                [*params, actual_limit, offset],
            )
        elif max_posts > 0:
            c.execute(
                f"select p.* from posts p{join_sql}{where_sql}{order_sql} limit ?",
                [*params, effective_total],
            )
        else:
            c.execute(
                f"select p.* from posts p{join_sql}{where_sql}{order_sql}",
                params,
            )

        rows = c.fetchall()
        posts = [make_post(dict(row)) for row in rows if row]

        if posts:
            author_ids = {post.user for post in posts if post.user}
            authors = fetch_users_by_ids(author_ids, connection)

            for post in posts:
                post.author = authors.get(post.user)

            post_ids = [post.id for post in posts]
            counts = fetch_reaction_counts_by_posts(post_ids, connection)
            last_reactions = fetch_last_reactions_by_posts(
                post_ids, connection, known_users=authors
            )

            for post in posts:
                post.num_reactions = counts.get(post.id, 0)
                last_reaction = last_reactions.get(post.id)
                post.reactions = [last_reaction] if last_reaction else []

            pending = utils.get_pending_views_many(post_ids)

            if pending:
                for post in posts:
                    extra_views = pending.get(post.id, 0)

                    if extra_views:
                        post.views += extra_views

        return posts, total_count, total_size
    finally:
        conn.close()


def delete_post(post_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("delete from posts where id = ?", (post_id,))
        conn.commit()
    finally:
        conn.close()


def increase_post_views(post_id: int, oconn: Connection | None = None) -> None:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    try:
        c.execute(
            "update posts set views = views + 1, view_date = ? where id = ?",
            (utils.now(), post_id),
        )

        conn.commit()
    finally:
        if not oconn:
            conn.close()


def increase_post_views_batch(increments: dict[int, tuple[int, int]]) -> None:
    if not increments:
        return

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        rows = [
            (delta, view_date, post_id)
            for post_id, (delta, view_date) in increments.items()
            if delta > 0
        ]

        if rows:
            c.executemany(
                "update posts set views = views + ?, view_date = max(view_date, ?) where id = ?",
                rows,
            )
            conn.commit()
    finally:
        conn.close()


def get_post_file_info(name: str) -> tuple[int, str, str] | None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("select id, name, ext, privacy from posts where name = ?", (name,))
        row = c.fetchone()
    finally:
        conn.close()

    if not row:
        return None

    post_id = int(row["id"])
    post_name = str(row["name"] or "")
    ext = str(row["ext"] or "")
    privacy = str(row["privacy"] or "public")
    full = f"{post_name}.{ext}" if ext else post_name
    return post_id, full, privacy


def get_post_name_by_id(post_id: int) -> str | None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("select name from posts where id = ?", (post_id,))
        row = c.fetchone()
    finally:
        conn.close()

    if not row:
        return None

    return str(row["name"] or "") or None


def edit_post_title(post_id: int, title: str) -> None:
    edit_posts_title([post_id], title)


def edit_posts_title(post_ids: list[int], title: str) -> None:
    if not post_ids:
        return

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        for chunk in chunked(post_ids):
            placeholders = ", ".join("?" for _ in chunk)
            c.execute(
                f"update posts set title = ? where id in ({placeholders})",
                (title, *chunk),
            )

        conn.commit()
    finally:
        conn.close()


def edit_post_description(post_id: int, description: str) -> None:
    edit_posts_description([post_id], description)


def edit_posts_description(post_ids: list[int], description: str) -> None:
    if not post_ids:
        return

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        for chunk in chunked(post_ids):
            placeholders = ", ".join("?" for _ in chunk)
            c.execute(
                f"update posts set description = ? where id in ({placeholders})",
                (description, *chunk),
            )

        conn.commit()
    finally:
        conn.close()


def edit_post_original(post_id: int, original: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("update posts set original = ? where id = ?", (original, post_id))
        conn.commit()
    finally:
        conn.close()


def edit_post_ext(post_id: int, ext: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("update posts set ext = ? where id = ?", (ext, post_id))
        conn.commit()
    finally:
        conn.close()


def edit_post_mtype(post_id: int, mtype: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("update posts set mtype = ? where id = ?", (mtype, post_id))
        conn.commit()
    finally:
        conn.close()


def edit_post_file_fields(
    post_id: int,
    *,
    original: str | None = None,
    ext: str | None = None,
    mtype: str | None = None,
) -> None:
    sets: list[str] = []
    params: list[Any] = []

    if original is not None:
        sets.append("original = ?")
        params.append(original)

    if ext is not None:
        sets.append("ext = ?")
        params.append(ext)

    if mtype is not None:
        sets.append("mtype = ?")
        params.append(mtype)

    if not sets:
        return

    params.append(post_id)
    connection = get_conn()
    conn, c = connection.tuple()
    try:
        c.execute(f"update posts set {', '.join(sets)} where id = ?", params)
        conn.commit()
    finally:
        conn.close()


def edit_post_privacy(post_id: int, privacy: str) -> None:
    edit_posts_privacy([post_id], privacy)


def edit_posts_privacy(post_ids: list[int], privacy: str) -> None:
    if not post_ids:
        return

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        for chunk in chunked(post_ids):
            placeholders = ", ".join("?" for _ in chunk)
            c.execute(
                f"update posts set privacy = ? where id in ({placeholders})",
                (privacy, *chunk),
            )

        conn.commit()
    finally:
        conn.close()


def get_post_by_id(post_id: int, oconn: Connection) -> Post | None:
    connection = get_conn(oconn)
    _, c = connection.tuple()
    c.execute("select * from posts where id = ?", (post_id,))
    row = c.fetchone()

    if not row:
        return None

    return make_post(dict(row))


def add_user(
    mode: str,
    username: str,
    password: str,
    admin: bool = False,
    name: str = "",
    rpm: int = 0,
    max_size: int = 0,
    reader: bool = True,
    mark: str = "",
    lister: bool | None = None,
    poster: bool | None = None,
    reacter: bool | None = None,
    mage: bool | None = None,
    user_id: int | None = None,
) -> int | None:
    if (not username) or (not password):
        return None

    # Resolve defaults at call time so hot-reloaded config.toml changes apply
    lister_val = config.default_lister if lister is None else lister
    poster_val = config.default_poster if poster is None else poster
    reacter_val = config.default_reacter if reacter is None else reacter
    mage_val = config.default_mage if mage is None else mage

    connection = get_conn()
    conn, c = connection.tuple()
    date = utils.now()

    values = [
        username,
        password,
        admin,
        name,
        rpm,
        max_size,
        reader,
        mark,
        lister_val,
        poster_val,
        reacter_val,
        mage_val,
    ]

    columns = [
        "username",
        "password",
        "admin",
        "name",
        "rpm",
        "max_size",
        "reader",
        "mark",
        "lister",
        "poster",
        "reacter",
        "mage",
    ]

    try:
        if mode == "add":
            values.extend([date, date])
            columns.extend(["register_date", "last_date"])
            placeholders = ", ".join(["?"] * len(values))
            query = f"insert into users ({', '.join(columns)}) values ({placeholders}) returning id"
            c.execute(query, values)
            user_id = c.fetchone()[0]
        elif mode == "edit":
            values.append(user_id)
            clause = ", ".join([f"{col} = ?" for col in columns])
            query = f"update users set {clause} where id = ?"
            c.execute(query, values)
        else:
            return None

        conn.commit()
        return user_id
    finally:
        conn.close()


def make_user(row: dict[str, Any]) -> User:
    return User(
        id=int(row.get("id") or 0),
        username=row.get("username") or "",
        password=row.get("password") or "",
        admin=bool(row.get("admin")),
        name=row.get("name") or "",
        rpm=int(row.get("rpm") or 0),
        max_size=int(row.get("max_size") or 0),
        reader=bool(row.get("reader")),
        mark=row.get("mark") or "",
        register_date=int(row.get("register_date") or 0),
        last_date=row.get("last_date") or 0,
        lister=bool(row.get("lister")),
        poster=bool(row.get("poster")),
        reacter=bool(row.get("reacter")),
        mage=bool(row.get("mage")),
    )


def get_users(
    user_id: int | None = None,
    username: str | None = None,
    oconn: Connection | None = None,
    include_counts: bool = False,
) -> list[User]:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    try:
        if user_id:
            c.execute("select * from users where id = ?", (user_id,))
            rows = [c.fetchone()]
        elif username:
            c.execute("select * from users where username = ?", (username,))
            rows = [c.fetchone()]
        else:
            c.execute("select * from users")
            rows = c.fetchall()

        rows = [row for row in rows if row]
        users = [make_user(dict(row)) for row in rows]

        if include_counts and users:
            post_counts, reaction_counts = fetch_user_counts(
                [user.id for user in users], connection
            )

            for user in users:
                user.num_posts = post_counts.get(user.id, 0)
                user.num_reactions = reaction_counts.get(user.id, 0)

        return users
    finally:
        if not oconn:
            conn.close()


def get_users_page(
    *,
    limit: int,
    offset: int,
    sort_col: str,
    descending: bool,
    user_id: int | None = None,
) -> tuple[list[User], int]:
    where_sql = " where id = ?" if user_id else ""
    params: list[Any] = [user_id] if user_id else []
    order_dir = "desc" if descending else "asc"
    order_sql = f" order by {sort_col} {order_dir}, id {order_dir}"

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute(f"select count(*) from users{where_sql}", params)
        row = c.fetchone()
        total_count = int(row[0]) if row and (row[0] is not None) else 0

        if (total_count == 0) or (offset >= total_count):
            return [], total_count

        if limit > 0:
            c.execute(
                f"select * from users{where_sql}{order_sql} limit ? offset ?",
                [*params, limit, offset],
            )
        else:
            c.execute(f"select * from users{where_sql}{order_sql}", params)

        rows = [r for r in c.fetchall() if r]
        users = [make_user(dict(r)) for r in rows]

        if users:
            post_counts, reaction_counts = fetch_user_counts(
                [user.id for user in users], connection
            )

            for user in users:
                user.num_posts = post_counts.get(user.id, 0)
                user.num_reactions = reaction_counts.get(user.id, 0)

        return users, total_count
    finally:
        conn.close()


def get_user_post_files(user_id: int) -> list[tuple[str, str]]:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("select name, ext from posts where user = ?", (user_id,))
        return [
            (str(row["name"] or ""), str(row["ext"] or ""))
            for row in c.fetchall()
            if row and row["name"]
        ]
    finally:
        conn.close()


def get_normal_users_post_files() -> list[tuple[str, str]]:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute(
            "select p.name, p.ext from posts p join users u on p.user = u.id where u.admin != 1"
        )
        return [
            (str(row["name"] or ""), str(row["ext"] or ""))
            for row in c.fetchall()
            if row and row["name"]
        ]
    finally:
        conn.close()


def delete_user(user_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("delete from users where id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()


def delete_normal_users() -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        query = "delete from users where admin != 1"
        c.execute(query)
        conn.commit()
    finally:
        conn.close()


MOD_USER_COLUMNS = {
    col for col in schemas["users"] if col != "id" and not col.startswith("foreign")
}


def mod_user(ids: list[int], what: str, value: Any) -> None:
    # SECURITY: `what` is interpolated into the SQL as a column name,
    # so it must be validated against a whitelist of real columns.
    if what not in MOD_USER_COLUMNS:
        raise ValueError(f"Invalid user column: {what}")

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        placeholders = ", ".join("?" for _ in ids)
        query = f"update users set {what} = ? where id in ({placeholders})"
        c.execute(query, (value, *ids))
        conn.commit()
    finally:
        conn.close()


def update_user_last_date(user_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("update users set last_date = ? where id = ?", (utils.now(), user_id))
        conn.commit()
    finally:
        conn.close()


def get_random_post(ignore_ids: list[int], user_id: int | None = None) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()
    ignore = ignore_ids or [-1]
    placeholders = ", ".join("?" for _ in ignore)

    if user_id:
        query = f"select p.* from posts p where p.user = ? and p.id not in ({placeholders}) order by random() limit 1"
        params: list[Any] = [user_id, *ignore]
    else:
        query = f"select p.* from posts p join users u on p.user = u.id where p.id not in ({placeholders}) and u.lister = 1 and p.privacy = 'public' order by random() limit 1"
        params = list(ignore)

    try:
        c.execute(query, params)
        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_random_post_by_ext(
    exts: list[str],
    ignore_ids: list[int],
    no_mode: bool = False,
    user_id: int | None = None,
) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()

    if no_mode:
        no_mode_str = " and mtype not like 'mode/%' "
    else:
        no_mode_str = " "

    ph_exts = ", ".join("?" for _ in exts)
    ignore = ignore_ids or [-1]
    ph_ignore = ", ".join("?" for _ in ignore)

    if user_id:
        query = f"select p.* from posts p where p.user = ? and p.id not in ({ph_ignore}) and p.ext in ({ph_exts}){no_mode_str}order by random() limit 1"
        params: list[Any] = [user_id, *ignore, *exts]
    else:
        query = f"select p.* from posts p join users u on p.user = u.id where u.lister = 1 and p.id not in ({ph_ignore}) and p.ext in ({ph_exts}) and p.privacy = 'public'{no_mode_str}order by random() limit 1"
        params = [*ignore, *exts]

    try:
        c.execute(query, params)
        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_random_posts(
    media_type: str, limit: int = 10, user_id: int | None = None
) -> list[Post]:
    if limit <= 0:
        limit = 10

    exts_map: dict[str, tuple[list[str], bool]] = {
        "video": (video_exts, False),
        "audio": (audio_exts, False),
        "image": (image_exts, False),
        "text": (text_exts, True),
        "doc": (doc_exts, True),
        "flash": (flash_exts, False),
        "zip": (zip_exts, False),
    }

    mtype_map: dict[str, str] = {
        "talk": talk_mtype,
        "url": "mode/url",
    }

    where_parts: list[str] = []
    params: list[Any] = []

    if user_id:
        from_clause = "posts p"
        where_parts.append("p.user = ?")
        params.append(user_id)
    else:
        from_clause = "posts p join users u on p.user = u.id"
        where_parts.append("u.lister = 1")
        where_parts.append("p.privacy = 'public'")

    if media_type == "any":
        pass
    elif media_type in exts_map:
        exts, no_mode = exts_map[media_type]
        ph_exts = ", ".join("?" for _ in exts)
        where_parts.append(f"p.ext in ({ph_exts})")
        params.extend(exts)

        if no_mode:
            where_parts.append("p.mtype not like 'mode/%'")
    elif media_type in mtype_map:
        where_parts.append("p.mtype = ?")
        params.append(mtype_map[media_type])
    else:
        return []

    where_sql = " and ".join(where_parts)
    query = f"select p.* from {from_clause} where {where_sql} order by random() limit ?"
    params.append(limit)

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute(query, params)
        rows = c.fetchall()
        return [make_post(dict(row)) for row in rows if row]
    finally:
        conn.close()


def get_random_by_mtype(
    mtype: str, ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()
    ignore = ignore_ids or [-1]
    ph_ignore = ", ".join("?" for _ in ignore)

    if user_id:
        query = f"select p.* from posts p where p.user = ? and p.id not in ({ph_ignore}) and p.mtype = ? order by random() limit 1"
        params: list[Any] = [user_id, *ignore, mtype]
    else:
        query = f"select p.* from posts p join users u on p.user = u.id where u.lister = 1 and p.id not in ({ph_ignore}) and p.mtype = ? and p.privacy = 'public' order by random() limit 1"
        params = [*ignore, mtype]

    try:
        c.execute(query, params)
        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_next_post(post_id: int, user_id: int | None = None) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        post = get_post_by_id(post_id, oconn=connection)

        if not post:
            return None

        if user_id:
            query = "select p.* from posts p where p.user = ? and p.date < ? order by p.date desc limit 1"
            params: tuple[Any, ...] = (user_id, post.date)
        else:
            query = "select p.* from posts p join users u on p.user = u.id where u.lister = 1 and p.date < ? and p.privacy = 'public' order by p.date desc limit 1"
            params = (post.date,)

        c.execute(query, params)
        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_next_post_by_ext(
    post_id: int,
    exts: list[str],
    no_mode: bool = False,
    user_id: int | None = None,
) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        post = get_post_by_id(post_id, oconn=connection)

        if not post:
            return None

        if no_mode:
            no_mode_str = " and mtype not like 'mode/%' "
        else:
            no_mode_str = " "

        placeholders = ", ".join("?" for _ in exts)

        if user_id:
            query = f"select p.* from posts p where p.user = ? and p.ext in ({placeholders}) and p.date < ?{no_mode_str}order by p.date desc limit 1"
            params: list[Any] = [user_id, *exts, post.date]
        else:
            query = f"select p.* from posts p join users u on p.user = u.id where u.lister = 1 and p.ext in ({placeholders}) and p.date < ? and p.privacy = 'public'{no_mode_str}order by p.date desc limit 1"
            params = [*exts, post.date]

        c.execute(query, params)
        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_next_post_by_mtype(
    post_id: int, mtype: str, user_id: int | None = None
) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        post = get_post_by_id(post_id, oconn=connection)

        if not post:
            return None

        if user_id:
            query = "select p.* from posts p where p.user = ? and p.mtype = ? and p.date < ? order by p.date desc limit 1"
            params: tuple[Any, ...] = (user_id, mtype, post.date)
        else:
            query = "select p.* from posts p join users u on p.user = u.id where u.lister = 1 and p.mtype = ? and p.date < ? and p.privacy = 'public' order by p.date desc limit 1"
            params = (mtype, post.date)

        c.execute(query, params)
        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_random_any_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    return get_random_post(ignore_ids, user_id=user_id)


def get_random_video_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    exts = video_exts
    return get_random_post_by_ext(exts, ignore_ids, user_id=user_id)


def get_random_audio_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    exts = audio_exts
    return get_random_post_by_ext(exts, ignore_ids, user_id=user_id)


def get_random_image_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    exts = image_exts
    return get_random_post_by_ext(exts, ignore_ids, user_id=user_id)


def get_random_text_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    exts = text_exts

    return get_random_post_by_ext(
        exts,
        ignore_ids,
        no_mode=True,
        user_id=user_id,
    )


def get_random_doc_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    exts = doc_exts

    return get_random_post_by_ext(
        exts,
        ignore_ids,
        no_mode=True,
        user_id=user_id,
    )


def get_random_talk_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    return get_random_by_mtype(talk_mtype, ignore_ids, user_id=user_id)


def get_random_flash_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    exts = flash_exts
    return get_random_post_by_ext(exts, ignore_ids, user_id=user_id)


def get_random_url_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    return get_random_by_mtype("mode/url", ignore_ids, user_id=user_id)


def get_random_zip_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
    exts = zip_exts
    return get_random_post_by_ext(exts, ignore_ids, user_id=user_id)


def get_next_video_post(post_id: int, user_id: int | None = None) -> Post | None:
    exts = video_exts
    return get_next_post_by_ext(post_id, exts, user_id=user_id)


def get_next_audio_post(post_id: int, user_id: int | None = None) -> Post | None:
    exts = audio_exts
    return get_next_post_by_ext(post_id, exts, user_id=user_id)


def get_next_image_post(post_id: int, user_id: int | None = None) -> Post | None:
    exts = image_exts
    return get_next_post_by_ext(post_id, exts, user_id=user_id)


def get_next_text_post(post_id: int, user_id: int | None = None) -> Post | None:
    exts = text_exts
    return get_next_post_by_ext(post_id, exts, no_mode=True, user_id=user_id)


def get_next_doc_post(post_id: int, user_id: int | None = None) -> Post | None:
    exts = doc_exts
    return get_next_post_by_ext(post_id, exts, no_mode=True, user_id=user_id)


def get_next_talk_post(post_id: int, user_id: int | None = None) -> Post | None:
    return get_next_post_by_mtype(post_id, talk_mtype, user_id=user_id)


def get_next_flash_post(post_id: int, user_id: int | None = None) -> Post | None:
    exts = flash_exts
    return get_next_post_by_ext(post_id, exts, user_id=user_id)


def get_next_url_post(post_id: int, user_id: int | None = None) -> Post | None:
    return get_next_post_by_mtype(post_id, "mode/url", user_id=user_id)


def get_next_zip_post(post_id: int, user_id: int | None = None) -> Post | None:
    exts = zip_exts
    return get_next_post_by_ext(post_id, exts, user_id=user_id)


def get_latest_video_post(user_id: int | None = None) -> Post | None:
    exts = video_exts
    return get_latest_post_by_ext(exts, user_id=user_id)


def get_latest_audio_post(user_id: int | None = None) -> Post | None:
    exts = audio_exts
    return get_latest_post_by_ext(exts, user_id=user_id)


def get_latest_image_post(user_id: int | None = None) -> Post | None:
    exts = image_exts
    return get_latest_post_by_ext(exts, user_id=user_id)


def get_latest_text_post(user_id: int | None = None) -> Post | None:
    exts = text_exts
    return get_latest_post_by_ext(exts, no_mode=True, user_id=user_id)


def get_latest_doc_post(user_id: int | None = None) -> Post | None:
    exts = doc_exts
    return get_latest_post_by_ext(exts, no_mode=True, user_id=user_id)


def get_latest_talk_post(user_id: int | None = None) -> Post | None:
    return get_latest_post_by_mtype(talk_mtype, user_id=user_id)


def get_latest_flash_post(user_id: int | None = None) -> Post | None:
    exts = flash_exts
    return get_latest_post_by_ext(exts, user_id=user_id)


def get_latest_url_post(user_id: int | None = None) -> Post | None:
    return get_latest_post_by_mtype("mode/url", user_id=user_id)


def get_latest_zip_post(user_id: int | None = None) -> Post | None:
    exts = zip_exts
    return get_latest_post_by_ext(exts, user_id=user_id)


def update_file_size(name: str, size: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("update posts set size = ? where name = ?", (size, name))
        conn.commit()
    finally:
        conn.close()


def add_reaction(post_id: int, user_id: int, value: str, ip: str = "") -> int | None:
    connection = get_conn()
    conn, c = connection.tuple()
    cols = ["post", "user", "value", "date", "ip"]
    placeholders = ", ".join("?" for _ in cols)

    try:
        c.execute(
            f"insert into reactions ({','.join(cols)}) values ({placeholders}) returning id",
            (post_id, user_id, value, utils.now(), ip),
        )

        reaction_id = c.fetchone()[0]
        conn.commit()
        return int(reaction_id) if reaction_id is not None else None
    finally:
        conn.close()


def make_reaction(row: dict[str, Any]) -> Reaction:
    return Reaction(
        id=int(row.get("id") or 0),
        post=int(row.get("post") or 0),
        user=int(row.get("user") or 0),
        value=row.get("value") or "",
        date=int(row.get("date") or 0),
        ip=row.get("ip") or "",
    )


def get_reactions(
    reaction_id: int | None = None,
    post_id: int | None = None,
    user_id: int | None = None,
    post: Post | None = None,
    extra: bool = True,
    only_listed: bool = False,
    oconn: Connection | None = None,
) -> list[Reaction]:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    try:
        if only_listed and (not reaction_id):
            where_parts = ["p.privacy = 'public'", "u.lister = 1"]
            params: list[Any] = []

            if post_id:
                where_parts.append("r.post = ?")
                params.append(post_id)
            elif user_id:
                where_parts.append("r.user = ?")
                params.append(user_id)

            c.execute(
                f"select r.* from reactions r join posts p on r.post = p.id join users u on r.user = u.id where {' and '.join(where_parts)}",
                params,
            )
            rows = c.fetchall()
        elif reaction_id:
            c.execute("select * from reactions where id = ?", (reaction_id,))
            rows = [c.fetchone()]
        elif post_id:
            c.execute(
                "select * from reactions where post = ?",
                (post_id,),
            )

            rows = c.fetchall()
        elif user_id:
            c.execute(
                "select * from reactions where user = ?",
                (user_id,),
            )

            rows = c.fetchall()
        else:
            c.execute("select * from reactions")
            rows = c.fetchall()

        rows = [row for row in rows if row]
        reactions = [make_reaction(dict(row)) for row in rows]

        if extra and reactions:
            if post:
                for reaction in reactions:
                    reaction.parent = post
            else:
                post_ids = {r.post for r in reactions if r.post}
                posts_map = fetch_posts_by_ids(post_ids, connection)

                for reaction in reactions:
                    reaction.parent = posts_map.get(reaction.post)

            user_ids = {r.user for r in reactions if r.user}
            users_map = fetch_users_by_ids(user_ids, connection)

            for reaction in reactions:
                reaction.author = users_map.get(reaction.user)

        return reactions
    finally:
        if not oconn:
            conn.close()


def get_reactions_page(
    *,
    limit: int,
    offset: int,
    sort_col: str,
    descending: bool,
    user_id: int | None = None,
    only_listed: bool = False,
    media_type: str | None = None,
    max_reactions: int = 0,
) -> tuple[list[Reaction], int]:
    where_parts: list[str] = []
    params: list[Any] = []
    mt_cond = media_type_sql_condition(media_type)
    has_media_cond = bool(mt_cond and mt_cond[0])
    needs_post_join = only_listed or has_media_cond or sort_col.startswith("p.")
    needs_user_join = only_listed or sort_col.startswith("u.")

    if only_listed:
        where_parts.append("p.privacy = 'public'")
        where_parts.append("u.lister = 1")

    if user_id:
        where_parts.append("r.user = ?")
        params.append(user_id)

    if mt_cond is not None:
        cond_sql, cond_params = mt_cond

        if cond_sql:
            where_parts.append(cond_sql)
            params.extend(cond_params)

    join_sql = ""

    if needs_post_join:
        join_sql += (
            " join posts p on r.post = p.id"
            if only_listed
            else " left join posts p on r.post = p.id"
        )

    if needs_user_join:
        join_sql += (
            " join users u on r.user = u.id"
            if only_listed
            else " left join users u on r.user = u.id"
        )

    where_sql = f" where {' and '.join(where_parts)}" if where_parts else ""
    order_dir = "desc" if descending else "asc"
    order_sql = f" order by {sort_col} {order_dir}, r.id {order_dir}"

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute(f"select count(*) from reactions r{join_sql}{where_sql}", params)
        row = c.fetchone()
        total_count = int(row[0]) if row and (row[0] is not None) else 0
        effective_total = (
            min(total_count, max_reactions) if max_reactions > 0 else total_count
        )

        if (total_count == 0) or (offset >= effective_total):
            return [], total_count

        if limit > 0:
            actual_limit = min(limit, effective_total - offset)
            c.execute(
                f"select r.* from reactions r{join_sql}{where_sql}{order_sql} limit ? offset ?",
                [*params, actual_limit, offset],
            )
        elif max_reactions > 0:
            c.execute(
                f"select r.* from reactions r{join_sql}{where_sql}{order_sql} limit ?",
                [*params, effective_total],
            )
        else:
            c.execute(
                f"select r.* from reactions r{join_sql}{where_sql}{order_sql}",
                params,
            )

        rows = [r for r in c.fetchall() if r]
        reactions = [make_reaction(dict(r)) for r in rows]

        if reactions:
            post_ids = {r.post for r in reactions if r.post}
            posts_map = fetch_posts_by_ids(post_ids, connection)

            for reaction in reactions:
                reaction.parent = posts_map.get(reaction.post)

            user_ids = {r.user for r in reactions if r.user}
            users_map = fetch_users_by_ids(user_ids, connection)

            for reaction in reactions:
                reaction.author = users_map.get(reaction.user)

        return reactions, total_count
    finally:
        conn.close()


def get_reaction_counts_for_post(post_id: int, user_id: int) -> tuple[int, int]:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute(
            "select count(*), coalesce(sum(case when user = ? then 1 else 0 end), 0) from reactions where post = ?",
            (user_id, post_id),
        )
        row = c.fetchone()

        if row is None:
            return 0, 0

        return int(row[0] or 0), int(row[1] or 0)
    finally:
        conn.close()


def get_reaction_count(
    post_id: int | None = None,
    user_id: int | None = None,
    oconn: Connection | None = None,
) -> int:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    try:
        if post_id and user_id:
            c.execute(
                "select count(*) from reactions where post = ? and user = ?",
                (
                    post_id,
                    user_id,
                ),
            )
        elif user_id:
            c.execute(
                "select count(*) from reactions where user = ?",
                (user_id,),
            )
        elif post_id:
            c.execute("select count(*) from reactions where post = ?", (post_id,))
        else:
            c.execute("select count(*) from reactions")

        result = c.fetchone()
        return result[0] if result is not None else 0
    finally:
        if not oconn:
            conn.close()


def get_last_reaction(post_id: int, oconn: Connection | None = None) -> Reaction | None:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    try:
        c.execute(
            "select * from reactions where post = ? order by date desc limit 1",
            (post_id,),
        )

        row = c.fetchone()
        reaction = None

        if row:
            reaction = make_reaction(dict(row))
            fill_reaction_author(reaction, oconn=connection)

        return reaction
    finally:
        if not oconn:
            conn.close()


def fill_reaction_author(reaction: Reaction, oconn: Connection) -> None:
    connection = get_conn(oconn)
    rusers = get_users(user_id=reaction.user, oconn=connection)
    ruser = rusers[0] if rusers else None

    if ruser:
        reaction.author = ruser
    else:
        reaction.author = None


def get_post_count(user_id: int | None = None, oconn: Connection | None = None) -> int:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    try:
        c.execute("select count(*) from posts where user = ?", (user_id,))
        result = c.fetchone()
        return result[0] if result is not None else 0
    finally:
        if not oconn:
            conn.close()


def get_latest_post(user_id: int | None = None) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        if user_id:
            c.execute(
                "select p.* from posts p where p.user = ? order by date desc limit 1",
                (user_id,),
            )
        else:
            c.execute(
                "select p.* from posts p join users u on p.user = u.id where privacy = 'public' and u.lister = 1 order by date desc limit 1"
            )

        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_latest_post_by_ext(
    exts: list[str], no_mode: bool = False, user_id: int | None = None
) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()
    ph_exts = ", ".join("?" for _ in exts)

    if no_mode:
        no_mode_str = " and mtype not like 'mode/%' "
    else:
        no_mode_str = " "

    try:
        if user_id:
            c.execute(
                f"select p.* from posts p where p.user = ? and p.ext in ({ph_exts}){no_mode_str}order by date desc limit 1",
                [user_id, *exts],
            )
        else:
            c.execute(
                f"select p.* from posts p join users u on p.user = u.id where privacy = 'public' and u.lister = 1 and p.ext in ({ph_exts}) {no_mode_str}order by date desc limit 1",
                exts,
            )

        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_latest_post_by_mtype(mtype: str, user_id: int | None = None) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        if user_id:
            query = "select p.* from posts p where p.user = ? and p.mtype = ? order by date desc limit 1"
            c.execute(query, (user_id, mtype))
        else:
            query = "select p.* from posts p join users u on p.user = u.id where privacy = 'public' and u.lister = 1 and p.mtype = ? order by date desc limit 1"
            c.execute(query, (mtype,))

        row = c.fetchone()
    finally:
        conn.close()

    if row:
        return make_post(dict(row))

    return None


def delete_reaction(reaction_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("delete from reactions where id = ?", (reaction_id,))
        conn.commit()
    finally:
        conn.close()


def delete_all_posts() -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("delete from posts")
        conn.commit()
    finally:
        conn.close()


def delete_all_reactions() -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("delete from reactions")
        conn.commit()
    finally:
        conn.close()


def edit_reaction(reaction_id: int, value: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute(
            "update reactions set value = ? where id = ?",
            (value, reaction_id),
        )

        conn.commit()
    finally:
        conn.close()


def username_exists(username: str) -> bool:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        # SECURITY: Case-insensitive uniqueness prevents 'Admin' / 'admin' spoofing
        c.execute(
            "select username from users where lower(username) = lower(?)", (username,)
        )

        result = c.fetchone()
        return result is not None
    finally:
        conn.close()


def add_message_checked(
    subject: str,
    contact: str,
    body: str,
    username: str = "",
    max_messages: int = 0,
) -> tuple[int | None, bool]:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        if max_messages > 0:
            c.execute("select count(*) from messages")
            cnt_row = c.fetchone()
            count = int(cnt_row[0]) if cnt_row is not None else 0

            if count >= max_messages:
                return None, True

        cols = ["subject", "contact", "body", "username", "date", "read"]
        placeholders = ", ".join("?" for _ in cols)

        c.execute(
            f"insert into messages ({','.join(cols)}) values ({placeholders}) returning id",
            (subject, contact, body, username, utils.now(), 0),
        )

        row = c.fetchone()
        message_id = row[0] if row is not None else None
        conn.commit()
        return (int(message_id) if message_id is not None else None), False
    finally:
        conn.close()


def add_message(
    subject: str,
    contact: str,
    body: str,
    username: str = "",
) -> int | None:
    message_id, _ = add_message_checked(
        subject=subject,
        contact=contact,
        body=body,
        username=username,
        max_messages=0,
    )
    return message_id


def make_message(row: dict[str, Any]) -> Message:
    return Message(
        id=int(row.get("id") or 0),
        subject=row.get("subject") or "",
        contact=row.get("contact") or "",
        body=row.get("body") or "",
        username=row.get("username") or "",
        date=int(row.get("date") or 0),
        read=bool(row.get("read")),
    )


def get_messages(
    message_id: int | None = None,
    oconn: Connection | None = None,
) -> list[Message]:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    try:
        if message_id:
            c.execute("select * from messages where id = ?", (message_id,))
            rows = [c.fetchone()]
        else:
            c.execute("select * from messages")
            rows = c.fetchall()

        return [make_message(dict(row)) for row in rows if row]
    finally:
        if not oconn:
            conn.close()


def get_messages_page(
    *,
    limit: int,
    offset: int,
    sort_col: str,
    descending: bool,
    status: str = "all",
) -> tuple[list[Message], int, int, int]:
    where_sql = ""

    if status == "unread":
        where_sql = " where read = 0"
    elif status == "read":
        where_sql = " where read = 1"

    order_dir = "desc" if descending else "asc"
    order_sql = f" order by {sort_col} {order_dir}, id {order_dir}"

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute(
            "select count(*), coalesce(sum(case when read = 0 then 1 else 0 end), 0) from messages"
        )
        agg = c.fetchone()
        total_stored = int(agg[0]) if agg and (agg[0] is not None) else 0
        unread_total = int(agg[1]) if agg and (agg[1] is not None) else 0

        if status == "unread":
            filtered_total = unread_total
        elif status == "read":
            filtered_total = total_stored - unread_total
        else:
            filtered_total = total_stored

        if (filtered_total == 0) or (offset >= filtered_total):
            return [], filtered_total, unread_total, total_stored

        if limit > 0:
            c.execute(
                f"select * from messages{where_sql}{order_sql} limit ? offset ?",
                (limit, offset),
            )
        else:
            c.execute(f"select * from messages{where_sql}{order_sql}")

        messages = [make_message(dict(row)) for row in c.fetchall() if row]
        return messages, filtered_total, unread_total, total_stored
    finally:
        conn.close()


def get_message_count(
    unread_only: bool = False,
    oconn: Connection | None = None,
) -> int:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    try:
        if unread_only:
            c.execute("select count(*) from messages where read = 0")
        else:
            c.execute("select count(*) from messages")

        result = c.fetchone()
        return int(result[0]) if result is not None else 0
    finally:
        if not oconn:
            conn.close()


def set_messages_read(ids: list[int], read: bool) -> None:
    if not ids:
        return

    connection = get_conn()
    conn, c = connection.tuple()

    try:
        placeholders = ", ".join("?" for _ in ids)

        c.execute(
            f"update messages set read = ? where id in ({placeholders})",
            (1 if read else 0, *ids),
        )

        conn.commit()
    finally:
        conn.close()


def delete_message(message_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("delete from messages where id = ?", (message_id,))
        conn.commit()
    finally:
        conn.close()


def delete_all_messages() -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    try:
        c.execute("delete from messages")
        conn.commit()
    finally:
        conn.close()
