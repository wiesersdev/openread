"""Add notable books to the catalogue, and optionally download missing covers.

python manage.py import_more_books
python manage.py import_more_books --covers
uv run python scripts/import_more_books.py --covers --env-file envs/.env.prod
"""

from django.core.management.base import BaseCommand

from catalogue.catalog_books import import_more_books


class Command(BaseCommand):
    help = "Add notable books, filling Wikidata and Open Library ids. --covers downloads missing covers."

    def add_arguments(self, parser):
        parser.add_argument(
            "--covers",
            action="store_true",
            help="Download a cover for each book that does not have one.",
        )

    def handle(self, *args, **options):
        saved = import_more_books(write=self.stdout.write, covers=options["covers"])
        self.stdout.write(self.style.SUCCESS(f"The catalogue has {len(saved)} of the notable books."))
