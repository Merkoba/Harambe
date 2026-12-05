from __future__ import annotations

# Standard
from collections.abc import Callable
from dataclasses import asdict
from io import BytesIO

# Libraries
from flask.testing import FlaskClient

# Modules
import database
import post_procs
import react_procs
import user_procs
import utils
from config import config


def upload_sample_post(
    client: FlaskClient,
    content: bytes = b"sample body",
    filename: str = "hello.txt",
    title: str = "Original Title",
    privacy: str = "public",
) -> database.Post:
    """Upload a file as the currently logged-in user and return its DB row."""
    resp = client.post(
        "/",
        data={
            "file": (BytesIO(content), filename),
            "title": title,
            "privacy": privacy,
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 302
    name = resp.headers["Location"].split("?", 1)[0].rsplit("/", 1)[-1]
    posts = database.get_posts(name=name)
    assert len(posts) == 1
    return posts[0]


def test_post_edit_ownership_and_allow_edit_toggle(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Allow owner/admin edits, block other users, and respect allow_edit=False for non-admins."""
    alice = make_user("alice", "pass12345")
    bob = make_user("bob", "pass12345")
    admin = make_user("admin", "pass12345", admin=True)
    login_as(client, alice)
    db_post = upload_sample_post(client, title="Alpha")

    # Owner can edit title, description, privacy, and filename (with disk extension rename).
    t_resp = client.post(
        "/edit_title",
        json={"ids": [db_post.id], "title": "Beta"},
    )

    assert t_resp.status_code == 200
    assert t_resp.get_json()["title"] == "Beta"

    # Titles can't contain URLs or bare domains, matching the upload rule.
    for bad_title in ("see foo.com", "https://example.org"):
        url_resp = client.post(
            "/edit_title",
            json={"ids": [db_post.id], "title": bad_title},
        )

        assert url_resp.status_code == 400

    d_resp = client.post(
        "/edit_description",
        json={"ids": [db_post.id], "description": "Updated desc"},
    )

    assert d_resp.status_code == 200

    p_resp = client.post(
        "/edit_privacy",
        json={"ids": [db_post.id], "privacy": "private"},
    )

    assert p_resp.status_code == 200

    f_resp = client.post(
        "/edit_filename",
        json={"ids": [db_post.id], "filename": "renamed.md"},
    )

    assert f_resp.status_code == 200
    assert f_resp.get_json()["ext"] == "md"
    assert not (utils.files_dir() / f"{db_post.name}.txt").exists()
    assert (utils.files_dir() / f"{db_post.name}.md").is_file()

    # Non-owner Bob cannot edit or delete Alice's post, and cannot probe post_id existence via /delete_post.
    login_as(client, bob)

    assert (
        client.post(
            "/edit_title", json={"ids": [db_post.id], "title": "Hijack"}
        ).status_code
        == 400
    )

    non_owner_del = client.post("/delete_post", json={"post_id": db_post.id})
    missing_del = client.post("/delete_post", json={"post_id": 999999})
    assert non_owner_del.status_code == 400
    assert missing_del.status_code == 400
    assert non_owner_del.get_json()["message"] == missing_del.get_json()["message"]

    # When allow_delete is False, owner Alice cannot delete and the Delete menu item is hidden.
    config.allow_delete = False
    login_as(client, alice)

    assert 'id="edit_post_opts_delete"' not in client.get(
        f"/post/{db_post.name}"
    ).get_data(as_text=True)

    assert client.post("/delete_post", json={"post_id": db_post.id}).status_code == 400
    assert database.get_posts(post_id=db_post.id)
    config.allow_delete = True

    # When allow_edit is False, even owner Alice is blocked, while admin still succeeds.
    config.allow_edit = False
    login_as(client, alice)

    assert (
        client.post(
            "/edit_title", json={"ids": [db_post.id], "title": "Denied"}
        ).status_code
        == 400
    )

    login_as(client, admin)

    admin_edit = client.post(
        "/edit_title",
        json={"ids": [db_post.id], "title": "Admin Override"},
    )

    assert admin_edit.status_code == 200
    assert database.get_posts(post_id=db_post.id)[0].title == "Admin Override"


def test_post_deletion_cleans_up_file_sample_and_cascades_reactions(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Deleting a post removes its DB row, on-disk file, sample file, and linked reactions."""
    alice = make_user("alice", "pass12345")
    login_as(client, alice)
    db_post = upload_sample_post(client, content=b"bye", filename="bye.txt")
    sample_path = utils.samples_dir() / f"{db_post.name}.txt"
    sample_path.write_text("preview", encoding="utf-8")
    r_resp = client.post("/react", json={"post_id": db_post.id, "text": "first"})
    assert r_resp.status_code == 200
    assert len(database.get_reactions(post_id=db_post.id)) == 1
    del_resp = client.post("/delete_post", json={"post_id": db_post.id})
    assert del_resp.status_code == 200
    assert not database.get_posts(post_id=db_post.id)
    assert not database.get_reactions(post_id=db_post.id)
    assert not (utils.files_dir() / f"{db_post.name}.txt").exists()
    assert not sample_path.exists()


def test_post_cache_invalidation(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Edits and reactions invalidate cached post page data."""
    alice = make_user("alice", "pass12345")
    login_as(client, alice)
    db_post = upload_sample_post(client, title="Initial Title")

    # Populate post page cache.
    page_1 = client.get(f"/post/{db_post.name}")
    assert b"Initial Title" in page_1.data

    # Edit title and add a reaction; cached post view must immediately reflect updates.
    assert (
        client.post(
            "/edit_title",
            json={"ids": [db_post.id], "title": "Fresh Title"},
        ).status_code
        == 200
    )

    assert (
        client.post("/react", json={"post_id": db_post.id, "text": "cool"}).status_code
        == 200
    )

    page_2 = client.get(f"/post/{db_post.name}")
    assert b"Fresh Title" in page_2.data
    assert b"cool" in page_2.data


def test_ip_address_never_leaks_to_public_serialization_or_non_admin_sort(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Ensure Post and Reaction IP addresses are omitted from serialization and non-admin sort."""
    alice = make_user("alice", "pass12345")
    login_as(client, alice)

    up = client.post(
        "/",
        data={"file": (BytesIO(b"hello"), "ip.txt"), "title": "IP Check"},
        content_type="multipart/form-data",
        environ_base={"REMOTE_ADDR": "203.0.113.77"},
    )

    assert up.status_code == 302
    post_name = up.headers["Location"].split("?", 1)[0].rsplit("/", 1)[-1]
    db_post = database.get_posts(name=post_name)[0]
    assert db_post.ip == "203.0.113.77"

    react_resp = client.post(
        "/react",
        json={"post_id": db_post.id, "text": "hello"},
        environ_base={"REMOTE_ADDR": "198.51.100.42"},
    )

    assert react_resp.status_code == 200
    react_json = react_resp.get_json()
    assert "ip" not in react_json["reaction"]
    assert "198.51.100.42" not in react_resp.get_data(as_text=True)

    # /data JSON must not contain any IP fields or values.
    data_resp = client.get(f"/data/{post_name}")
    assert data_resp.status_code == 200
    data_body = data_resp.get_data(as_text=True)
    assert "203.0.113.77" not in data_body
    assert "198.51.100.42" not in data_body

    # Dataclass asdict() must not include `ip` even when include_ip=True.
    made_post = post_procs.make_post(db_post, utils.now(), include_ip=True)
    assert made_post.ip == "203.0.113.77"
    assert "ip" not in asdict(made_post)
    db_reaction = database.get_reactions(post_id=db_post.id)[0]
    made_reaction = react_procs.make_reaction(db_reaction, utils.now(), include_ip=True)
    assert made_reaction.ip == "198.51.100.42"
    assert "ip" not in made_reaction.to_dict()

    # Non-admin sort validation rejects `ip_asc`, while admin allows it.
    assert post_procs.valid_post_sort("ip_asc", admin=False) == "date_asc"
    assert post_procs.valid_post_sort("ip_asc", admin=True) == "ip_asc"
    assert react_procs.valid_reaction_sort("ip_desc", admin=False) == "date_asc"
    assert react_procs.valid_reaction_sort("ip_desc", admin=True) == "ip_desc"


def test_reactions_lifecycle_ownership_and_limits(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Verify reaction add/edit/delete permissions, URL rejection, and per-user/post caps."""
    alice = make_user("alice", "pass12345")
    bob = make_user("bob", "pass12345")
    admin = make_user("admin", "pass12345", admin=True)
    login_as(client, alice)
    db_post = upload_sample_post(client, title="React Target")

    # URLs inside reaction text are rejected.
    url_react = client.post(
        "/react",
        json={"post_id": db_post.id, "text": "visit https://spam.example"},
    )

    assert url_react.status_code == 400

    # Valid reaction creation.
    add_resp = client.post("/react", json={"post_id": db_post.id, "text": "great post"})
    assert add_resp.status_code == 200
    reaction_id = add_resp.get_json()["reaction"]["id"]

    # Owner can edit their reaction.
    edit_resp = client.post(
        "/edit_reaction",
        json={"id": reaction_id, "text": "edited reaction"},
    )

    assert edit_resp.status_code == 200
    assert edit_resp.get_json()["reaction"]["value"] == "edited reaction"

    # Bob cannot edit or delete Alice's reaction.
    login_as(client, bob)

    assert (
        client.post(
            "/edit_reaction",
            json={"id": reaction_id, "text": "bob hijack"},
        ).status_code
        == 400
    )

    assert client.post("/delete_reaction", json={"id": reaction_id}).status_code == 400

    # Per-user reaction limit enforced.
    config.max_user_reactions = 1

    assert (
        client.post(
            "/react", json={"post_id": db_post.id, "text": "bob one"}
        ).status_code
        == 200
    )

    over_user_limit = client.post(
        "/react",
        json={"post_id": db_post.id, "text": "bob two"},
    )

    assert over_user_limit.status_code == 400
    assert "more reactions" in over_user_limit.get_json()["message"]

    # Post-wide reaction limit enforced (currently 2 reactions: Alice + Bob).
    config.max_user_reactions = 5
    config.post_reaction_limit = 2
    login_as(client, admin)

    over_post_limit = client.post(
        "/react",
        json={"post_id": db_post.id, "text": "third"},
    )

    assert over_post_limit.status_code == 400
    assert "limit reached" in over_post_limit.get_json()["message"]

    # reactions_enabled=False blocks new reactions.
    config.post_reaction_limit = 10
    config.reactions_enabled = False
    disabled_react = client.post("/react", json={"post_id": db_post.id, "text": "off"})
    assert disabled_react.status_code == 400

    # Admin can delete Alice's reaction even when allow_edit=False.
    config.allow_edit = False
    del_resp = client.post("/delete_reaction", json={"id": reaction_id})
    assert del_resp.status_code == 200
    assert react_procs.get_reaction(reaction_id) is None


def test_post_commands_more_template_and_effect_params(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Render the More command menu with Copy URL, Current Time, React, Download, and Reset All."""
    alice = make_user("alice", "pass12345")
    login_as(client, alice)
    db_post = upload_sample_post(client, title="Effects Post")

    resp = client.get(
        f"/post/{db_post.name}?pitch=0.85&reverb=high&bass=boost&treble=cut&t=42",
    )

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'id="video_commands_opts_more"' in html
    assert ">More<" in html
    assert 'id="template_video_reverb_opts"' in html
    assert 'id="video_reverb_opts_low"' in html
    assert 'id="video_reverb_opts_mid"' in html
    assert 'id="video_reverb_opts_high"' in html
    assert 'id="template_video_more_opts"' in html
    assert 'id="video_more_opts_copy_url"' in html
    assert ">Copy URL<" in html
    assert 'id="video_more_opts_time"' in html
    assert "Current Time" in html
    assert 'id="video_more_opts_react"' in html
    assert ">React<" in html
    assert 'id="video_more_opts_download"' in html
    assert ">Download<" in html
    assert 'id="video_more_opts_reset_all"' in html
    assert "Reset All" in html
    assert 'id="video_commands_opts_copy_url"' not in html
    assert 'id="template_video_copy_url_opts"' not in html
    assert "video_commands_opts_auto" not in html
    assert "Leave it to luck" not in html
    assert "auto_video_feedback" not in html

    # When reactions are disabled, the More menu omits the React share button.
    config.reactions_enabled = False
    disabled_resp = client.get(f"/post/{db_post.name}")
    assert disabled_resp.status_code == 200
    assert 'id="video_more_opts_react"' not in disabled_resp.get_data(as_text=True)


def test_cmd_link_reactions_allowed_by_validation(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Allow /cmd/... audio filter links inside reactions when creating and editing."""
    alice = make_user("alice", "pass12345")
    login_as(client, alice)
    db_post = upload_sample_post(client, title="Audio Effects Target")

    add_resp = client.post(
        "/react",
        json={
            "post_id": db_post.id,
            "text": "dreamy mix /cmd/pitch=0.85&reverb=high&bass=boost",
        },
    )

    assert add_resp.status_code == 200
    reaction = add_resp.get_json()["reaction"]
    assert "/cmd/pitch=0.85&reverb=high&bass=boost" in reaction["value"]

    edit_resp = client.post(
        "/edit_reaction",
        json={
            "id": reaction["id"],
            "text": "nightcore /cmd/speed=1.25&treble=cut or /cmd/reset",
        },
    )

    assert edit_resp.status_code == 200
    assert "/cmd/speed=1.25&treble=cut" in edit_resp.get_json()["reaction"]["value"]


def test_react_blocks_private_post_id_enumeration_and_missing_posts(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """POST /react rejects nonexistent IDs cleanly and blocks probing private/unlisted posts by ID."""
    alice = make_user("alice", "pass12345", lister=True)
    quiet = make_user("quiet", "pass12345", lister=False)
    bob = make_user("bob", "pass12345", reacter=True, reader=False)
    admin = make_user("admin", "pass12345", admin=True)

    # Alice uploads one private post and one public post.
    login_as(client, alice)

    priv_post = upload_sample_post(
        client, content=b"secret body", title="Top Secret", privacy="private"
    )

    pub_post = upload_sample_post(
        client, content=b"public body", title="Public Post", privacy="public"
    )

    # Non-lister uploads a post marked public (still unlisted from public listings).
    login_as(client, quiet)

    unlisted_post = upload_sample_post(
        client, content=b"quiet body", title="Quiet Upload", privacy="public"
    )

    # Bob probes a nonexistent ID: must get 400 "Post not found" (not 500 IntegrityError).
    login_as(client, bob)
    missing = client.post("/react", json={"post_id": 999999, "text": "probe"})
    assert missing.status_code == 400
    assert missing.get_json()["message"] == "Post not found"

    # Bob probes Alice's private post by sequential ID alone: identical 400 response, zero leak.
    priv_probe = client.post("/react", json={"post_id": priv_post.id, "text": "probe"})
    assert priv_probe.status_code == 400
    assert priv_probe.get_json()["message"] == "Post not found"
    assert priv_post.name not in priv_probe.get_data(as_text=True)
    assert "Top Secret" not in priv_probe.get_data(as_text=True)
    assert not database.get_reactions(post_id=priv_post.id)

    # Wrong post_name also fails identically.
    wrong_slug = client.post(
        "/react",
        json={"post_id": priv_post.id, "post_name": "wrongslug0", "text": "probe"},
    )

    assert wrong_slug.status_code == 400
    assert wrong_slug.get_json()["message"] == "Post not found"

    # Non-lister's unlisted post also cannot be probed by sequential ID alone.
    unlisted_probe = client.post(
        "/react", json={"post_id": unlisted_post.id, "text": "probe"}
    )

    assert unlisted_probe.status_code == 400
    assert unlisted_probe.get_json()["message"] == "Post not found"

    # When list_private is True and Bob is not a reader, even public posts require post_name.
    config.list_private = True
    pub_probe = client.post("/react", json={"post_id": pub_post.id, "text": "probe"})
    assert pub_probe.status_code == 400
    assert pub_probe.get_json()["message"] == "Post not found"

    # When Bob actually has the shared private link (matching post_name), reacting works.
    shared_ok = client.post(
        "/react",
        json={"post_id": priv_post.id, "post_name": priv_post.name, "text": "nice"},
    )

    assert shared_ok.status_code == 200
    assert shared_ok.get_json()["reaction"]["pname"] == priv_post.name

    # Owner and admin can react to the private post by post_id alone.
    login_as(client, alice)
    owner_ok = client.post("/react", json={"post_id": priv_post.id, "text": "mine"})
    assert owner_ok.status_code == 200
    login_as(client, admin)
    admin_ok = client.post("/react", json={"post_id": priv_post.id, "text": "mod"})
    assert admin_ok.status_code == 200


def test_archive_post_reactions_have_zip_media_type_and_filter(
    client: FlaskClient,
    make_user: Callable[..., user_procs.User],
    login_as: Callable[[FlaskClient, user_procs.User], None],
) -> None:
    """Reactions on archive posts resolve media_type='zip' and match media_type=zip filtering."""
    alice = make_user("zipauthor", "pass12345", lister=True)

    database.add_post(
        alice.id,
        "archive1234",
        "zip",
        "Archive Post",
        "bundle.zip",
        "application/zip",
        128,
        "hash_zip",
        "public",
        "",
        "",
        ip="127.0.0.1",
    )

    zip_post = database.get_posts(name="archive1234")[0]
    login_as(client, alice)

    react_resp = client.post(
        "/react", json={"post_id": zip_post.id, "text": "nice zip"}
    )

    assert react_resp.status_code == 200
    assert react_resp.get_json()["reaction"]["media_type"] == "zip"

    # Exercise both the SQL fast path and the Python query-filter path for media_type=zip.
    reactions, total, _ = react_procs.get_reactions(media_type="zip", only_listed=True)
    assert total == "1"
    assert len(reactions) == 1
    assert reactions[0].pname == "archive1234"

    filtered, ftotal, _ = react_procs.get_reactions(
        query="nice", media_type="zip", only_listed=True
    )

    assert ftotal == "1"
    assert len(filtered) == 1
    assert filtered[0].pname == "archive1234"
