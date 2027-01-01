#!/usr/bin/env python
"""Download a cover for each book that still needs one, in the database named by ``--env-file``.

Usage:
    uv run python scripts/fetch_covers.py                                 # local (envs/.env.local)
    uv run python scripts/fetch_covers.py --limit 5                       # local, first 5
    uv run python scripts/fetch_covers.py --env-file envs/.env.prod       # production
"""

import argparse

from _env import add_env_file_arg, bootstrap_django, describe_db


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_env_file_arg(parser)
    parser.add_argument("--limit", type=int, help="Only the first N books that still need a cover.")
    parser.add_argument("--slug", help="Only this book.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    bootstrap_django(args.env_file)

    from django.core.management import call_command

    print(f"Target DB: {describe_db()}")
    call_command("fetch_covers", limit=args.limit, slug=args.slug)


if __name__ == "__main__":
    main()
