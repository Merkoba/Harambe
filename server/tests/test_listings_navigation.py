from __future__ import annotations

# Standard
from collections.abc import Callable

# Libraries
from flask.testing import FlaskClient

# Modules
import database
import user_procs
import utils
from config import config


def insert_post(
    user_id: int,
    name: str,
    *,
    ext: str = "txt",
    title: str = "",
    mtype: str = "text/plain",
    privacy: str = "public",
    date: int = 1_700_000_000,
) -> database.Post:
    """Insert a post directly with a deterministic timestamp and matching disk file."""
    full_name = f"{name}.{ext}" if ext else name
    (utils.files_dir() / full_name).write_bytes(b"payload")

    database.add_post(
        user_id=user_id,
        name=name,
        ext=ext,
        title=title or name,
        original=name,
        mtype=mtype,
        size=7,
        file_hash=f"hash_{name}",
        privacy=privacy,
        description="",
        value="",
        ip="127.0.0.1",
    )

    connection = database.get_conn()
    conn, cursor = connection.tuple()

    try:
        cursor.execute("update posts set date = ? where name = ?", (date, name))
        conn.commit()
    finally:
        conn.close()

    rows = database.get_posts(name=name)
    assert len(rows) == 1
    return rows[0]


def test_list_posts_and_reactions_hide_private_and_non_lister_content(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Public lists must exclude private posts, non-lister posts, and reactions on private posts."""
    lister = make_user("lister", "pass12345", lister=True)
    quiet = make_user("quiet", "pass12345", lister=False)
    viewer = make_user("viewer", "pass12345", reader=True)
    pub_post = insert_post(
        lister.id, "pubslug", title="Public Visible Post", privacy="public", date=100
    )

    priv_post = insert_post(
        lister.id, "privslug", title="Secret Private Post", privacy="private", date=200
    )

    insert_post(
        quiet.id, "quietslug", title="NonLister Post", privacy="public", date=300
    )

    database.add_reaction(pub_post.id, lister.id, "VisiblePublicReaction")
    database.add_reaction(priv_post.id, lister.id, "LeakedPrivateReaction")

    # Public /list/posts only shows listed (public + lister) posts.
    login_as(client, viewer)
    posts_resp = client.get("/list/posts")
    assert posts_resp.status_code == 200
    posts_html = posts_resp.get_data(as_text=True)
    assert "Public Visible Post" in posts_html
    assert "Secret Private Post" not in posts_html
    assert "privslug" not in posts_html
    assert "NonLister Post" not in posts_html

    # Public /list/reactions must not show reactions attached to private posts.
    reacts_resp = client.get("/list/reactions")
    assert reacts_resp.status_code == 200
    reacts_html = reacts_resp.get_data(as_text=True)
    assert "VisiblePublicReaction" in reacts_html
    assert "LeakedPrivateReaction" not in reacts_html
    assert "privslug" not in reacts_html


def test_user_history_shows_own_private_posts_but_blocks_other_users_scope(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Users can view their own private posts via ?user_id=<self>, but not another user's."""
    alice = make_user("alice", "pass12345", lister=True, reader=True)
    bob = make_user("bob", "pass12345", lister=True, reader=True)
    admin = make_user("admin", "pass12345", admin=True)
    insert_post(alice.id, "alicepriv", title="Alice Diary", privacy="private", date=100)
    insert_post(alice.id, "alicepub", title="Alice Public", privacy="public", date=200)

    # Alice sees her own private post in her personal history even when list_private=True.
    config.list_private = True
    login_as(client, alice)
    own_history = client.get(f"/list/posts?user_id={alice.id}")
    assert own_history.status_code == 200
    own_html = own_history.get_data(as_text=True)
    assert "Alice Diary" in own_html
    assert "Alice Public" in own_html

    # Bob requesting Alice's user_id on /list/posts only gets Alice's public posts (not private).
    login_as(client, bob)
    bob_list = client.get(f"/list/posts?user_id={alice.id}")
    assert bob_list.status_code == 200
    bob_html = bob_list.get_data(as_text=True)
    assert "Alice Public" in bob_html
    assert "Alice Diary" not in bob_html

    # Bob requesting Alice's user_id on explore endpoints (/fresh, /next, /random, /get_overview) is denied.
    assert client.get(f"/fresh?user_id={alice.id}").status_code == 302
    assert client.get(f"/fresh?user_id={alice.id}").headers["Location"].endswith("/")
    assert client.get(f"/random?user_id={alice.id}").status_code == 302
    assert client.get(f"/random?user_id={alice.id}").headers["Location"].endswith("/")
    overview_denied = client.get(f"/get_overview?user_id={alice.id}")
    assert overview_denied.status_code == 200
    assert overview_denied.is_json is False

    # Admin IS allowed to scope explore endpoints to Alice's user_id.
    login_as(client, admin)
    admin_fresh = client.get(f"/fresh?user_id={alice.id}")
    assert admin_fresh.status_code == 302
    assert "/post/alicepub" in admin_fresh.headers["Location"]


def test_fresh_next_and_media_type_navigation_and_json_mode(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Verify /fresh, /next, media type filtering, JSON responses, and invalid media types."""
    author = make_user("navauthor", "pass12345", lister=True)
    p1 = insert_post(
        author.id, "txtold", ext="txt", mtype="text/plain", title="Old Text", date=100
    )

    p2 = insert_post(
        author.id, "imgmid", ext="png", mtype="image/png", title="Mid Image", date=200
    )

    p3 = insert_post(
        author.id, "txtnew", ext="txt", mtype="text/plain", title="New Text", date=300
    )

    login_as(client, author)

    # /fresh redirects to newest listed post (p3).
    fresh = client.get("/fresh")
    assert fresh.status_code == 302
    assert fresh.headers["Location"].endswith(f"/post/{p3.name}")

    # /fresh/image filters by media type and supports ?json=true.
    fresh_img = client.get("/fresh/image?json=true")
    assert fresh_img.status_code == 200
    assert fresh_img.get_json()["name"] == p2.name

    # /next steps chronologically backward from p3 -> p2 -> p1 and wraps back to p3.
    nxt1 = client.get(f"/next?post_id={p3.id}&json=true")
    assert nxt1.status_code == 200
    assert nxt1.get_json()["name"] == p2.name
    nxt2 = client.get(f"/next/text?post_id={p3.id}&json=true")
    assert nxt2.status_code == 200
    assert nxt2.get_json()["name"] == p1.name
    nxt_wrap = client.get(f"/next?post_id={p1.id}&json=true")
    assert nxt_wrap.status_code == 200
    assert nxt_wrap.get_json()["name"] == p3.name

    # Staying on the sole matching post for a media type returns 204 instead of reloading itself.
    nxt_solo = client.get(f"/next/image?post_id={p2.id}")
    assert nxt_solo.status_code == 204

    # A media type with zero matching posts returns 204 stay.
    nxt_empty = client.get(f"/next/flash?post_id={p3.id}")
    assert nxt_empty.status_code == 204

    # Unknown post_type returns over.jinja (200 HTML, not JSON or redirect).
    bad_type = client.get("/fresh/nonexistent_type?json=true")
    assert bad_type.status_code == 200
    assert bad_type.is_json is False


def test_random_post_avoids_immediate_repeats_and_resets_when_exhausted(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """/random tracks seen IDs in session and resets cleanly once all posts have been visited."""
    author = make_user("randauthor", "pass12345", lister=True)
    p1 = insert_post(author.id, "rand1", ext="txt", mtype="text/plain", date=100)
    p2 = insert_post(author.id, "rand2", ext="txt", mtype="text/plain", date=200)
    insert_post(
        author.id,
        "randpriv",
        ext="txt",
        mtype="text/plain",
        privacy="private",
        date=300,
    )

    login_as(client, author)
    r1 = client.get("/random?json=true")
    r2 = client.get("/random?json=true")
    assert r1.status_code == 200
    assert r2.status_code == 200
    first_id = r1.get_json()["id"]
    second_id = r2.get_json()["id"]

    # Two consecutive rolls across 2 listed posts must cover both without touching private post.
    assert {first_id, second_id} == {p1.id, p2.id}

    # A third roll exhausts unseen IDs, resets used_ids keeping the last one, and returns the other.
    r3 = client.get("/random?json=true")
    assert r3.status_code == 200
    assert r3.get_json()["id"] == first_id


def test_random_post_falls_back_when_only_one_option_exists(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """/random and /random/<type> still return the post when only one matching option exists."""
    author = make_user("soloauthor", "pass12345", lister=True)

    only_txt = insert_post(
        author.id, "solotxt", ext="txt", mtype="text/plain", date=100
    )

    login_as(client, author)

    # Repeated /random rolls with a single total post must keep landing on it instead of returning 204.
    for _ in range(3):
        resp = client.get("/random?json=true")
        assert resp.status_code == 200
        assert resp.get_json()["id"] == only_txt.id

    # Add a single image post; repeated /random/image rolls must also keep landing on it.
    only_img = insert_post(author.id, "soloimg", ext="png", mtype="image/png", date=200)

    for _ in range(3):
        resp = client.get("/random/image?json=true")
        assert resp.status_code == 200
        assert resp.get_json()["id"] == only_img.id

    # A media type with zero matching posts still returns 204 without breaking subsequent /random rolls.
    empty = client.get("/random/flash?json=true")
    assert empty.status_code == 204
    after = client.get("/random?json=true")
    assert after.status_code == 200
    assert after.get_json()["id"] == only_txt.id


def test_get_overview_returns_only_listed_items_and_respects_toggle(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
) -> None:
    """/get_overview returns public listed items for the requested media type and honors show_overview."""
    author = make_user("overauthor", "pass12345", lister=True)
    insert_post(
        author.id, "vidpub", ext="mp4", mtype="video/mp4", title="Public Clip", date=100
    )

    insert_post(
        author.id,
        "vidpriv",
        ext="mp4",
        mtype="video/mp4",
        title="Private Clip",
        privacy="private",
        date=200,
    )

    resp = client.get("/get_overview?media_type=video")
    assert resp.status_code == 200
    items = resp.get_json()["items"]
    names = [item["name"] for item in items]
    assert "vidpub" in names
    assert "vidpriv" not in names

    # Disabling show_overview returns over.jinja instead of JSON.
    config.show_overview = False
    disabled = client.get("/get_overview?media_type=video")
    assert disabled.status_code == 200
    assert disabled.is_json is False


def test_list_max_limits_apply_only_to_public_lists_not_user_history_or_admins(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """list_max_posts/list_max_reactions cap public listings but not own history or admins."""
    author = make_user("capauthor", "pass12345", lister=True, reader=True)
    viewer = make_user("capviewer", "pass12345", reader=True)
    admin = make_user("capadmin", "pass12345", admin=True)
    p1 = insert_post(author.id, "cap1", title="Cap Post 1", date=100)
    p2 = insert_post(author.id, "cap2", title="Cap Post 2", date=200)
    p3 = insert_post(author.id, "cap3", title="Cap Post 3", date=300)
    database.add_reaction(p1.id, author.id, "CapReact1")
    database.add_reaction(p2.id, author.id, "CapReact2")
    database.add_reaction(p3.id, author.id, "CapReact3")
    config.list_max_posts = 2
    config.list_max_reactions = 2

    # Public /list/posts and /list/reactions are capped for non-admin viewers.
    login_as(client, viewer)
    pub_posts = client.get("/list/posts").get_data(as_text=True)
    assert "Cap Post 3" in pub_posts
    assert "Cap Post 2" in pub_posts
    assert "Cap Post 1" not in pub_posts
    pub_reacts = client.get("/list/reactions").get_data(as_text=True)
    assert "CapReact3" in pub_reacts
    assert "CapReact2" in pub_reacts
    assert "CapReact1" not in pub_reacts

    # User's own history (You -> Browse) is uncapped for both posts and reactions.
    login_as(client, author)
    own_posts = client.get(f"/list/posts?user_id={author.id}").get_data(as_text=True)
    assert "Cap Post 1" in own_posts
    assert "Cap Post 2" in own_posts
    assert "Cap Post 3" in own_posts
    own_reacts_resp = client.get(f"/list/reactions?user_id={author.id}")
    own_reacts = own_reacts_resp.get_data(as_text=True)
    assert "CapReact1" in own_reacts
    assert "CapReact2" in own_reacts
    assert "CapReact3" in own_reacts

    # Admins are also uncapped on public /list/posts and /list/reactions.
    login_as(client, admin)
    admin_posts = client.get("/list/posts").get_data(as_text=True)
    assert "Cap Post 1" in admin_posts
    assert "Cap Post 2" in admin_posts
    assert "Cap Post 3" in admin_posts
    admin_reacts = client.get("/list/reactions").get_data(as_text=True)
    assert "CapReact1" in admin_reacts
    assert "CapReact2" in admin_reacts
    assert "CapReact3" in admin_reacts


def test_next_and_fresh_do_not_skip_same_second_posts(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """/fresh and /next break same-second timestamp ties using post ID descending."""
    author = make_user("tieauthor", "pass12345", lister=True)
    p1 = insert_post(author.id, "tie1", ext="txt", mtype="text/plain", date=500)
    p2 = insert_post(author.id, "tie2", ext="txt", mtype="text/plain", date=500)
    p3 = insert_post(author.id, "tie3", ext="txt", mtype="text/plain", date=500)
    login_as(client, author)
    fresh = client.get("/fresh")
    assert fresh.status_code == 302
    assert fresh.headers["Location"].endswith(f"/post/{p3.name}")
    nxt1 = client.get(f"/next?post_id={p3.id}&json=true")
    assert nxt1.status_code == 200
    assert nxt1.get_json()["name"] == p2.name
    nxt2 = client.get(f"/next?post_id={p2.id}&json=true")
    assert nxt2.status_code == 200
    assert nxt2.get_json()["name"] == p1.name
    nxt_wrap = client.get(f"/next?post_id={p1.id}&json=true")
    assert nxt_wrap.status_code == 200
    assert nxt_wrap.get_json()["name"] == p3.name


def test_next_respects_list_max_posts_and_wraps_to_newest(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Public /next stays within the newest list_max_posts and wraps to newest; own history and admins stay uncapped."""
    author = make_user("nextcapauthor", "pass12345", lister=True, reader=True)
    viewer = make_user("nextcapviewer", "pass12345", reader=True)
    admin = make_user("nextcapadmin", "pass12345", admin=True)
    p1 = insert_post(author.id, "ncap1", ext="txt", mtype="text/plain", date=100)
    p2 = insert_post(author.id, "ncap2", ext="txt", mtype="text/plain", date=200)
    p3 = insert_post(author.id, "ncap3", ext="txt", mtype="text/plain", date=300)
    p4 = insert_post(author.id, "ncap4", ext="txt", mtype="text/plain", date=400)
    config.list_max_posts = 2

    # Public viewer can only step through the newest 2 posts (p4 -> p3 -> p4).
    login_as(client, viewer)
    step1 = client.get(f"/next?post_id={p4.id}&json=true")
    assert step1.status_code == 200
    assert step1.get_json()["name"] == p3.name
    step2 = client.get(f"/next?post_id={p3.id}&json=true")
    assert step2.status_code == 200
    assert step2.get_json()["name"] == p4.name

    # Clicking /next from an older post outside the cap wraps straight to the newest post instead of walking further back.
    from_old = client.get(f"/next?post_id={p2.id}&json=true")
    assert from_old.status_code == 200
    assert from_old.get_json()["name"] == p4.name
    from_oldest = client.get(f"/next/text?post_id={p1.id}&json=true")
    assert from_oldest.status_code == 200
    assert from_oldest.get_json()["name"] == p4.name

    # User's own history (You -> Explore) is not capped by list_max_posts.
    login_as(client, author)
    own_step = client.get(f"/next?post_id={p3.id}&user_id={author.id}&json=true")
    assert own_step.status_code == 200
    assert own_step.get_json()["name"] == p2.name

    # Admins are also uncapped on public /next.
    login_as(client, admin)
    admin_step = client.get(f"/next?post_id={p3.id}&json=true")
    assert admin_step.status_code == 200
    assert admin_step.get_json()["name"] == p2.name
