"""Add the IMDb Top 100 films to the catalogue.

python manage.py import_top_movies
uv run python scripts/import_top_movies.py --env-file envs/.env.prod
"""

from django.core.management.base import BaseCommand, CommandError

from catalogue.clients.openlibrary import Unavailable
from catalogue.top_movies import import_top_movies


class Command(BaseCommand):
    help = "Add the IMDb Top 100 films, filling Wikidata details and Wikipedia posters."

    def handle(self, *args, **options):
        try:
            saved = import_top_movies(write=self.stdout.write)
        except Unavailable as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS(f"The catalogue has {len(saved)} of the top 100 films."))
