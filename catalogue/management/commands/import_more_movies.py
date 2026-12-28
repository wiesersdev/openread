"""Add the next 1,000 films after the IMDb Top 100.

python manage.py import_more_movies
uv run python scripts/import_more_movies.py --env-file envs/.env.prod
"""

from django.core.management.base import BaseCommand, CommandError

from catalogue.clients.openlibrary import Unavailable
from catalogue.top_movies import import_more_movies


class Command(BaseCommand):
    help = "Add the next 1,000 films, filling Wikidata details and Wikipedia posters."

    def handle(self, *args, **options):
        try:
            saved = import_more_movies(write=self.stdout.write)
        except Unavailable as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS(f"The catalogue has {len(saved)} of the next 1,000 films."))
