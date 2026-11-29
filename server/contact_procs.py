from __future__ import annotations

# Standard
import hashlib
from dataclasses import dataclass
from typing import Any

# Libraries
from flask import Request, has_request_context, request
from limits import RateLimitItemPerHour

# Modules
import database
import user_procs
import utils
from config import config
from database import Message as DbMessage
from user_procs import User


CONTACT_DUP_PREFIX = "contact_dup:"
CONTACT_DUP_TTL = 300
MIN_SUBJECT_LENGTH = 3

MESSAGE_SORT_FIELDS = {
    "id",
    "subject",
    "contact",
    "username",
    "sender_str",
    "body",
    "date",
    "read",
}


@dataclass
class ContactMessage:
    id: int
    subject: str
    contact: str
    body: str
    body_sample: str
    username: str
    sender_str: str
    date: int
    date_str: str
    ago: str
    read: bool
    read_str: str


def make_message(message: DbMessage, now: int) -> ContactMessage:
    ago = utils.time_ago(message.date, now)
    date_str = utils.nice_date(message.date)
    body_sample = utils.space_string(message.body)[:140]
    read_str = "Read" if message.read else "Unread"

    if message.contact and message.username:
        sender_str = f"{message.contact} ({message.username})"
    elif message.contact:
        sender_str = message.contact
    elif message.username:
        sender_str = message.username
    else:
        sender_str = "Anonymous"

    return ContactMessage(
        id=message.id,
        subject=message.subject,
        contact=message.contact,
        body=message.body,
        body_sample=body_sample,
        username=message.username,
        sender_str=sender_str,
        date=message.date,
        date_str=date_str,
        ago=ago,
        read=message.read,
        read_str=read_str,
    )


def has_disallowed_control_chars(text: str, allow_newlines: bool = False) -> bool:
    allowed = ("\n", "\r", "\t") if allow_newlines else ()
    return any((ord(ch) < 32 or ord(ch) == 127) and (ch not in allowed) for ch in text)


def contact_limit() -> tuple[RateLimitItemPerHour, str]:
    limit = max(1, int(config.contact_rate_limit_hour))
    ip = (request.remote_addr or "unknown") if has_request_context() else "local"
    return RateLimitItemPerHour(limit, 1), f"contact:ip:{ip}"


def contact_rate_limited() -> bool:
    """Return True if the client IP has exhausted its hourly contact quota."""

    if config.contact_rate_limit_hour <= 0:
        return False

    try:
        limiter = user_procs.get_auth_limiter()
        item, key = contact_limit()
        return not limiter.test(item, key)
    except Exception as e:
        # Fail closed so a Redis outage cannot turn /contact into an unlimited flood vector
        utils.error(e)
        return True


def consume_contact_quota() -> bool:
    """Consume one slot from the client IP's hourly contact quota."""

    if config.contact_rate_limit_hour <= 0:
        return True

    try:
        limiter = user_procs.get_auth_limiter()
        item, key = contact_limit()
        return bool(limiter.hit(item, key))
    except Exception as e:
        utils.error(e)
        return False


def duplicate_key(subject: str, body: str) -> str:
    payload = f"{subject.lower()}\0{body.lower()}".encode()
    digest = hashlib.sha256(payload).hexdigest()
    return f"{CONTACT_DUP_PREFIX}{digest}"


def is_duplicate_message(subject: str, body: str) -> bool:
    try:
        return bool(utils.redis_client.exists(duplicate_key(subject, body)))
    except Exception as e:
        utils.error(e)
        return False


def record_message_fingerprint(subject: str, body: str) -> None:
    try:
        utils.redis_client.set(duplicate_key(subject, body), "1", ex=CONTACT_DUP_TTL)
    except Exception as e:
        utils.error(e)


def submit_message(req: Request, user: User | None = None) -> tuple[bool, str]:
    if not config.contact_enabled:
        return False, "Contact form is disabled"

    # Honeypot field: hidden from humans; automated bots often fill every input
    honeypot = req.form.get("website", "").strip()

    if honeypot:
        return False, "Invalid request"

    if contact_rate_limited():
        return False, "Too many messages sent, try again later"

    if (config.inbox_max_messages > 0) and (
        database.get_message_count() >= config.inbox_max_messages
    ):
        return False, "The inbox is currently full, please try again later"

    raw_subject = req.form.get("subject", "")
    raw_contact = req.form.get("contact", "")
    raw_body = req.form.get("body", "")

    if (
        has_disallowed_control_chars(raw_subject)
        or has_disallowed_control_chars(raw_contact)
        or has_disallowed_control_chars(raw_body, allow_newlines=True)
    ):
        return False, "Message contains invalid characters"

    subject = utils.single_line(raw_subject)
    contact = utils.single_line(raw_contact)
    body = raw_body.replace("\r\n", "\n").replace("\r", "\n").strip()
    body = utils.remove_multiple_lines(body)

    if not subject:
        return False, "Subject is required"

    if len(subject) < MIN_SUBJECT_LENGTH:
        return False, f"Subject must be at least {MIN_SUBJECT_LENGTH} characters"

    max_subject = max(1, int(config.contact_max_subject_length))

    if (len(subject) > max_subject) or (utils.count_graphemes(subject) > max_subject):
        return False, f"Subject must be at most {max_subject} characters"

    max_contact = max(1, int(config.contact_max_contact_length))

    if contact and (
        (len(contact) > max_contact) or (utils.count_graphemes(contact) > max_contact)
    ):
        return False, f"Contact info must be at most {max_contact} characters"

    if not body:
        return False, "Message is required"

    min_body = max(1, int(config.contact_min_message_length))
    max_body = max(min_body, int(config.contact_max_message_length))

    if len(body) < min_body:
        return False, f"Message must be at least {min_body} characters"

    if (len(body) > max_body) or (utils.count_graphemes(body) > max_body):
        return False, f"Message must be at most {max_body} characters"

    # Verify captcha after basic field checks so mistyped fields don't look confusing,
    # and before consuming hourly quota or writing to the database.
    ok_captcha, captcha_msg = utils.verify_captcha(req, "contact")

    if not ok_captcha:
        return False, captcha_msg

    if is_duplicate_message(subject, body):
        return False, "This message was already submitted recently"

    if not consume_contact_quota():
        return False, "Too many messages sent, try again later"

    username = user.username if user else ""

    message_id, inbox_full = database.add_message_checked(
        subject=subject,
        contact=contact,
        body=body,
        username=username,
        max_messages=config.inbox_max_messages,
    )

    if inbox_full:
        return False, "The inbox is currently full, please try again later"

    if not message_id:
        return False, "Failed to send message"

    record_message_fingerprint(subject, body)
    return True, "Your message has been sent to the site admins"


def valid_message_sort(sort: str) -> str:
    parts = sort.split("_") if isinstance(sort, str) else []

    if len(parts) >= 2:
        key = "_".join(parts[:-1])
        order = parts[-1]

        if (key in MESSAGE_SORT_FIELDS) and (order in ("asc", "desc")):
            return sort

    return "date_asc"


def get_messagelist() -> list[ContactMessage]:
    now = utils.now()
    messages = database.get_messages()
    return [make_message(message, now) for message in messages]


MESSAGE_SQL_SORT_COLS = {
    "id": "id",
    "subject": "coalesce(subject, '') collate nocase",
    "contact": "coalesce(contact, '') collate nocase",
    "username": "coalesce(username, '') collate nocase",
    "sender_str": (
        "case"
        " when contact is not null and contact != '' and username is not null and username != '' then contact || ' (' || username || ')'"
        " when contact is not null and contact != '' then contact"
        " when username is not null and username != '' then username"
        " else 'Anonymous'"
        " end collate nocase"
    ),
    "body": "coalesce(body, '') collate nocase",
    "date": "date",
    "read": "case when cast(read as integer) != 0 then 1 else 0 end",
}


def get_messages(
    page: int = 1,
    page_size: str = "default",
    query: str = "",
    sort: str = "date_asc",
    status: str = "all",
    random: bool = False,
) -> tuple[list[ContactMessage], str, bool, int]:
    page = max(1, page)
    psize, _, _, _ = utils.resolve_page_size(page_size, admin=True)
    query = utils.decode(query)
    query = utils.clean_query(query)
    safe_sort = valid_message_sort(sort)
    parts = safe_sort.split("_")
    sort_key = "_".join(parts[:-1])
    sort_order = parts[-1]
    sort_desc = (sort_key == "date") ^ (sort_order == "desc")

    if (not query) and (not random) and (sort_key in MESSAGE_SQL_SORT_COLS):
        offset = (page - 1) * psize

        db_messages, filtered_total, unread_total, total_stored = (
            database.get_messages_page(
                limit=psize,
                offset=offset,
                sort_col=MESSAGE_SQL_SORT_COLS[sort_key],
                descending=sort_desc,
                status=status,
            )
        )

        now = utils.now()
        page_messages = [make_message(m, now) for m in db_messages]

        if unread_total > 0:
            total_str = f"{filtered_total} ({unread_total} unread)"
        else:
            total_str = f"{filtered_total}"

        has_next_page = (offset + psize) < filtered_total
        return page_messages, total_str, has_next_page, total_stored

    all_messages = get_messagelist()
    total_stored = len(all_messages)
    unread_total = sum(1 for m in all_messages if not m.read)
    messages: list[ContactMessage] = []

    for msg in all_messages:
        if (status == "unread") and msg.read:
            continue

        if (status == "read") and (not msg.read):
            continue

        props = [
            "subject",
            "contact",
            "username",
            "sender_str",
            "body",
            "date_str",
            "ago",
            "read_str",
        ]

        if not utils.do_query(msg, query, props):
            continue

        messages.append(msg)

    if unread_total > 0:
        total_str = f"{len(messages)} ({unread_total} unread)"
    else:
        total_str = f"{len(messages)}"

    if random:
        utils.shuffle(messages)
    else:
        utils.do_sort(messages, safe_sort, ["date"])

    start_index = (page - 1) * psize
    end_index = start_index + psize
    has_next_page = end_index < len(messages)
    messages = messages[start_index:end_index]
    return messages, total_str, has_next_page, total_stored


def mark_messages_read(ids: Any, read: Any) -> tuple[Any, int]:
    clean_ids = user_procs.parse_user_ids(ids)

    if not clean_ids:
        return utils.bad("Message ids were not provided")

    ok_bool, read_val = user_procs.parse_bool(read)

    if not ok_bool:
        return utils.bad("Invalid read value")

    database.set_messages_read(clean_ids, read_val)
    return utils.ok("Messages updated")


def delete_messages(ids: Any) -> tuple[Any, int]:
    clean_ids = user_procs.parse_user_ids(ids)

    if not clean_ids:
        return utils.bad("Message ids were not provided")

    for message_id in clean_ids:
        database.delete_message(message_id)

    return utils.ok("Message deleted successfully")


def delete_all_messages() -> tuple[Any, int]:
    database.delete_all_messages()
    return utils.ok("All messages deleted")
