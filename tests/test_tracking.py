from decimal import Decimal

import pytest
from django.urls import reverse

from bookshelf.logs import apply_template, reader_setup, save_log, visible_fields
from bookshelf.models import LogField, LogTemplate, LogValue, Reading
from bookshelf.services import reading_set, watch_set
from catalogue.services import movie_create

pytestmark = pytest.mark.django_db


def _movie():
    return movie_create(title="The Matrix", director="Lana Wachowski", year=1999, wikidata="Q83495")


def test_a_book_page_asks_for_the_shelf_before_a_log(reader_client, book):
    page = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "Add this book to your shelf to keep a log." in page
    assert "Save log" not in page


def test_the_shelf_template_logs_a_rating_and_dates(reader_client, reader, book):
    reading_set(user=reader, work=book, status=Reading.Status.FINISHED)
    page = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "Your log" in page
    assert "Rating" in page
    assert "Pages" not in page

    fields = {field.key: field for field in visible_fields(user=reader, scope="book")}
    saved = reader_client.post(
        reverse("bookshelf:book_log", args=[book.slug]),
        {
            f"field_{fields['started_on'].id}": "2026-01-02",
            f"field_{fields['finished_on'].id}": "2026-01-09",
            f"field_{fields['rating'].id}": "4.25",
        },
    )
    assert saved.status_code == 302
    reading = Reading.objects.get(user=reader, work=book)
    assert str(reading.started_on) == "2026-01-02"
    assert str(reading.finished_on) == "2026-01-09"
    assert LogValue.objects.get(user=reader, work=book, field=fields["rating"]).number_value == Decimal("4.25")

    again = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert 'value="4.25"' in again


def test_changing_template_keeps_saved_values(reader_client, reader, book):
    reading_set(user=reader, work=book, status=Reading.Status.FINISHED)
    reader_setup(reader)
    shelf = {field.key: field for field in visible_fields(user=reader, scope="book")}
    save_log(
        user=reader,
        work=book,
        data={f"field_{shelf['rating'].id}": "3.50"},
    )
    reader_template = LogTemplate.objects.get(user=None, key="reader")
    switched = reader_client.post(
        reverse("accounts:tracking"),
        {"action": "template", "scope": "book", "template": reader_template.id},
    )
    assert switched.status_code == 302
    page = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "Pages" in page
    assert "Pages pages" not in page
    assert 'placeholder="How far you have read, 0–100"' in page
    assert 'placeholder="Pages in this edition"' in page
    assert 'placeholder="What stayed with you"' in page
    assert 'value="3.50"' in page

    reader_fields = {field.key: field for field in visible_fields(user=reader, scope="book")}
    reader_client.post(
        reverse("bookshelf:book_log", args=[book.slug]),
        {
            f"field_{reader_fields['rating'].id}": "3.50",
            f"field_{reader_fields['pages'].id}": "320",
        },
    )
    apply_template(user=reader, scope="book", template=LogTemplate.objects.get(user=None, key="shelf"))
    hidden = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "Pages" not in hidden.split("Kept from fields you hid")[0]
    assert "Kept from fields you hid" in hidden
    assert "320 pages" in hidden
    assert LogValue.objects.filter(user=reader, work=book, field__key="pages").exists()


def test_hiding_a_field_keeps_its_value(reader_client, reader, book):
    reading_set(user=reader, work=book, status=Reading.Status.READING)
    reader_setup(reader)
    apply_template(user=reader, scope="book", template=LogTemplate.objects.get(user=None, key="reader"))
    fields = {field.key: field for field in visible_fields(user=reader, scope="book")}
    save_log(user=reader, work=book, data={f"field_{fields['pages'].id}": "210"})
    reader_client.post(
        reverse("accounts:tracking"),
        {"action": "hide", "scope": "book", "field": fields["pages"].id},
    )
    page = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "210 pages" in page
    reader_client.post(
        reverse("accounts:tracking"),
        {"action": "show", "scope": "book", "field": fields["pages"].id},
    )
    shown = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert 'value="210"' in shown


def test_a_custom_field_can_be_archived_and_restored(reader_client, reader, book):
    reading_set(user=reader, work=book, status=Reading.Status.FINISHED)
    reader_client.post(
        reverse("accounts:tracking"),
        {"action": "add", "scope": "book", "label": "Coffee", "field_type": "text"},
    )
    field = LogField.objects.get(user=reader, key="coffee")
    save_log(user=reader, work=book, data={f"field_{field.id}": "Two cups"})
    reader_client.post(reverse("accounts:tracking"), {"action": "archive", "field": field.id})
    field.refresh_from_db()
    assert field.archived_at is not None
    assert LogValue.objects.get(user=reader, work=book, field=field).text_value == "Two cups"
    page = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "Two cups" in page

    reader_client.post(reverse("accounts:tracking"), {"action": "restore", "field": field.id})
    restored = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert 'value="Two cups"' in restored


def test_deleting_a_custom_field_removes_its_values(reader_client, reader, book):
    reading_set(user=reader, work=book, status=Reading.Status.FINISHED)
    reader_client.post(
        reverse("accounts:tracking"),
        {"action": "add", "scope": "book", "label": "Weather", "field_type": "text"},
    )
    field = LogField.objects.get(user=reader, key="weather")
    save_log(user=reader, work=book, data={f"field_{field.id}": "Rain"})
    reader_client.post(reverse("accounts:tracking"), {"action": "archive", "field": field.id})
    reader_client.post(reverse("accounts:tracking"), {"action": "delete", "field": field.id})
    assert not LogField.objects.filter(pk=field.id).exists()
    assert not LogValue.objects.filter(user=reader, work=book).exists()


def test_tracking_starts_with_books_and_movies(reader_client):
    page = reader_client.get(reverse("accounts:tracking")).content.decode()
    assert "What do you want to change?" in page
    assert 'href="?scope=book"' in page
    assert 'href="?scope=movie"' in page
    assert "Watched with" not in page
    assert "Favourite passage" not in page
    assert "Add a field" not in page


def test_book_and_movie_tracking_are_separate_pages(reader_client):
    books = reader_client.get(reverse("accounts:tracking"), {"scope": "book"}).content.decode()
    movies = reader_client.get(reverse("accounts:tracking"), {"scope": "movie"}).content.decode()
    assert "Basic" in books
    assert "Modest" in books
    assert "Advanced" in books
    assert "Close study" not in books
    assert "Dates, rating, progress, format, time, and a note." in books
    assert "The modest fields, plus mood, themes, and a favourite passage." in books
    assert "Favourite passage" in books
    assert "Watched with" not in books
    assert "Dates, rating, format, time, and a note." in movies
    assert "progress" not in movies
    assert "favourite passage" not in movies
    assert "The modest fields, plus rewatch, mood, themes, a favourite scene, and who you watched with." in movies
    assert "Favourite scene" in movies
    assert "Watched with" in movies
    assert "Pages" not in movies
    assert "Progress" not in movies
    assert "Books and movies" in books
    assert "Books and movies" in movies


def test_changing_a_movie_template_stays_on_movies(reader_client):
    template = LogTemplate.objects.get(user=None, key="reader")
    changed = reader_client.post(
        reverse("accounts:tracking"),
        {"action": "template", "scope": "movie", "template": template.id},
    )
    assert changed.status_code == 302
    assert changed["Location"].endswith("?scope=movie")


def test_a_movie_log_uses_the_movie_fields(reader_client, reader):
    movie = _movie()
    watch_set(user=reader, movie=movie, status="watched")
    apply_template(user=reader, scope="movie", template=LogTemplate.objects.get(user=None, key="reader"))
    page = reader_client.get(reverse("catalogue:movie", args=[movie.slug])).content.decode()
    assert "Format" in page
    assert "Pages" not in page
    assert "Cinema, stream, disc, or other" in page
    assert 'placeholder="Minutes spent"' in page
    fields = {field.key: field for field in visible_fields(user=reader, scope="movie")}
    reader_client.post(
        reverse("bookshelf:movie_log", args=[movie.slug]),
        {f"field_{fields['rating'].id}": "4.75", f"field_{fields['format_movie'].id}": "Cinema"},
    )
    assert LogValue.objects.get(user=reader, movie=movie, field=fields["rating"]).number_value == Decimal("4.75")
    assert LogValue.objects.get(user=reader, movie=movie, field=fields["format_movie"]).text_value == "Cinema"


def test_saving_a_log_requires_sign_in(client, book):
    response = client.post(reverse("bookshelf:book_log", args=[book.slug]), {})
    assert response.status_code == 302
    assert reverse("account_login") in response["Location"]


def test_want_to_read_htmx_reveals_the_log(reader_client, book):
    page = reader_client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "Add this book to your shelf to keep a log." in page
    response = reader_client.post(
        reverse("bookshelf:status", args=[book.slug]),
        {"status": "want"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="book-status",
        HTTP_HX_CURRENT_URL=f"http://testserver{reverse('catalogue:book', args=[book.slug])}",
    )
    body = response.content.decode()
    assert response.status_code == 200
    assert 'id="book-status"' in body
    assert 'id="log"' in body
    assert "Save log" in body
    assert "Add this book to your shelf to keep a log." not in body


def test_saving_a_log_with_htmx_does_not_redirect(reader_client, reader, book):
    reading_set(user=reader, work=book, status=Reading.Status.FINISHED)
    fields = {field.key: field for field in visible_fields(user=reader, scope="book")}
    saved = reader_client.post(
        reverse("bookshelf:book_log", args=[book.slug]),
        {f"field_{fields['rating'].id}": "4.25"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="log",
    )
    body = saved.content.decode()
    assert saved.status_code == 200
    assert 'id="log"' in body
    assert "Log saved." in body
    assert 'value="4.25"' in body


def test_tracking_changes_with_htmx_stay_on_the_scope(reader_client, reader):
    reader_setup(reader)
    fields = {field.key: field for field in visible_fields(user=reader, scope="book")}
    hidden = reader_client.post(
        reverse("accounts:tracking"),
        {"action": "hide", "scope": "book", "field": fields["rating"].id},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="tracking-scope",
    )
    body = hidden.content.decode()
    assert hidden.status_code == 200
    assert 'id="tracking-scope"' in body
    assert "Show" in body


def test_settings_save_with_htmx_does_not_redirect(reader_client, reader):
    saved = reader_client.post(
        reverse("accounts:settings"),
        {"name": "Ada Lovelace", "reading_languages": "en"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="settings-form",
    )
    body = saved.content.decode()
    assert saved.status_code == 200
    assert 'id="settings-form"' in body
    assert "Settings saved." in body
    reader.refresh_from_db()
    assert reader.name == "Ada Lovelace"


def test_shelf_status_htmx_refreshes_the_shelf(reader_client, book):
    response = reader_client.post(
        reverse("bookshelf:status", args=[book.slug]),
        {"status": "want"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="book-status",
        HTTP_HX_CURRENT_URL=f"http://testserver{reverse('bookshelf:index')}?shelf=want",
    )
    body = response.content.decode()
    assert response.status_code == 200
    assert 'id="bookshelf-body"' in body
    assert "hx-swap-oob" in body
    assert "Pride and Prejudice" in body
