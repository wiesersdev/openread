#!/usr/bin/env python
"""Add the public launch tracks to the database named by ``--env-file``.

Usage:
    uv run python scripts/add_launch_tracks.py                                 # local (envs/.env.local)
    uv run python scripts/add_launch_tracks.py --covers                        # local, with covers
    uv run python scripts/add_launch_tracks.py --covers --env-file envs/.env.prod  # production
"""

import argparse

from _env import add_env_file_arg, bootstrap_django, describe_db


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_env_file_arg(parser)
    parser.add_argument(
        "--covers",
        action="store_true",
        help="Download a cover for each book that still needs one.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    bootstrap_django(args.env_file)

    from django.core.management import call_command

    print(f"Target DB: {describe_db()}")
    call_command("add_launch_tracks", covers=args.covers)


if __name__ == "__main__":
    main()
