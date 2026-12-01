from __future__ import annotations

# Standard
from collections.abc import Callable
from io import BytesIO

# Libraries
from flask.testing import FlaskClient

# Modules
import database
import user_procs
import utils
from config import config


def seed_user_post(
    client: FlaskClient,
    login_as: Callable[[FlaskClient, user_procs.User], None],
    user: user_procs.User,
    *,
    content: bytes = b"file body",
    filename: str = "item.txt",
    title: str = "Seed Post",
    privacy: str = "public",
    remote_addr: str = "198.51.100.10",
) -> database.Post:
    """Upload a post as `user`, create a matching sample file, and return its DB row."""
    login_as(client, user)

    resp = client.post(
        "/",
        data={
            "file": (BytesIO(content), filename),
            "title": title,
            "privacy": privacy,
        },
        content_type="multipart/form-data",
        environ_base={"REMOTE_ADDR": remote_addr},
    )

    assert resp.status_code == 302
    slug = resp.headers["Location"].split("?", 1)[0].rsplit("/", 1)[-1]
    (utils.samples_dir() / f"{slug}.txt").write_text("sample", encoding="utf-8")
    rows = database.get_posts(name=slug)
    assert len(rows) == 1
    return rows[0]


def test_edit_user_create_update_and_admin_self_protection(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Admins can create/edit users, keep session on own password change, and cannot strip own admin."""
    admin = make_user("rootadmin", "adminpass123", admin=True)
    login_as(client, admin)

    # 1. Create a new user via /edit_user.
    create_resp = client.post(
        "/edit_user",
        data={
            "username": "charlie",
            "password": "charliepass",
            "name": "Charlie",
            "rpm": "25",
            "max_size": "50",
            "mark": "ch",
            "reader": "on",
            "lister": "on",
            "poster": "on",
            "reacter": "on",
            "mage": "on",
            "apiuser": "on",
        },
    )

    assert create_resp.status_code == 302
    assert "/admin/users" in create_resp.headers["Location"]
    charlie = user_procs.get_user(username="charlie")
    assert charlie is not None
    assert charlie.name == "Charlie"
    assert charlie.rpm == 25
    assert charlie.max_size == 50
    assert charlie.mark == "ch"
    assert charlie.mage is True
    assert charlie.apiuser is True
    assert charlie.admin is False

    # 2. Duplicate username is rejected.
    dup_resp = client.post(
        "/edit_user",
        data={"username": "charlie", "password": "anotherpassword"},
    )

    assert dup_resp.status_code == 200
    assert b"Username already exists" in dup_resp.data

    # 3. Edit existing user permissions and display name without requiring a new password.
    edit_resp = client.post(
        f"/edit_user/{charlie.id}",
        data={
            "username": "charlie",
            "password": "",
            "name": "Charles",
            "rpm": "10",
            "max_size": "20",
            "mark": "ch",
            "reader": "on",
        },
    )

    assert edit_resp.status_code == 200
    assert b"Updated" in edit_resp.data
    updated_charlie = user_procs.get_user(charlie.id)
    assert updated_charlie is not None
    assert updated_charlie.name == "Charles"
    assert updated_charlie.poster is False
    assert updated_charlie.mage is False

    # 4. Admin editing self without `admin` checkbox still retains admin=True, and password change keeps session valid.
    self_edit = client.post(
        f"/edit_user/{admin.id}",
        data={
            "username": "rootadmin",
            "password": "newadminpass456",
            "name": "Root Admin",
            "rpm": "0",
            "max_size": "0",
            "mark": "",
            "reader": "on",
        },
    )

    assert self_edit.status_code == 200
    refreshed_admin = user_procs.get_user(admin.id)
    assert refreshed_admin is not None
    assert refreshed_admin.admin is True

    # Session pw_token was rotated so admin remains authenticated.
    assert client.get("/admin/users").status_code == 200

    # 5. /mod_user also forbids an admin from removing their own admin status.
    self_demote = client.post(
        "/mod_user",
        json={"ids": [admin.id], "what": "admin", "value": False, "vtype": "bool"},
    )

    assert self_demote.status_code == 400
    assert "own admin status" in self_demote.get_json()["message"]


def test_delete_users_and_delete_normal_users_cleanup_and_admin_preservation(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """User deletion cleans up disk files/samples and cascades DB rows while protecting admins."""
    admin_1 = make_user("admin1", "pass12345", admin=True)
    admin_2 = make_user("admin2", "pass12345", admin=True)
    alice = make_user("alice", "pass12345", admin=False)
    bob = make_user("bob", "pass12345", admin=False)

    admin_post = seed_user_post(
        client, login_as, admin_2, content=b"keep me", title="Admin Keep"
    )

    alice_post = seed_user_post(
        client, login_as, alice, content=b"alice data", title="Alice File"
    )

    bob_post = seed_user_post(
        client, login_as, bob, content=b"bob data", title="Bob File"
    )

    database.add_reaction(admin_post.id, alice.id, "from alice")
    login_as(client, admin_1)

    # Admin cannot delete themselves.
    self_del = client.post("/delete_users", json={"ids": [admin_1.id]})
    assert self_del.status_code == 400
    assert "delete yourself" in self_del.get_json()["message"]

    # Deleting Alice removes her user row, posts, reactions, uploaded file, and sample.
    del_alice = client.post("/delete_users", json={"ids": [alice.id]})
    assert del_alice.status_code == 200
    assert user_procs.get_user(alice.id) is None
    assert not database.get_posts(name=alice_post.name)
    assert not database.get_reactions(post_id=admin_post.id)
    assert not (utils.files_dir() / f"{alice_post.name}.txt").exists()
    assert not (utils.samples_dir() / f"{alice_post.name}.txt").exists()

    # /delete_normal_users deletes Bob and his artifacts while preserving both admins and admin_post.
    del_norm = client.post("/delete_normal_users")
    assert del_norm.status_code == 200
    assert user_procs.get_user(bob.id) is None
    assert not database.get_posts(name=bob_post.name)
    assert not (utils.files_dir() / f"{bob_post.name}.txt").exists()
    assert not (utils.samples_dir() / f"{bob_post.name}.txt").exists()
    assert user_procs.get_user(admin_1.id) is not None
    assert user_procs.get_user(admin_2.id) is not None
    assert database.get_posts(name=admin_post.name)
    assert (utils.files_dir() / f"{admin_post.name}.txt").is_file()


def test_admin_bulk_delete_posts_and_reactions(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Verify /delete_posts, /delete_all_posts, /delete_reactions, and /delete_all_reactions."""
    admin = make_user("modadmin", "pass12345", admin=True)
    user = make_user("poster1", "pass12345")
    p1 = seed_user_post(client, login_as, user, content=b"one", title="Post One")
    p2 = seed_user_post(client, login_as, user, content=b"two", title="Post Two")
    p3 = seed_user_post(client, login_as, user, content=b"three", title="Post Three")
    r1 = database.add_reaction(p1.id, user.id, "react 1")
    r2 = database.add_reaction(p2.id, user.id, "react 2")
    r3 = database.add_reaction(p2.id, user.id, "react 3")
    assert r1 is not None
    assert r2 is not None
    assert r3 is not None
    login_as(client, admin)

    # Delete a specific reaction.
    assert client.post("/delete_reactions", json={"ids": [r2]}).status_code == 200
    assert len(database.get_reactions(post_id=p2.id)) == 1

    # Delete all reactions.
    assert client.post("/delete_all_reactions").status_code == 200
    assert database.get_reactions() == []

    # Delete specific posts (p1, p2) leaving p3 intact.
    assert client.post("/delete_posts", json={"ids": [p1.id, p2.id]}).status_code == 200
    assert not database.get_posts(post_id=p1.id)
    assert not database.get_posts(post_id=p2.id)
    assert not (utils.files_dir() / f"{p1.name}.txt").exists()
    assert database.get_posts(post_id=p3.id)

    # Delete all remaining posts and disk artifacts.
    assert client.post("/delete_all_posts").status_code == 200
    assert database.get_posts() == []
    assert not (utils.files_dir() / f"{p3.name}.txt").exists()


def test_admin_pages_search_sort_and_pagination(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Admin panels support search queries, admin IP sorting, and page/page_size pagination."""
    admin = make_user("superadmin", "pass12345", admin=True)
    alice = make_user("alice", "pass12345", name="Alice Wonderland")
    bob = make_user("bob", "pass12345", name="Bob Builder")

    p1 = seed_user_post(
        client,
        login_as,
        alice,
        content=b"alpha",
        title="UniqueAlphaPost",
        privacy="private",
        remote_addr="203.0.113.11",
    )

    seed_user_post(
        client,
        login_as,
        bob,
        content=b"beta",
        title="UniqueBetaPost",
        privacy="public",
        remote_addr="203.0.113.22",
    )

    database.add_reaction(p1.id, bob.id, "FindableReactionText", ip="198.51.100.55")
    login_as(client, admin)

    # /admin/posts shows private posts, supports query search, IP sort, and pagination.
    search_posts = client.get("/admin/posts?query=UniqueAlphaPost&sort=ip_asc")
    assert search_posts.status_code == 200
    posts_html = search_posts.get_data(as_text=True)
    assert "UniqueAlphaPost" in posts_html
    assert "UniqueBetaPost" not in posts_html
    assert "203.0.113.11" in posts_html
    page_1 = client.get("/admin/posts?page=1&page_size=1&sort=id_asc")
    page_2 = client.get("/admin/posts?page=2&page_size=1&sort=id_asc")
    assert page_1.status_code == 200
    assert page_2.status_code == 200
    assert "UniqueAlphaPost" in page_1.get_data(as_text=True)
    assert "UniqueBetaPost" not in page_1.get_data(as_text=True)
    assert "UniqueBetaPost" in page_2.get_data(as_text=True)

    # /admin/users search matches display name/username.
    users_resp = client.get("/admin/users?query=Wonderland")
    assert users_resp.status_code == 200
    users_html = users_resp.get_data(as_text=True)
    assert "alice" in users_html
    assert "bob" not in users_html

    # /admin/reactions displays reactions on private posts and admin IP column.
    reacts_resp = client.get("/admin/reactions?query=FindableReactionText&sort=ip_desc")
    assert reacts_resp.status_code == 200
    reacts_html = reacts_resp.get_data(as_text=True)
    assert "FindableReactionText" in reacts_html
    assert "198.51.100.55" in reacts_html

    # Unknown /admin/<what> redirects back to default URL.
    unknown = client.get("/admin/unknown")
    assert unknown.status_code == 302
    assert unknown.headers["Location"].endswith("/")


def test_admin_deletion_guardrails_allow_delete_payload_size_and_templates(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Verify allow_delete enforcement, non-dict JSON handling, 250-item batches, and template guards."""
    admin = make_user("deladmin", "pass12345", admin=True)
    member = make_user("delmember", "pass12345")
    post = seed_user_post(client, login_as, member, content=b"keep", title="Guarded")

    # Seed an extra sample extension to ensure delete_sample cleans all extensions.
    extra_sample = utils.samples_dir() / f"{post.name}.jpg"
    extra_sample.write_bytes(b"fakejpg")

    database.add_reaction(post.id, member.id, "hello")
    login_as(client, admin)

    # 1. When allow_delete is False, all post delete endpoints reject with 400 and leave data intact.
    config.allow_delete = False
    r_bulk = client.post("/delete_posts", json={"ids": [post.id]})
    r_one = client.post("/delete_post", json={"post_id": post.id})
    r_all = client.post("/delete_all_posts")
    assert r_bulk.status_code == 400
    assert r_one.status_code == 400
    assert r_all.status_code == 400
    assert database.get_posts(post_id=post.id)
    assert (utils.files_dir() / f"{post.name}.txt").is_file()
    assert (utils.samples_dir() / f"{post.name}.txt").is_file()
    assert extra_sample.is_file()
    config.allow_delete = True

    # 2. Non-dict JSON payloads return clean 400 errors instead of 500 AttributeError.
    for path in (
        "/delete_posts",
        "/delete_post",
        "/delete_users",
        "/delete_reactions",
        "/delete_messages",
        "/edit_title",
        "/edit_description",
        "/edit_filename",
        "/edit_privacy",
        "/mod_user",
        "/edit_reaction",
        "/inbox/read",
    ):
        assert client.post(path, json=[1, 2]).status_code == 400
        assert client.post(path, json="invalid").status_code == 400

    # 3. Full-page 250-ID bulk edit and delete payloads do not fail with 413 POST too big.
    big_ids = [post.id, *range(900_000, 900_249)]
    big_user_ids = [member.id, *range(900_000, 900_249)]

    assert (
        client.post("/edit_title", json={"ids": big_ids, "title": "Bulk"}).status_code
        == 400
    )

    assert (
        client.post(
            "/edit_privacy", json={"ids": big_ids, "privacy": "private"}
        ).status_code
        == 400
    )

    assert (
        client.post(
            "/mod_user",
            json={"ids": big_user_ids, "what": "poster", "value": 1, "vtype": "bool"},
        ).status_code
        == 200
    )

    assert (
        client.post("/inbox/read", json={"ids": big_ids, "read": True}).status_code
        == 200
    )

    big_resp = client.post("/delete_posts", json={"ids": big_ids})
    assert big_resp.status_code == 200
    assert not database.get_posts(post_id=post.id)
    assert not (utils.samples_dir() / f"{post.name}.txt").exists()
    assert not extra_sample.exists()

    # 4. /edit_user shows Delete menu (hiding Delete User on self) and omits the dead /delete_user/ href.
    self_edit_html = client.get(f"/edit_user/{admin.id}").get_data(as_text=True)
    other_edit_html = client.get(f"/edit_user/{member.id}").get_data(as_text=True)
    assert 'id="delete"' in self_edit_html
    assert 'id="user_delete_opts_posts"' in self_edit_html
    assert 'id="user_delete_opts_reactions"' in self_edit_html
    assert 'id="user_delete_opts_user"' not in self_edit_html
    assert 'id="delete"' in other_edit_html
    assert 'id="user_delete_opts_posts"' in other_edit_html
    assert 'id="user_delete_opts_reactions"' in other_edit_html
    assert 'id="user_delete_opts_user"' in other_edit_html
    assert "/delete_user/" not in other_edit_html

    # 5. /list/reactions omits admin selection checkboxes while /admin/reactions renders them.
    post2 = seed_user_post(client, login_as, member, content=b"two", title="Public Two")
    database.add_reaction(post2.id, member.id, "public react")
    login_as(client, admin)
    list_reacts_html = client.get("/list/reactions").get_data(as_text=True)
    admin_reacts_html = client.get("/admin/reactions").get_data(as_text=True)
    assert 'class="select_checkbox"' not in list_reacts_html
    assert 'class="select_checkbox"' in admin_reacts_html


def test_delete_user_posts_and_reactions_endpoints(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Admins can delete a user's posts or reactions independently without deleting the user."""
    admin = make_user("menuadmin", "pass12345", admin=True)
    alice = make_user("menualice", "pass12345")
    bob = make_user("menubob", "pass12345")
    alice_p1 = seed_user_post(client, login_as, alice, content=b"a1", title="Alice 1")
    alice_p2 = seed_user_post(client, login_as, alice, content=b"a2", title="Alice 2")
    bob_p1 = seed_user_post(client, login_as, bob, content=b"b1", title="Bob 1")
    database.add_reaction(bob_p1.id, alice.id, "alice on bob")
    database.add_reaction(alice_p1.id, alice.id, "alice on self")
    database.add_reaction(bob_p1.id, bob.id, "bob on bob")

    # Non-admin is redirected to /login.
    login_as(client, alice)
    r_posts = client.post("/delete_user_posts", json={"user_id": alice.id})
    r_reacts = client.post("/delete_user_reactions", json={"user_id": alice.id})
    assert r_posts.status_code == 302
    assert r_reacts.status_code == 302

    login_as(client, admin)

    # Non-dict JSON and unknown users return clean 400 errors.
    for path in ("/delete_user_posts", "/delete_user_reactions"):
        assert client.post(path, json=[1]).status_code == 400
        assert client.post(path, json={"user_id": 999999}).status_code == 400

    # Delete Alice's reactions: removes only Alice's reactions, keeps Bob's reaction and all posts.
    del_reacts = client.post("/delete_user_reactions", json={"user_id": alice.id})
    assert del_reacts.status_code == 200
    assert del_reacts.get_json()["deleted"] == 2
    assert database.get_reactions(user_id=alice.id) == []
    assert len(database.get_reactions(user_id=bob.id)) == 1
    assert len(database.get_posts(user_id=alice.id)) == 2

    # allow_delete=False blocks /delete_user_posts and hides Delete Posts in /edit_user.
    config.allow_delete = False
    alice_edit_html = client.get(f"/edit_user/{alice.id}").get_data(as_text=True)
    blocked_posts = client.post("/delete_user_posts", json={"user_id": alice.id})
    assert 'id="user_delete_opts_posts"' not in alice_edit_html
    assert blocked_posts.status_code == 400
    assert len(database.get_posts(user_id=alice.id)) == 2
    config.allow_delete = True

    # Delete Alice's posts: removes Alice's posts/files/samples while preserving Alice's account and Bob's post.
    del_posts = client.post("/delete_user_posts", json={"user_id": alice.id})
    assert del_posts.status_code == 200
    assert del_posts.get_json()["deleted"] == 2
    assert database.get_posts(user_id=alice.id) == []
    assert not (utils.files_dir() / f"{alice_p1.name}.txt").exists()
    assert not (utils.files_dir() / f"{alice_p2.name}.txt").exists()
    assert not (utils.samples_dir() / f"{alice_p1.name}.txt").exists()
    assert not (utils.samples_dir() / f"{alice_p2.name}.txt").exists()
    assert user_procs.get_user(alice.id) is not None
    assert database.get_posts(post_id=bob_p1.id)
    assert (utils.files_dir() / f"{bob_p1.name}.txt").is_file()
