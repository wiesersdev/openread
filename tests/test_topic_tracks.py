import pytest
from django.core.management import call_command

from catalogue.models import Work
from tracks.models import Track

pytestmark = pytest.mark.django_db


def test_topic_tracks_are_added_once_with_their_books():
    call_command("add_topic_tracks")
    slugs = ["dating", "politics", "greek-mythology", "mathematics", "biology", "philosophy"]
    tracks = list(Track.objects.filter(slug__in=slugs, owner=None).order_by("position"))
    assert [track.slug for track in tracks] == slugs
    assert tracks[0].tags[0] == "dating"
    assert tracks[2].stops.count() == 6
    assert tracks[2].stops.first().work.slug == "mythos"
    assert Work.objects.filter(slug="the-odyssey", is_curated=True).exists()

    call_command("add_topic_tracks")
    assert Track.objects.filter(slug__in=slugs).count() == 6
    assert Track.objects.get(slug="philosophy").stops.count() == 6
