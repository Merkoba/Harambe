from __future__ import annotations

# Standard
import sys

# Modules
import utils  # type: ignore # ruff: ignore[unused-import]  # needed for circular dependencies
import database
import user_procs


def main() -> None:
    """Create an admin user from CLI arguments after validating credentials."""

    if len(sys.argv) < 3:
        sys.stderr.write("Usage: python add_admin.py <username> <password>\n")
        sys.exit(1)

    username = sys.argv[1]
    password = sys.argv[2]
    ok_user, clean_username = user_procs.check_value(None, "username", username)

    if not ok_user:
        sys.stderr.write("Invalid username\n")
        sys.exit(1)

    ok_pass, hashed_password = user_procs.check_value(None, "password", password)

    if not ok_pass:
        sys.stderr.write("Invalid password\n")
        sys.exit(1)

    if database.username_exists(clean_username):
        sys.stderr.write("User already exists\n")
        sys.exit(1)

    database.add_user("add", clean_username, hashed_password, admin=True)


if __name__ == "__main__":
    main()
