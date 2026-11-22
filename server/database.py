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
    ],
    "reactions": [
        "CREATE INDEX IF NOT EXISTS idx_reactions_id ON reactions(id);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_post ON reactions(post);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_user ON reactions(user);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_date ON reactions(date);",
        "CREATE INDEX IF NOT EXISTS idx_reactions_ip ON reactions(ip);",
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
    c.execute("select name from sqlite_master where type='table'")
    tables = [table[0] for table in c.fetchall()]
    conn.close()

    if (
        ("posts" not in tables)
        or ("reactions" not in tables)
        or ("users" not in tables)
        or ("messages" not in tables)
    ):
        sys.exit(msg)


def get_conn(connection: Connection | None = None) -> Connection:
    if not connection:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("PRAGMA foreign_keys = ON;")
        return Connection(conn, c)

    return connection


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
    c.execute(query, values)
    conn.commit()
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
    oconn: Connection | None = None,
) -> list[Post]:
    connection = get_conn(oconn)
    conn, c = connection.tuple()
    pub = " and privacy = 'public'" if only_public else ""

    if post_id:
        c.execute(f"select * from posts where id = ?{pub}", (post_id,))
        rows = [c.fetchone()]
    elif names:
        placeholders = ", ".join("?" for _ in names)
        c.execute(f"select * from posts where name in ({placeholders}){pub}", names)
        rows = c.fetchall()
    elif name:
        c.execute(f"select * from posts where name = ?{pub}", (name,))
        rows = [c.fetchone()]
    elif user_id:
        c.execute(f"select * from posts where user = ?{pub}", (user_id,))
        rows = c.fetchall()
    elif file_hash:
        c.execute(f"select * from posts where file_hash = ?{pub}", (file_hash,))
        rows = c.fetchall()
    elif title and description:
        c.execute(
            f"select * from posts where title = ? and description = ?{pub}",
            (title, description),
        )

        rows = c.fetchall()
    elif title:
        c.execute(f"select * from posts where title = ?{pub}", (title,))
        rows = c.fetchall()
    elif value:
        c.execute(f"select * from posts where value = ?{pub}", (value,))
        rows = c.fetchall()
    elif only_public:
        c.execute("select * from posts where privacy = 'public'")
        rows = c.fetchall()
    else:
        c.execute("select * from posts")
        rows = c.fetchall()

    posts = []
    rows = [row for row in rows if row]

    if ignore_ids:
        rows = [row for row in rows if row["id"] not in ignore_ids]

    now = utils.now()

    for row in rows:
        post = make_post(dict(row))

        if extra:
            users = get_users(post.user, oconn=connection)
            user = users[0] if users else None

            if user:
                post.author = user
            else:
                post.author = None

            if full_reactions:
                reactions = get_reactions(post_id=post.id, post=post, oconn=connection)

                if reactions:
                    post.reactions = reactions
                else:
                    post.reactions = []
            else:
                post.reactions = []
                post.num_reactions = get_reaction_count(post.id, oconn=connection)
                last_reaction = get_last_reaction(post.id, oconn=connection)

                if last_reaction:
                    post.reactions = [last_reaction]
                else:
                    post.reactions = []

        if increase:
            diff = now - post.view_date

            if diff > config.view_delay:
                increase_post_views(post.id, oconn=connection)

        posts.append(post)

    if not oconn:
        conn.close()

    return posts


def delete_post(post_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("delete from posts where id = ?", (post_id,))
    conn.commit()
    conn.close()


def increase_post_views(post_id: int, oconn: Connection | None = None) -> None:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    c.execute(
        "update posts set views = views + 1, view_date = ? where id = ?",
        (utils.now(), post_id),
    )

    conn.commit()

    if not oconn:
        conn.close()


def edit_post_title(post_id: int, title: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("update posts set title = ? where id = ?", (title, post_id))
    conn.commit()
    conn.close()


def edit_post_description(post_id: int, description: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("update posts set description = ? where id = ?", (description, post_id))
    conn.commit()
    conn.close()


def edit_post_original(post_id: int, original: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("update posts set original = ? where id = ?", (original, post_id))
    conn.commit()
    conn.close()


def edit_post_ext(post_id: int, ext: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("update posts set ext = ? where id = ?", (ext, post_id))
    conn.commit()
    conn.close()


def edit_post_mtype(post_id: int, mtype: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("update posts set mtype = ? where id = ?", (mtype, post_id))
    conn.commit()
    conn.close()


def edit_post_privacy(post_id: int, privacy: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("update posts set privacy = ? where id = ?", (privacy, post_id))
    conn.commit()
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
    conn.close()
    return user_id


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
) -> list[User]:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    if user_id:
        c.execute("select * from users where id = ?", (user_id,))
        rows = [c.fetchone()]
    elif username:
        c.execute("select * from users where username = ?", (username,))
        rows = [c.fetchone()]
    else:
        c.execute("select * from users")
        rows = c.fetchall()

    users = []
    rows = [row for row in rows if row]

    for row in rows:
        user = make_user(dict(row))
        user.num_posts = get_post_count(user.id, oconn=connection)
        user.num_reactions = get_reaction_count(user_id=user.id, oconn=connection)
        users.append(user)

    if not oconn:
        conn.close()

    return users


def delete_user(user_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("delete from users where id = ?", (user_id,))
    conn.commit()
    conn.close()


def delete_normal_users() -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    query = "delete from users where admin != 1"
    c.execute(query)
    conn.commit()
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
    placeholders = ", ".join("?" for _ in ids)
    query = f"update users set {what} = ? where id in ({placeholders})"
    c.execute(query, (value, *ids))
    conn.commit()
    conn.close()


def update_user_last_date(user_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("update users set last_date = ? where id = ?", (utils.now(), user_id))
    conn.commit()
    conn.close()


def get_random_post(
    ignore_ids: list[int], user_id: int | None = None
) -> Post | None:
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

    c.execute(query, params)
    row = c.fetchone()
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

    c.execute(query, params)
    row = c.fetchone()
    conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_random_posts(
    media_type: str, limit: int = 10, user_id: int | None = None
) -> list[Post]:
    if limit <= 0:
        limit = 10

    ignore_ids: list[int] = []
    posts: list[Post] = []

    for _ in range(limit):
        func_name = f"get_random_{media_type}_post"
        fetch_func = globals().get(func_name)

        if not fetch_func:
            break

        post = fetch_func(ignore_ids, user_id=user_id)

        if not post:
            break

        posts.append(post)
        ignore_ids.append(post.id)

    return posts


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

    c.execute(query, params)
    row = c.fetchone()
    conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_next_post(post_id: int, user_id: int | None = None) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()
    post = get_post_by_id(post_id, oconn=connection)

    if not post:
        conn.close()
        return None

    if user_id:
        query = "select p.* from posts p where p.user = ? and p.date < ? order by p.date desc limit 1"
        params: tuple[Any, ...] = (user_id, post.date)
    else:
        query = "select p.* from posts p join users u on p.user = u.id where u.lister = 1 and p.date < ? and p.privacy = 'public' order by p.date desc limit 1"
        params = (post.date,)

    c.execute(query, params)
    row = c.fetchone()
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
    post = get_post_by_id(post_id, oconn=connection)

    if not post:
        conn.close()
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
    conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_next_post_by_mtype(
    post_id: int, mtype: str, user_id: int | None = None
) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()
    post = get_post_by_id(post_id, oconn=connection)

    if not post:
        conn.close()
        return None

    if user_id:
        query = "select p.* from posts p where p.user = ? and p.mtype = ? and p.date < ? order by p.date desc limit 1"
        params: tuple[Any, ...] = (user_id, mtype, post.date)
    else:
        query = "select p.* from posts p join users u on p.user = u.id where u.lister = 1 and p.mtype = ? and p.date < ? and p.privacy = 'public' order by p.date desc limit 1"
        params = (mtype, post.date)

    c.execute(query, params)
    row = c.fetchone()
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
    c.execute("update posts set size = ? where name = ?", (size, name))
    conn.commit()
    conn.close()


def add_reaction(post_id: int, user_id: int, value: str, ip: str = "") -> int | None:
    connection = get_conn()
    conn, c = connection.tuple()
    cols = ["post", "user", "value", "date", "ip"]
    placeholders = ", ".join("?" for _ in cols)

    c.execute(
        f"insert into reactions ({','.join(cols)}) values ({placeholders}) returning id",
        (post_id, user_id, value, utils.now(), ip),
    )

    reaction_id = c.fetchone()[0]
    conn.commit()
    conn.close()
    return int(reaction_id) if reaction_id is not None else None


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
    oconn: Connection | None = None,
) -> list[Reaction]:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    if reaction_id:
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

    reactions = []
    rows = [row for row in rows if row]

    for row in rows:
        reaction = make_reaction(dict(row))

        if extra:
            if post:
                rpost = post
            else:
                rpost = None

            if not rpost:
                rposts = get_posts(post_id=reaction.post, extra=False, oconn=connection)
                rpost = rposts[0] if rposts else None

            if rpost:
                reaction.parent = rpost
            else:
                reaction.parent = None

            fill_reaction_author(reaction, oconn=connection)
        reactions.append(reaction)

    if not oconn:
        conn.close()

    return reactions


def get_reaction_count(
    post_id: int | None = None,
    user_id: int | None = None,
    oconn: Connection | None = None,
) -> int:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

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
    count = result[0] if result is not None else 0

    if not oconn:
        conn.close()

    return count


def get_last_reaction(post_id: int, oconn: Connection | None = None) -> Reaction | None:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    c.execute(
        "select * from reactions where post = ? order by date desc limit 1", (post_id,)
    )

    row = c.fetchone()
    reaction = None

    if row:
        reaction = make_reaction(dict(row))
        fill_reaction_author(reaction, oconn=connection)

    if not oconn:
        conn.close()

    return reaction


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
    c.execute("select count(*) from posts where user = ?", (user_id,))
    result = c.fetchone()
    count = result[0] if result is not None else 0

    if not oconn:
        conn.close()

    return count


def get_latest_post(user_id: int | None = None) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()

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
    conn.close()

    if row:
        return make_post(dict(row))

    return None


def get_latest_post_by_mtype(
    mtype: str, user_id: int | None = None
) -> Post | None:
    connection = get_conn()
    conn, c = connection.tuple()

    if user_id:
        query = "select p.* from posts p where p.user = ? and p.mtype = ? order by date desc limit 1"
        c.execute(query, (user_id, mtype))
    else:
        query = "select p.* from posts p join users u on p.user = u.id where privacy = 'public' and u.lister = 1 and p.mtype = ? order by date desc limit 1"
        c.execute(query, (mtype,))

    row = c.fetchone()
    conn.close()

    if row:
        return make_post(dict(row))

    return None


def delete_reaction(reaction_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("delete from reactions where id = ?", (reaction_id,))
    conn.commit()
    conn.close()


def delete_all_posts() -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("delete from posts")
    conn.commit()
    conn.close()


def delete_all_reactions() -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("delete from reactions")
    conn.commit()
    conn.close()


def edit_reaction(reaction_id: int, value: str) -> None:
    connection = get_conn()
    conn, c = connection.tuple()

    c.execute(
        "update reactions set value = ? where id = ?",
        (value, reaction_id),
    )

    conn.commit()
    conn.close()


def username_exists(username: str) -> bool:
    connection = get_conn()
    conn, c = connection.tuple()

    # SECURITY: Case-insensitive uniqueness prevents 'Admin' / 'admin' spoofing
    c.execute(
        "select username from users where lower(username) = lower(?)", (username,)
    )

    result = c.fetchone()
    conn.close()
    return result is not None


def add_message(
    subject: str,
    contact: str,
    body: str,
    username: str = "",
) -> int | None:
    connection = get_conn()
    conn, c = connection.tuple()
    cols = ["subject", "contact", "body", "username", "date", "read"]
    placeholders = ", ".join("?" for _ in cols)

    c.execute(
        f"insert into messages ({','.join(cols)}) values ({placeholders}) returning id",
        (subject, contact, body, username, utils.now(), 0),
    )

    row = c.fetchone()
    message_id = row[0] if row is not None else None
    conn.commit()
    conn.close()
    return int(message_id) if message_id is not None else None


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

    if message_id:
        c.execute("select * from messages where id = ?", (message_id,))
        rows = [c.fetchone()]
    else:
        c.execute("select * from messages")
        rows = c.fetchall()

    messages = [make_message(dict(row)) for row in rows if row]

    if not oconn:
        conn.close()

    return messages


def get_message_count(
    unread_only: bool = False,
    oconn: Connection | None = None,
) -> int:
    connection = get_conn(oconn)
    conn, c = connection.tuple()

    if unread_only:
        c.execute("select count(*) from messages where read = 0")
    else:
        c.execute("select count(*) from messages")

    result = c.fetchone()
    count = int(result[0]) if result is not None else 0

    if not oconn:
        conn.close()

    return count


def set_messages_read(ids: list[int], read: bool) -> None:
    if not ids:
        return

    connection = get_conn()
    conn, c = connection.tuple()
    placeholders = ", ".join("?" for _ in ids)

    c.execute(
        f"update messages set read = ? where id in ({placeholders})",
        (1 if read else 0, *ids),
    )

    conn.commit()
    conn.close()


def delete_message(message_id: int) -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("delete from messages where id = ?", (message_id,))
    conn.commit()
    conn.close()


def delete_all_messages() -> None:
    connection = get_conn()
    conn, c = connection.tuple()
    c.execute("delete from messages")
    conn.commit()
    conn.close()
