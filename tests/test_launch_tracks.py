import pytest
from django.core.management import call_command

from catalogue.services import work_create
from tracks.launch_tracks import TRACKS
from tracks.models import Track

pytestmark = pytest.mark.django_db


def test_launch_tracks_are_at_least_a_hundred_and_include_recommendation_lists():
    slugs = [spec["slug"] for spec in TRACKS]
    assert len(TRACKS) >= 100
    assert len(slugs) == len(set(slugs))
    assert "warren-buffett" in slugs
    assert "elon-musk" in slugs
    buffett = next(spec for spec in TRACKS if spec["slug"] == "warren-buffett")
    musk = next(spec for spec in TRACKS if spec["slug"] == "elon-musk")
    assert buffett["source_label"] == "recommendations of Warren Buffett"
    assert musk["title"] == "Must-reads from Elon Musk"
    assert any(book["title"] == "The Intelligent Investor" for book in buffett["books"])
    assert any(book["title"] == "Foundation" for book in musk["books"])


def test_launch_tracks_are_added_once_as_public_tracks():
    call_command("add_launch_tracks")
    tracks = list(Track.objects.filter(slug__in=[spec["slug"] for spec in TRACKS], owner=None))
    assert len(tracks) == len(TRACKS)
    buffett = Track.objects.get(slug="warren-buffett")
    assert buffett.source_label == "recommendations of Warren Buffett"
    assert buffett.stops.filter(work__expressions__title="The Intelligent Investor").exists()
    musk = Track.objects.get(slug="elon-musk")
    assert musk.stops.count() == 6
    films = Track.objects.get(slug="barack-obama-films")
    assert films.stops.filter(movie__isnull=False).count() == 5

    call_command("add_launch_tracks")
    assert Track.objects.filter(slug="warren-buffett").count() == 1
    assert Track.objects.get(slug="warren-buffett").stops.count() == buffett.stops.count()


def test_launch_tracks_do_not_reuse_a_different_book_with_the_same_title():
    work_create(title="The Outsiders", author_name="S. E. Hinton", year=1967, is_curated=True)
    call_command("add_launch_tracks")
    outsiders = Track.objects.get(slug="warren-buffett").stops.get(work__expressions__title="The Outsiders")
    assert outsiders.work.authors.filter(name="William N. Thorndike Jr.").exists()
    assert not outsiders.work.authors.filter(name="S. E. Hinton").exists()
