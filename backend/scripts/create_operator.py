#!/usr/bin/env python3
"""Create or reset a local operator account (ADR 0014).

There is no web registration: the person running the application provisions
operators from the CLI. Creating the FIRST operator switches the application
from bootstrap mode (writes open, generic actor label) to enforced mode
(writes require login).

Usage:
    python scripts/create_operator.py --username alice            # prompts (getpass)
    python scripts/create_operator.py --username alice --password-stdin < pw.txt
    python scripts/create_operator.py --username alice --reset    # reset password

Password rules: at least 8 characters; it is hashed with scrypt and never
stored or logged in plaintext. Do NOT pass passwords as command-line
arguments (they would be visible in process listings).
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.database import make_engine, make_session_factory  # noqa: E402
from app.errors import BusinessError  # noqa: E402
from app.services import auth_service  # noqa: E402


def _read_password(args: argparse.Namespace) -> str:
    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password (min 8 chars): ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("ERROR: passwords do not match.", file=sys.stderr)
            sys.exit(2)
    if len(password) < auth_service.PASSWORD_MIN_LENGTH:
        print(
            f"ERROR: password must be at least {auth_service.PASSWORD_MIN_LENGTH} characters.",
            file=sys.stderr,
        )
        sys.exit(2)
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True)
    parser.add_argument("--display-name", default=None)
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="read the password from stdin (first line) instead of prompting",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="reset the password of an existing operator instead of failing",
    )
    args = parser.parse_args()

    from app.config import load_settings  # noqa: E402

    settings = load_settings()
    engine = make_engine(settings.db_path)
    session_factory = make_session_factory(engine)

    password = _read_password(args)
    try:
        with session_factory() as session:
            if args.reset:
                operator = auth_service.set_password(session, args.username, password)
                print(f"Password reset for operator '{operator.username}'.")
            else:
                operator = auth_service.create_operator(
                    session,
                    username=args.username,
                    password=password,
                    display_name=args.display_name,
                )
                print(f"Operator '{operator.username}' created. Writes now require login.")
    except BusinessError as exc:
        print(f"ERROR: {exc.message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
