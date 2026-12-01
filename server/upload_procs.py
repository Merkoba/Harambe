from __future__ import annotations

# Standard
import contextlib
import tempfile
import zipfile
import hashlib
import mimetypes
from typing import Any
from pathlib import Path
from io import BytesIO

# Libraries
import ulid
from flask import Request
from werkzeug.datastructures import FileStorage

# Modules
import utils
import database
import post_procs
import user_procs
import magic_procs
import sample_procs
from config import config
from user_procs import User


MadeURL = tuple[str, str, bytes | None, str]
MAX_NAME_ATTEMPTS = 20


def error(s: str) -> tuple[bool, str]:
    return False, f"Error: {s}"


def generate_name(user: User) -> str:
    """Build a candidate post name from a fresh ULID."""
    u = ulid.new()

    # Keep timestamp chars 2..7 for coarse chronological sorting (chars 0..1 stay
    # '01' until Sep 2039) and append the random tail for 4+ random chars at length 10.
    raw = f"{u.str[2:8]}{u.str[10:]}"
    name = raw[: config.get_post_name_length()].strip()

    if user.mark:
        name = f"{name}_{user.mark}".strip()

    if not config.uppercase_names:
        name = name.lower()

    return name


def get_name(user: User, max_attempts: int = MAX_NAME_ATTEMPTS) -> str:
    """Generate a post name that does not already exist in the database."""

    for _ in range(max_attempts):
        name = generate_name(user)

        if not database.post_name_exists(name):
            return name

    raise RuntimeError("Could not generate a unique post name")


def make_zip(files: list[FileStorage]) -> bytes:
    buffer = BytesIO()
    clevel = config.zip_level
    fixed_time = (1980, 1, 1, 0, 0, 0)

    with zipfile.ZipFile(
        buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=clevel
    ) as zipf:
        for file in sorted(files, key=lambda f: f.filename or ""):
            content = file.read()
            filename = Path(file.filename or "unknown").name
            zip_info = zipfile.ZipInfo(filename)
            zip_info.date_time = fixed_time
            zip_info.comment = b""
            zip_info.extra = b""
            zip_info.create_system = 0
            zip_info.create_version = 20
            zip_info.extract_version = 20
            zip_info.external_attr = 0
            zipf.writestr(zip_info, content)
            file.seek(0)

    buffer.seek(0)
    return buffer.getvalue()


def check_hash(content: bytes) -> tuple[str, str]:
    file_hash = hashlib.sha256(content).hexdigest()

    if not config.allow_same_hash:
        # SECURITY: only dedupe against public posts, otherwise uploading the
        # same file would reveal the name (and URL) of someone's private post
        existing = database.get_posts(file_hash=file_hash, only_public=True)

        if existing:
            return file_hash, existing[0].name

    return file_hash, ""


def strip_metadata_bytes(content: bytes, ext: str) -> bytes:
    """Strip embedded metadata in a temp file before hashing and publishing."""
    if not content:
        return content

    with tempfile.TemporaryDirectory(prefix="harambe_meta_") as tmp_dir:
        tmp_path = Path(tmp_dir) / f"upload{ext}"
        tmp_path.write_bytes(content)
        utils.remove_metadata(tmp_path)
        return tmp_path.read_bytes()


def make_file(
    text: str, filename: str, files: list[FileStorage], seen_files: set[str]
) -> None:
    text_io = BytesIO(text.encode("utf-8"))
    mtype, _ = mimetypes.guess_type(filename)
    mtype = mtype or "text/plain"

    text_file = FileStorage(
        stream=text_io,
        filename=filename,
        name="file",
        content_type=mtype,
    )

    files.append(text_file)
    seen_files.add(filename)


def make_url_file(
    url: str, files: list[FileStorage], seen_files: set[str]
) -> MadeURL | None:
    if not url:
        return None

    if len(url) > config.max_url_length:
        return None

    make_file(url, "url.txt", files, seen_files)

    if config.fetch_youtube and utils.is_youtube_url(url):
        ans_1 = utils.get_youtube_info(url)

        if ans_1:
            title, description, content = ans_1
            return title, description, content, "jpg"
    elif config.fetch_url:
        ans_2 = utils.get_url_info(url)
        info = url
        title = ""
        description = ""

        if ans_2:
            if ans_2[0]:
                title = ans_2[0]
                info += f"\n\n{ans_2[0]}"

            if ans_2[1]:
                info += f"\n\n{ans_2[1]}"
                description = ans_2[1]

        content = info.encode("utf-8")

        if len(content) > config.sample_text_bytes:
            content = content[: config.sample_text_bytes]

        return title, description, content, "txt"

    return None


def make_empty_file(files: list[FileStorage], seen_files: set[str]) -> None:
    empty_file = FileStorage(
        stream=BytesIO(b""),
        filename="empty.txt",
        name="file",
        content_type="text/plain",
    )

    files.append(empty_file)
    seen_files.add("empty.txt")


def make_archive_files(
    archive_info: list[tuple[str, bytes, int]],
    files: list[FileStorage],
    seen_files: set[str],
) -> None:
    for filename, content, _ in archive_info:
        if filename in seen_files:
            continue

        mtype, _ = mimetypes.guess_type(filename)
        mtype = mtype or "application/octet-stream"
        content_stream = BytesIO(content)

        archive_file = FileStorage(
            stream=content_stream,
            filename=filename,
            name="file",
            content_type=mtype,
        )

        files.append(archive_file)
        seen_files.add(filename)


def make_text_files(
    request: Request, files: list[FileStorage], seen_files: set[str]
) -> int:
    num = 0
    pastebins = request.form.getlist("pastebin")

    for index, otext in enumerate(pastebins):
        text = utils.clean_pastebin(otext)

        if not text:
            continue

        if len(text) > config.max_pastebin_length:
            continue

        pfilenames = request.form.getlist("pastebin_filename")
        filename = pfilenames[index].strip() if index < len(pfilenames) else ""

        if not filename:
            if len(pastebins) == 1:
                filename = "paste.txt"
            else:
                filename = f"paste_{index + 1}.txt"

        filename = utils.fix_filename(filename)
        make_file(text, filename, files, seen_files)
        num += 1

    return num


def upload(request: Any, user: User, mode: str = "normal") -> tuple[bool, str]:
    if not user:
        return error("No user")

    # SECURITY: Enforce the "poster" permission server-side (also covers API uploads)
    if not user.poster:
        return error("You are not allowed to upload")

    if (mode == "api") and (not user.apiuser):
        return error("You are not allowed to upload through the API")

    if mode == "normal":
        ok_captcha, captcha_msg = utils.verify_captcha(request, "upload")

        if not ok_captcha:
            return error(captcha_msg)

    u_ok, u_msg = user_procs.check_user_limit(user)

    if not u_ok:
        return error(u_msg)

    title = utils.single_line(request.form.get("title", ""))

    if not title:
        title = utils.single_line(config.default_title)

    files: list[FileStorage] = []
    seen_files: set[str] = set()
    presample: bytes | None = None
    presample_ext = ""
    description = utils.clean_description(request.form.get("description", ""))

    if user.lister:
        default_privacy = config.default_privacy_lister
    else:
        default_privacy = config.default_privacy_non_lister

    privacy = request.form.get("privacy", default_privacy)
    value = ""
    mtype = ""

    if privacy not in ["public", "private"]:
        return error("Invalid privacy setting")

    if utils.is_url(title):
        if not config.allow_same_value:
            # SECURITY: don't leak private posts with the same URL
            eposts = database.get_posts(value=title, only_public=True)
            epost = eposts[0] if eposts else None

            if epost and (privacy == "public"):
                return return_post(epost.name, privacy)

        ans: MadeURL | None = make_url_file(title, files, seen_files)

        if ans:
            value = title

            if ans[0]:
                title = utils.clean_title(ans[0])

            if ans[1]:
                if not description:
                    description = utils.clean_description(ans[1])

            if ans[2]:
                presample = ans[2]
                presample_ext = ans[3]

            mtype = "mode/url"
        else:
            return error("Failed to fetch URL")
    elif utils.contains_url(title):
        return error("Title contains a URL")

    if len(title) > config.max_title_length:
        return error("Title is too long")

    if len(description) > config.max_description_length:
        return error("Description is too long")

    num_text_files_made = 0

    if config.pastebin_enabled:
        num_text_files_made = make_text_files(request, files, seen_files)

    for file in request.files.getlist("file"):
        if file and file.filename:
            filename = Path(file.filename).name

            if filename and (filename not in seen_files):
                seen_files.add(filename)
                files.append(file)

    if len(files) == 0:
        if not description:
            return error("No file or description")

        if (not config.allow_same_talk) and (privacy == "public"):
            # SECURITY: Only dedupe against public talks so private talks cannot
            # block public submissions or be probed for existence.
            exists = database.get_posts(
                title=title, description=description, only_public=True
            )

            if exists:
                return error("Same talk already exists")

        make_empty_file(files, seen_files)
        psample = ""

        if title:
            psample = title

        if description:
            psample += f"\n\n{description}"

        presample = psample.encode("utf-8")
        presample_ext = "txt"
        mtype = "mode/talk"

    if (len(files) < 1) or (len(files) > config.max_upload_files):
        return error("Wrong file length")

    total_size = 0

    for file in files:
        # file.name is the form field name; the real filename is file.filename
        if not file.filename:
            return error("No file name")

        if len(file.filename) > 255:
            return error("File name is too long")

        if not hasattr(file, "read"):
            return error("File object has no 'read' attribute")

        file.seek(0, 2)
        total_size += file.tell()
        file.seek(0)

    if not user_procs.check_user_max(user, total_size):
        return error("Upload is too big")

    zip_archive = utils.get_checkbox(request, "zip")
    image_magic = False
    audio_magic = False
    video_magic = False
    album_magic = False
    visual_magic = False
    gif_magic = False

    if len(files) == 1:
        if config.magic_enabled:
            if magic_procs.is_image_magic(request, files[0]):
                image_magic = True
            elif magic_procs.is_audio_magic(request, files[0]):
                audio_magic = True
            elif magic_procs.is_video_magic(request, files[0]):
                video_magic = True
    elif len(files) > 1:
        if (
            user.mage
            and config.magic_enabled
            and magic_procs.is_album_magic(request, files)
        ):
            album_magic = True
        elif (
            user.mage
            and config.magic_enabled
            and magic_procs.is_visual_magic(request, files)
        ):
            visual_magic = True
        elif (
            user.mage
            and config.magic_enabled
            and magic_procs.is_gif_magic(request, files)
        ):
            gif_magic = True
        else:
            zip_archive = True

    if (
        image_magic
        or audio_magic
        or video_magic
        or album_magic
        or visual_magic
        or gif_magic
    ):
        zip_archive = False

    if zip_archive:
        try:
            content = make_zip(files)
            ext = ".zip"

        except Exception as e:
            utils.error(e)
            return error("Failed to zip files")
    elif image_magic:
        result = magic_procs.do_magic("image", files)

        if not result:
            return error("Failed to do image magic")

        content, ext = result
    elif audio_magic:
        result = magic_procs.do_magic("audio", files)

        if not result:
            return error("Failed to do audio magic")

        content, ext = result
    elif video_magic:
        result = magic_procs.do_magic("video", files)

        if not result:
            return error("Failed to do video magic")

        content, ext = result
    elif album_magic:
        result = magic_procs.do_magic("album", files)

        if not result:
            return error("Failed to do album magic")

        content, ext = result
    elif visual_magic:
        result = magic_procs.do_magic("visual", files)

        if not result:
            return error("Failed to do visual magic")

        content, ext = result
    elif gif_magic:
        result = magic_procs.do_magic("gif", files)

        if not result:
            return error("Failed to do gif magic")

        content, ext = result
    else:
        file = files[0]
        content = file.read()
        filename = file.filename or ""
        clean_ext = utils.clean_extension(Path(filename).suffix)
        ext = f".{clean_ext}" if clean_ext else ""
        archfiles = utils.read_archive(content, filename)

        if archfiles:
            original_content = content
            zip_archive = True
            files.clear()
            seen_files.clear()
            make_archive_files(archfiles, files, seen_files)
            content = original_content

    # Strip metadata before hashing, quota checks, and publishing so raw EXIF
    # never lands in files_dir and DB size/hash match the stored file on disk.
    if config.remove_metadata and content:
        try:
            content = strip_metadata_bytes(content, ext)
        except Exception as e:
            utils.error(e)

    # Re-check user quota on the final output size after zip, magic, or stripping.
    if not user_procs.check_user_max(user, len(content)):
        return error("Upload is too big")

    file_hash, existing = check_hash(content)

    if existing and (privacy == "public") and content:
        if mode == "normal":
            return True, existing

    post_procs.check_storage(len(content) if content else 0)

    if not mtype:
        mt, _ = mimetypes.guess_type(f"file{ext}" if ext else "file")
        mtype = mt or ""

    # If a text file was uploaded then force a text mtype
    if not mtype and (num_text_files_made == 1):
        mtype = "text/plain"

    if zip_archive and title and (len(files) > 1):
        original = title
    else:
        original = Path(files[0].filename or "file").stem

    original = utils.clean_filename(original)
    ip = utils.get_client_ip(request)
    file_size = len(content)
    files_dir = utils.files_dir()
    post_name = ""
    path: Path | None = None

    # Retry with a fresh name if a concurrent upload or pre-existing file/row collides.
    for _ in range(MAX_NAME_ATTEMPTS):
        try:
            candidate_name = get_name(user)
        except RuntimeError as e:
            utils.error(e)
            return error("Failed to generate unique post name")

        full_name = candidate_name + ext if ext else candidate_name
        candidate_path = files_dir / Path(full_name)
        created_file = False

        try:
            # Exclusive create prevents ever overwriting an existing post's file on disk.
            with candidate_path.open("xb") as f:
                created_file = True
                f.write(content)
        except FileExistsError:
            continue
        except Exception as e:
            if created_file:
                with contextlib.suppress(OSError):
                    candidate_path.unlink(missing_ok=True)

            utils.error(e)
            return error("Failed to save file")

        try:
            added = database.add_post(
                user_id=user.id,
                name=candidate_name,
                ext=ext[1:],
                title=title,
                original=original,
                mtype=mtype,
                size=file_size,
                file_hash=file_hash,
                privacy=privacy,
                description=description,
                value=value,
                ip=ip,
            )
        except Exception as e:
            with contextlib.suppress(OSError):
                candidate_path.unlink(missing_ok=True)

            utils.error(e)
            return error("Failed to save post")

        if not added:
            with contextlib.suppress(OSError):
                candidate_path.unlink(missing_ok=True)

            continue

        post_name = candidate_name
        path = candidate_path
        break

    if (not post_name) or (path is None):
        return error("Failed to generate unique post name")

    if config.samples_enabled:
        if presample:
            sample_procs.save_presample(path, presample, presample_ext)
        else:
            sample_procs.make_sample(path, files, mtype, zip_archive)

    database.update_user_last_date(user.id)
    post_procs.invalidate_post_cache(name=post_name)
    return return_post(post_name, privacy)


def return_post(name: str, privacy: str) -> tuple[bool, str]:
    if privacy == "private":
        if config.mark_private_posts:
            mark = config.private_posts_mark
            name = f"{name}?{mark}=true"

    return True, name


def authenticate_api_user(
    username: str, password: str
) -> tuple[bool, str, User | None]:
    """Validate API credentials and check that the user can upload via the API."""
    if (not username) or (not password):
        return False, "Error: Missing username or password", None

    if (len(username) > 255) or (len(password) > 255):
        return False, "Error: Invalid username or password", None

    user, blocked = user_procs.check_auth_status(username, password)

    if blocked:
        return False, "Error: Too many failed attempts, try again later", None

    if not user:
        return False, "Error: Invalid username or password", None

    if not user.apiuser:
        return False, "Error: You are not allowed to upload through the API", None

    if not user.poster:
        return False, "Error: You are not allowed to upload", None

    return True, "", user


def api_upload(request: Request, user: User | None = None) -> tuple[bool, str]:
    if user is None:
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        ok, msg, user = authenticate_api_user(username, password)

        if (not ok) or (not user):
            return False, msg

    return upload(request, user, "api")
