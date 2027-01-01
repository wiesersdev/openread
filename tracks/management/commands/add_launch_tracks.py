"""Add the public launch tracks: subject paths, and lists recommended by well-known readers.

python manage.py add_launch_tracks
python manage.py add_launch_tracks --covers
uv run python scripts/add_launch_tracks.py --covers --env-file envs/.env.prod
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand

from tracks.launch import launch_book_slugs, store_launch_tracks
from tracks.launch_tracks import TRACKS


class Command(BaseCommand):
    help = "Add 100+ public tracks, including recommendation lists from well-known readers."

    def add_arguments(self, parser):
        parser.add_argument(
            "--covers",
            action="store_true",
            help="Download a cover for each book on these tracks that still needs one.",
        )

    def handle(self, *args, **options):
        saved = store_launch_tracks()
        if options["covers"]:
            for slug in launch_book_slugs():
                call_command("fetch_covers", slug=slug)
        self.stdout.write(self.style.SUCCESS(f"Stored {len(saved)} launch tracks, from {TRACKS[0]['title']}."))
