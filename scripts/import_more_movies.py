#!/usr/bin/env python
"""Add the next 1,000 films after the IMDb Top 100 to the database named by ``--env-file``.

Usage:
    uv run python scripts/import_more_movies.py                                 # local (envs/.env.local)
    uv run python scripts/import_more_movies.py --env-file envs/.env.prod       # production
"""

import argparse

from _env import add_env_file_arg, bootstrap_django, describe_db


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_env_file_arg(parser)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    bootstrap_django(args.env_file)

    from django.core.management import call_command

    print(f"Target DB: {describe_db()}")
    call_command("import_more_movies")


if __name__ == "__main__":
    main()
