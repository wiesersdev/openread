#!/usr/bin/env python
"""Fill in languages and editions of works already stored, in the database named by ``--env-file``.

Usage:
    uv run python scripts/complete.py                                 # local (envs/.env.local)
    uv run python scripts/complete.py --limit 5                       # local, first 5
    uv run python scripts/complete.py --env-file envs/.env.prod       # production
"""

import argparse

from _env import add_env_file_arg, bootstrap_django, describe_db


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_env_file_arg(parser)
    parser.add_argument("--limit", type=int, help="Only the first N works of each.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    bootstrap_django(args.env_file)

    from django.core.management import call_command

    print(f"Target DB: {describe_db()}")
    call_command("complete", limit=args.limit)


if __name__ == "__main__":
    main()
