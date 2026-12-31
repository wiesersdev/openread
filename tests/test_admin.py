import pytest
from django.urls import reverse

from catalogue.models import Movie
from catalogue.services import movie_create, work_create
from suggestions.models import Suggestion


@pytest.fixture
def admin_client(client, admin_reader):
    client.force_login(admin_reader)
    return client


def test_admin_dashboard_shows_catalogue_quality(admin_client, book):
    page = admin_client.get(reverse("admin:index")).content.decode()
    assert "Catalogue overview" in page
    assert "Books without a cover" in page
    assert "Books without an edition" in page
    assert "Review suggestions" in page
    overview = admin_client.get(reverse("admin:catalogue-overview")).content.decode()
    assert "Books without a cover" in overview
    missing_cover = admin_client.get(reverse("admin:catalogue-books"), {"issue": "no-cover"}).content.decode()
    assert "Pride and Prejudice" in missing_cover
    assert "No cover" in missing_cover
    missing_edition = admin_client.get(reverse("admin:catalogue-books"), {"issue": "no-edition"}).content.decode()
    assert "Pride and Prejudice" in missing_edition


def test_admin_movie_list_flags_missing_poster(admin_client):
    movie_create(title="Stalker", director="Andrei Tarkovsky", year=1979)
    page = admin_client.get(reverse("admin:catalogue-movies"), {"issue": "no-poster"}).content.decode()
    assert "Stalker" in page
    assert "No poster" in page
    assert Movie.objects.filter(title="Stalker").exists()


def test_readers_cannot_open_catalogue_admin(reader_client):
    response = reader_client.get(reverse("admin:catalogue-overview"))
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


def test_admin_account_menu_opens_admin_pages(admin_client):
    page = admin_client.get(reverse("discover")).content.decode()
    assert "Review suggestions" not in page
    assert f'href="{reverse("admin:index")}"' in page
    assert ">Admin" in page


def test_suggestion_review_lives_on_admin_pages(admin_client, reader, client):
    Suggestion.objects.create(user=reader, title="Middlemarch", author="George Eliot", year=1871)
    old = admin_client.get(reverse("suggestions:review"))
    assert old.status_code == 302
    assert old["Location"] == reverse("admin:suggestion-review")
    page = admin_client.get(reverse("admin:suggestion-review")).content.decode()
    assert "Middlemarch" in page
    suggestion = Suggestion.objects.get()
    admin_client.post(
        reverse("admin:suggestion-decide", args=[suggestion.pk]),
        {"status": "approved", "reason": "", "difficulty": "demanding"},
    )
    suggestion.refresh_from_db()
    assert suggestion.status == Suggestion.Status.APPROVED
    assert suggestion.work_id is not None


def test_admin_dashboard_monitors_readers(admin_client, reader):
    page = admin_client.get(reverse("admin:index")).content.decode()
    assert "Readers" in page
    assert "Never signed in" in page
    overview = admin_client.get(reverse("admin:readers-overview")).content.decode()
    assert "Ada Lovelace" in overview
    assert "Joined this week" in overview
    listing = admin_client.get(reverse("admin:readers-list")).content.decode()
    assert reader.email in listing
    never = admin_client.get(reverse("admin:readers-list"), {"filter": "never"}).content.decode()
    assert "Ada Lovelace" in never
    found = admin_client.get(reverse("admin:readers-list"), {"q": "Ada"}).content.decode()
    assert "Ada Lovelace" in found


def test_readers_cannot_open_reader_admin(reader_client):
    response = reader_client.get(reverse("admin:readers-overview"))
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


def test_a_complete_book_is_not_listed_as_missing_a_cover(admin_client, book):
    expression = book.expressions.get()
    expression.editions.create(cover_source="https://example.com/cover.jpg", year=1813, publisher="T. Egerton")
    page = admin_client.get(reverse("admin:catalogue-books"), {"issue": "no-cover"}).content.decode()
    assert "Pride and Prejudice" not in page
    work_create(title="Untitled notes", author_name="Nobody", year=None)
    missing_year = admin_client.get(reverse("admin:catalogue-books"), {"issue": "no-year"}).content.decode()
    assert "Untitled notes" in missing_year
