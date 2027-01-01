import pytest
from django.urls import reverse

from bookshelf.models import Reading
from messaging.models import Message
from suggestions.models import Suggestion
from tracks.models import TrackFollow
from tracks.services import track_create

pytestmark = pytest.mark.django_db


def test_provider_sign_in_says_it_is_not_configured(client):
    page = client.get(reverse("account_login")).content.decode()
    assert "Continue with Google" not in page
    assert "Continue with Facebook" not in page
    response = client.post(
        reverse("accounts:provider_unavailable", args=["google"]),
        {"next": reverse("account_login")},
    )
    assert response.status_code == 302
    follow = client.get(response["Location"]).content.decode()
    assert "Signing in with Google is not configured." in follow

    signup = client.get(reverse("account_signup")).content.decode()
    assert "Sign up with Facebook" not in signup


def test_home_and_health(client):
    assert client.get(reverse("home")).status_code == 200
    health = client.get(reverse("health"))
    assert health.status_code == 200
    assert health.json()["status"] == "ok"


def test_home_shows_a_full_row_of_books(client):
    from catalogue.services import work_create

    for index in range(4):
        work = work_create(
            title=f"Easy book {index}",
            author_name="Ada Writer",
            year=1900 + index,
            difficulty="approachable",
        )
        _with_cover(work)
        _with_edition(work, f"97801414395{index:02d}")
    for index in range(10):
        work = work_create(
            title=f"Other book {index}",
            author_name="Ada Writer",
            year=1910 + index,
            difficulty="challenging",
        )
        _with_cover(work)
        _with_edition(work, f"97801414396{index:02d}")

    page = client.get(reverse("home")).content.decode()
    assert page.count('href="/books/') == 12
    assert "Easy book 0" in page
    assert 'hx-trigger="revealed"' not in page


def test_signup_creates_a_reader_and_a_welcome(client):
    response = client.post(
        reverse("account_signup"),
        {
            "email": "new@example.com",
            "password1": "OpenRead-test-pass-91",
            "password2": "OpenRead-test-pass-91",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("accounts:welcome")
    from accounts.models import User

    user = User.objects.get(email="new@example.com")
    assert user.name == "new"
    assert user.handle
    assert user.welcome == user.Welcome.PROFILE
    assert Message.objects.filter(recipient=user, sender__isnull=True).exists()


def test_reading_status_and_track_advance(reader_client, reader, book, another_book):
    track = track_create(owner=None, title="Two books", description="A pair.", works=[book, another_book])
    reader_client.post(reverse("tracks:follow", args=[track.slug]), {"state": "following"})
    assert Reading.objects.get(user=reader, work=book).status == Reading.Status.WANT

    reader_client.post(reverse("bookshelf:status", args=[book.slug]), {"status": "finished"})
    assert Reading.objects.get(user=reader, work=another_book).status == Reading.Status.WANT

    reader_client.post(reverse("bookshelf:status", args=[another_book.slug]), {"status": "finished"})
    follow = TrackFollow.objects.get(user=reader, track=track)
    assert follow.state == TrackFollow.State.COMPLETED


def test_skip_moves_the_track_on(reader_client, reader, book, another_book):
    track = track_create(owner=None, title="Skip one", description="", works=[book, another_book])
    reader_client.post(reverse("tracks:follow", args=[track.slug]), {"state": "following"})
    reader_client.post(reverse("tracks:skip", args=[track.slug, book.slug]), {"reason": "know-it"})
    assert Reading.objects.get(user=reader, work=another_book).status == Reading.Status.WANT


def test_placeholders_follow_the_catalogue_size(client, book):
    _with_cover(book)
    _with_edition(book, "9780141439518")
    from tracks.services import track_create

    track_create(owner=None, title="One", description="", works=[])
    track_create(owner=None, title="Two", description="", works=[])

    tracks = client.get(reverse("discover")).content
    results = tracks.split(b'id="results"', 1)[1].split(b'id="elsewhere"', 1)[0]
    assert b"One" in results
    assert b"Two" in results
    assert b"track-card-pending" not in results
    assert b'hx-trigger="revealed"' not in tracks
    assert b'id="placeholder-tracks"' in tracks

    assert b"is-pending" not in tracks


def test_an_owner_picks_the_track_background(reader_client, reader, book):
    from tracks.services import track_create

    track = track_create(owner=reader, title="A bright list", description="", works=[book])
    edit = reader_client.get(reverse("tracks:edit", args=[track.slug]))
    assert b"From the covers" in edit.content
    assert b"Citrine" in edit.content
    assert b"Aurora" in edit.content
    assert b"track-backdrop-swatch track-backdrop-covers" in edit.content
    assert b"track-backdrop-swatch track-backdrop-citrine" in edit.content
    assert b"track-backdrop-mark" in edit.content
    assert b'value="covers"' in edit.content
    assert b"checked" in edit.content
    assert b'value="photo"' in edit.content
    assert b'id="id_image"' in edit.content
    assert b'form="delete-track"' in edit.content
    page = reader_client.get(track.get_absolute_url())
    assert b"track-backdrop-covers" in page.content
    assert b"data-cover-mix" in page.content

    saved = reader_client.post(
        reverse("tracks:edit", args=[track.slug]),
        {
            "title": "A bright list",
            "description": "Colour behind the books.",
            "slugs": book.slug,
            "backdrop": "aurora",
            "visibility": "private",
        },
    )
    assert saved.status_code == 302
    track.refresh_from_db()
    assert track.backdrop == "aurora"
    page = reader_client.get(track.get_absolute_url())
    assert b"track-backdrop-aurora" in page.content
    assert b"track-card-band-scene" not in page.content


def test_an_owner_uploads_a_track_background(reader_client, reader, book):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    track = track_create(owner=reader, title="A pictured list", description="", works=[book])
    missing = reader_client.post(
        reverse("tracks:edit", args=[track.slug]),
        {
            "title": "A pictured list",
            "description": "",
            "slugs": book.slug,
            "backdrop": "photo",
            "visibility": "private",
        },
    )
    assert missing.status_code == 200
    assert "Choose a picture to upload, or pick another background." in missing.content.decode()

    buffer = BytesIO()
    Image.new("RGB", (4, 4), (12, 80, 160)).save(buffer, format="PNG")
    upload = SimpleUploadedFile("mine.png", buffer.getvalue(), content_type="image/png")
    saved = reader_client.post(
        reverse("tracks:edit", args=[track.slug]),
        {
            "title": "A pictured list",
            "description": "A field of my own.",
            "slugs": book.slug,
            "backdrop": "citrine",
            "visibility": "private",
            "image": upload,
        },
    )
    assert saved.status_code == 302
    track.refresh_from_db()
    assert track.backdrop == "photo"
    assert track.image.name.endswith(".png")
    page = reader_client.get(track.get_absolute_url())
    assert b"track-backdrop-photo" in page.content
    assert track.image.url.encode() in page.content


def test_only_the_owner_edits_a_track(reader_client, other, book):
    track = track_create(owner=other, title="Grace's list", description="", works=[book])
    response = reader_client.get(reverse("tracks:edit", args=[track.slug]))
    assert response.status_code == 404


def test_a_reader_chooses_whether_their_track_is_public(reader_client, reader, other, client, book):
    track = track_create(owner=reader, title="Ada path", description="A private list.", works=[book])
    assert track.is_public is False
    edit = reader_client.get(reverse("tracks:edit", args=[track.slug])).content.decode()
    assert "Who can see this" in edit
    assert "Private" in edit
    assert "Public" in edit
    assert "Only you can open this track." in edit

    client.logout()
    hidden = client.get(track.get_absolute_url())
    assert hidden.status_code == 404
    client.force_login(other)
    assert client.get(track.get_absolute_url()).status_code == 404
    discover = client.get(reverse("discover")).content.decode()
    assert "Ada path" not in discover

    reader_client.force_login(reader)
    saved = reader_client.post(
        reverse("tracks:edit", args=[track.slug]),
        {
            "title": "Ada path",
            "description": "A private list.",
            "slugs": book.slug,
            "backdrop": "covers",
            "visibility": "public",
        },
    )
    assert saved.status_code == 302
    track.refresh_from_db()
    assert track.is_public is True
    client.logout()
    page = client.get(track.get_absolute_url())
    assert page.status_code == 200
    assert "Ada Lovelace" in page.content.decode()
    discover = client.get(reverse("discover")).content.decode()
    assert "Ada path" in discover
    book_page = client.get(book.get_absolute_url()).content.decode()
    assert "Ada path" in book_page

    reader_client.force_login(reader)
    reader_client.post(
        reverse("tracks:edit", args=[track.slug]),
        {
            "title": "Ada path",
            "description": "A private list.",
            "slugs": book.slug,
            "backdrop": "covers",
            "visibility": "private",
        },
    )
    track.refresh_from_db()
    assert track.is_public is False
    client.logout()
    assert client.get(track.get_absolute_url()).status_code == 404
    assert "Ada path" not in client.get(reverse("discover")).content.decode()


def _with_cover(work, url="https://covers.example/book.jpg"):
    from catalogue.models import Edition

    Edition.objects.create(expression=work.expressions.get(is_original=True), cover_source=url)


def _with_edition(work, isbn):
    from catalogue.models import Edition

    Edition.objects.create(
        expression=work.expressions.get(is_original=True), isbn=isbn, publisher="Penguin", year=work.year
    )


def test_search_includes_books_without_a_cover_or_edition(client):
    from catalogue.services import work_create

    cover_only = work_create(title="Persuasion", author_name="Jane Austen", year=1817)
    _with_cover(cover_only)
    work_create(title="Northanger Abbey", author_name="Jane Austen", year=1817)
    published = work_create(title="Emma", author_name="Jane Austen", year=1815)
    _with_cover(published)
    _with_edition(published, "9780141439587")

    page = client.get(reverse("discover"), {"q": "Austen"}, HTTP_HX_REQUEST="true").content.decode()
    assert "Emma" in page
    assert "Persuasion" in page
    assert "Northanger Abbey" in page
    assert 'hx-sync="this:drop"' in page
    assert 'hx-push-url="false"' in page

    menu = client.get(reverse("discover_suggest"), {"q": "Northanger"}, HTTP_HX_REQUEST="true").content.decode()
    assert "Northanger Abbey" in menu


def test_books_follow_the_reading_language(client, reader):
    from catalogue.services import work_create

    pride = work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813)
    _with_cover(pride)
    _with_edition(pride, "9780141439518")
    turkish = work_create(title="Aşk mı ve gurur mu", author_name="Jane Austen", year=1813, language="tr")
    _with_cover(turkish)
    _with_edition(turkish, "9789754580001")
    work_create(title="Sense and Sensibility", author_name="Jane Austen", year=1811)

    english = client.get(reverse("discover"), {"q": "Austen"}, HTTP_HX_REQUEST="true")
    page = english.content.decode()
    assert "Pride and Prejudice" in page
    assert "Sense and Sensibility" in page
    assert "Aşk mı ve gurur mu" not in page

    reader.reading_languages = ["tr"]
    reader.save(update_fields=["reading_languages"])
    client.force_login(reader)
    turkish = client.get(reverse("discover"), {"q": "Austen"}, HTTP_HX_REQUEST="true")
    assert "Aşk mı ve gurur mu" in turkish.content.decode()
    assert "Pride and Prejudice" not in turkish.content.decode()


def test_reading_languages_are_a_dropdown(reader_client, reader):
    reader.reading_languages = ["en", "nl"]
    reader.save(update_fields=["reading_languages"])
    page = reader_client.get(reverse("accounts:settings"))
    body = page.content.decode()
    assert "Add a language" in body
    assert "Turkish" in body
    assert "Languages you speak" not in body
    assert 'data-code="en"' in body
    assert body.index('data-code="en"') < body.index('data-code="nl"')
    assert "reading-languages.js" in body
    assert "data-up" in body
    assert "data-remove" in body
    reader_client.post(reverse("accounts:settings"), {"name": "Ada Lovelace", "reading_languages": "nl,en"})
    reader.refresh_from_db()
    assert reader.reading_languages == ["nl", "en"]
    saved = reader_client.get(reverse("accounts:settings")).content.decode()
    assert saved.index('data-code="nl"') < saved.index('data-code="en"')


def test_settings_hides_remove_photo_when_there_is_none(reader_client, reader):
    page = reader_client.get(reverse("accounts:settings"))
    assert b"Remove photo" not in page.content
    assert b'id="id_photo"' in page.content


def test_settings_lists_the_subjects_readers_can_know(reader_client, reader):
    page = reader_client.get(reverse("accounts:settings")).content.decode()
    assert "You know most about" in page
    for subject in ("Literature", "Science", "Politics", "Mathematics", "Art", "Sport", "Mythology"):
        assert subject in page
    assert "Site language" not in page
    assert "View your profile" in page
    saved = reader_client.post(
        reverse("accounts:settings"),
        {"name": "Ada Lovelace", "study_fields": ["Science", "Art", "History"]},
    )
    assert saved.status_code == 302
    reader.refresh_from_db()
    assert reader.study_fields == ["Science", "Art", "History"]
    profile = reader_client.get(reader.get_absolute_url()).content.decode()
    assert "Science" in profile
    assert "Art" in profile


def test_settings_keeps_a_subject_already_on_the_profile(reader_client, reader):
    reader.study_fields = ["novels"]
    reader.save(update_fields=["study_fields"])
    page = reader_client.get(reverse("accounts:settings")).content.decode()
    assert "Novels" in page
    reader_client.post(reverse("accounts:settings"), {"name": "Ada Lovelace", "study_fields": ["novels", "Poetry"]})
    reader.refresh_from_db()
    assert reader.study_fields == ["novels", "Poetry"]


def test_settings_asks_for_at_most_eight_subjects(reader_client, reader):
    too_many = ["Literature", "History", "Philosophy", "Science", "Politics", "Art", "Sport", "Poetry", "Nature"]
    page = reader_client.post(reverse("accounts:settings"), {"name": "Ada Lovelace", "study_fields": too_many})
    assert page.status_code == 200
    assert "Choose at most 8." in page.content.decode()
    reader.refresh_from_db()
    assert reader.study_fields == []


def test_a_book_swap_does_not_load_every_edition(client, book):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from catalogue.models import Edition

    _with_cover(book)
    _with_edition(book, "9780141439518")
    Edition.objects.create(expression=book.expressions.get(is_original=True), publisher="A later printing", year=2001)

    with CaptureQueriesContext(connection) as captured:
        found = client.get(reverse("discover"), {"q": "pride"}, HTTP_HX_REQUEST="true")
    assert b"Pride and Prejudice" in found.content
    sql = "\n".join(query["sql"] for query in captured.captured_queries)
    assert "unnest" not in sql
    edition_rows = [query["sql"] for query in captured.captured_queries if '"editions"' in query["sql"]]
    assert edition_rows
    assert all("cover" in query for query in edition_rows)


def test_a_track_page_is_a_shelf_and_a_path(client, book):
    _with_cover(book)
    track = track_create(owner=None, title="The Tour", description="A race.", works=[book])
    track.tagline = "Three weeks"
    track.tags = ["cycling"]
    track.save(update_fields=["tagline", "tags"])
    stop = track.stops.get()
    stop.note = "Kilometre by kilometre."
    stop.save(update_fields=["note"])

    page = client.get(reverse("tracks:detail", args=[track.slug]))
    body = page.content.decode()
    assert page.status_code == 200
    assert "Start this track" in body
    assert "Save for later" in body
    assert "track-path" in body
    assert "track-rail-scroller" in body
    assert "Pride and Prejudice" in body
    assert "Kilometre by kilometre." in body
    assert "cycling" in body
    assert 'aria-label="Book"' in body
    assert "media-kinds" in body
    assert "cover-spinner" in body
    assert "track-shelf-img" in body


def test_tracks_are_on_the_page_and_load_more(client):
    from tracks.services import track_create

    for number in range(1, 27):
        track_create(owner=None, title=f"Track {number:02d}", description="A subject.", works=[])

    page = client.get(reverse("discover"))
    body = page.content.decode()
    results = body.split('id="results"', 1)[1].split('id="elsewhere"', 1)[0]
    assert "Track 01" in results
    assert "Track 24" in results
    assert "Track 25" not in results
    assert "Track 26" not in results
    assert "Load more" in results
    assert "track-card-title" in results
    assert "Why this track" not in results
    assert 'id="books"' not in results
    assert 'id="movies"' not in results
    assert "track-card-pending" not in results
    assert 'hx-trigger="revealed"' not in body
    assert 'hx-trigger="load"' not in results
    assert 'id="placeholder-tracks"' in body
    assert 'src="/static/js/pending.js"' in body
    assert 'hx-target="closest .load-more"' in body
    assert 'hx-disinherit="hx-sync"' in body

    first = client.get(reverse("discover"), HTTP_HX_REQUEST="true")
    swapped = first.content.decode()
    assert "Track 01" in swapped
    assert 'id="placeholder-tracks"' not in swapped
    assert "Track 24" in swapped
    assert "Track 25" not in swapped
    assert "Track 26" not in swapped
    assert "Load more" in swapped

    second = client.get(reverse("discover"), {"page": 2}, HTTP_HX_REQUEST="true")
    later = second.content.decode()
    assert "Track 25" in later
    assert "Track 26" in later
    assert "Track 01" not in later
    assert "Load more" not in later


def test_discover_cards_show_media_type_and_counts(client, book):
    from catalogue.services import movie_create

    _with_cover(book)
    movie = movie_create(title="The Matrix", director="Lana Wachowski", year=1999, wikidata="Q83495")
    books_only = track_create(owner=None, title="The English novel", description="A subject.", works=[book])
    books_only.tagline = "How the novel grew up"
    books_only.save(update_fields=["tagline"])
    mixed = track_create(owner=None, title="Questions", description="A mixed track.", items=[book, movie])
    mixed.tagline = "Books and a film"
    mixed.save(update_fields=["tagline"])
    from catalogue.services import work_create

    extra = [book]
    for index in range(3):
        extra.append(work_create(title=f"Later book {index}", author_name="Ada Writer", year=1900 + index))
    longer = track_create(owner=None, title="A longer track", description="A subject.", works=extra)

    page = client.get(reverse("discover")).content.decode()
    results = page.split('id="results"', 1)[1].split('id="elsewhere"', 1)[0]
    assert "How the novel grew up" in results
    assert "1 book" in results
    assert 'aria-label="Book"' in results
    assert "Books and a film" in results
    assert "2 items" in results
    assert 'aria-label="Movie"' in results
    assert "track-card-title" in results
    assert "1 more" in results
    assert longer.title in results
    assert results.count(" more") == 1
    assert "cover-spinner" in results
    assert 'crossorigin="anonymous"' not in results

    home = client.get(reverse("home")).content.decode()
    assert "How the novel grew up" in home
    assert "track-card-title" in home
    assert "Why this track" not in home
    assert "cover-spinner" in home


def test_bootstrap_loads_from_the_app(client):
    # Site JS is an ES module on the app origin. Bootstrap is imported from it
    # once (messages.js / book-dialog.js), not loaded again as a hashed script.
    page = client.get(reverse("discover")).content.decode()
    assert 'type="module" src="/static/js/messages.js"' in page
    assert 'type="module" src="/static/js/book-dialog.js"' in page
    assert "bootstrap.bundle.min.js" not in page
    assert "blob.core.windows.net" not in page
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "static" / "js"
    assert 'import "../vendor/bootstrap.bundle.min.js"' in (root / "messages.js").read_text()
    assert 'from "../vendor/bootstrap.bundle.min.js"' in (root / "book-dialog.js").read_text()
    assert 'id="book-dialog"' in page
    assert "dialog-instant" in page
    css = (Path(__file__).resolve().parents[1] / "static" / "css" / "openread.css").read_text()
    assert "--bs-menu-transition-duration: 0s" in css
    assert "--bs-dialog-transition-duration: 0s" in css


def test_mobile_navigation_uses_a_bottom_tab_bar(client):
    page = client.get(reverse("discover")).content.decode()
    assert 'class="app-tabs' in page
    assert "navbar-toggler" not in page
    assert 'id="site-sidebar"' not in page
    assert 'id="site-search"' in page
    assert 'class="btn-icon site-search-open"' in page
    assert 'class="btn-icon site-search-back"' in page
    assert 'class="navbar-brand fs-xl' in page
    assert 'Open<span class="fg-primary">Read</span>' in page
    assert 'id="site-nav"' not in page
    assert ">Discover<" in page
    assert ">Shelf<" in page
    tabs = page.split('class="app-tabs', 1)[1]
    assert "Account" not in tabs
    assert 'href="/accounts/login/"' in page
    assert "Account menu" not in tabs

    login = client.get(reverse("account_login")).content.decode()
    assert "app-tabs" not in login


def test_account_menu_lives_in_the_navbar(reader_client):
    page = reader_client.get(reverse("discover")).content.decode()
    top = page.split('class="site-top"', 1)[1].split('class="app-tabs', 1)[0]
    tabs = page.split('class="app-tabs', 1)[1]
    assert "Account menu" in top
    assert 'data-bs-placement="bottom-end"' in top
    assert "Messages" in top
    assert "Profile" in top
    assert "Settings" in top
    assert "Account menu" not in tabs
    assert "Messages" not in tabs


def test_theme_switcher_offers_light_dark_and_system(client):
    page = client.get(reverse("home")).content.decode()
    assert 'src="/static/js/theme.js"' in page
    assert 'id="theme-switcher"' in page
    assert 'data-bs-theme-value="light"' in page
    assert 'data-bs-theme-value="dark"' in page
    assert 'data-bs-theme-value="auto"' in page
    assert 'data-bs-theme="light"' not in page.split("<body", 1)[0]

    login = client.get(reverse("account_login")).content.decode()
    assert 'src="/static/js/theme.js"' in login
    assert 'id="theme-switcher"' in login


def test_search_suggestions_include_tracks_books_and_movies(client, book):
    from catalogue.services import movie_create

    _with_cover(book)
    _with_edition(book, "9780141439518")
    track = track_create(owner=None, title="Pride and the novel", description="Austen.", works=[book])
    track.tags = ["novels"]
    track.save(update_fields=["tags"])
    movie_create(title="Pride and Prejudice", director="Joe Wright", year=2005)

    page = client.get(reverse("discover")).content.decode()
    assert 'class="site-search-clear"' in page
    menu = client.get(reverse("discover_suggest"), {"q": "pride"}, HTTP_HX_REQUEST="true").content.decode()
    assert "Pride and the novel" in menu
    assert "Pride and Prejudice" in menu
    assert "Joe Wright" in menu
    assert "Search for" in menu

    scoped = client.get(reverse("discover_suggest"), {"q": "nov", "tags": "novels"}).content.decode()
    assert "Selected" in scoped
    assert "novels" in scoped


def test_topics_live_in_the_search_menu(client):
    for index in range(16):
        track = track_create(owner=None, title=f"Topic track {index}", description="A subject.", works=[])
        track.tags = [f"topic {index:02d}"]
        track.save(update_fields=["tags"])

    page = client.get(reverse("discover")).content.decode()
    assert 'id="search-topics"' in page
    assert "topic 00" in page
    assert "topic 15" in page
    assert 'id="discover-filters"' not in page
    assert "more topics" not in page

    scoped = client.get(reverse("discover"), {"tags": "topic 00"}).content.decode()
    assert "Search in topic 00" in scoped
    assert "site-search-pill" in scoped

    swapped = client.get(
        reverse("discover"),
        {"tags": "topic 00"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="discover-body",
    ).content.decode()
    assert 'id="search-scope"' in swapped
    assert "hx-swap-oob" in swapped
    assert "site-search-pill" in swapped
    assert 'id="discover-filters"' not in swapped

    restored = client.get(
        reverse("discover"),
        {"q": "topic"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_HISTORY_RESTORE_REQUEST="true",
    ).content.decode()
    assert 'id="site-search"' in restored
    assert 'id="discover-body"' in restored
    assert "topic 01" in restored
    assert "topic 15" in restored
    assert "No more topics for this search." not in restored


def test_discover_is_one_page_and_a_book_opens_from_it(client, book):
    page = client.get(reverse("discover")).content.decode()
    assert "Discover" in page
    assert "A subject, a book, a movie or an author" in page
    results = page.split('id="results"', 1)[1].split('id="elsewhere"', 1)[0]
    assert "track-card-pending" not in results
    assert 'hx-trigger="revealed"' not in page
    assert "Tracks or books" not in page

    detail = client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "First published 1813" in detail
    assert 'id="editions"' in detail
    assert "English" in detail
    assert "Want to read" in detail


def test_a_book_page_lists_tracks_as_compact_rows(client, book, another_book):
    track = track_create(owner=None, title="Two books", description="A pair.", works=[book, another_book])
    track.tagline = "A short pair"
    track.save(update_fields=["tagline"])
    page = client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    tracks = page.split('id="tracks"', 1)[1]
    assert "book-track-row" in tracks
    assert "Two books" in tracks
    assert "A short pair" in tracks
    assert "2 books" in tracks
    assert track.get_absolute_url() in tracks
    assert "track-card" not in tracks
    assert "Why this track" not in tracks

    quick = client.get(reverse("catalogue:quick", args=[book.slug])).content.decode()
    assert "Open its page" in quick
    assert "Pride and Prejudice" in quick


def test_reading_status_menu_escapes_the_book_dialog(reader_client, book):
    # Logged-in quick look: the split status menu must use fixed positioning so
    # options stay clickable inside the scrollable phone dialog.
    quick = reader_client.get(reverse("catalogue:quick", args=[book.slug])).content.decode()
    assert 'data-bs-toggle="menu"' in quick
    assert 'data-bs-strategy="fixed"' in quick
    assert "menu-toggle-split" in quick


def test_readers_stack_as_avatars(client, book, reader, other):
    Reading.objects.create(user=reader, work=book, status=Reading.Status.READING)
    Reading.objects.create(user=other, work=book, status=Reading.Status.FINISHED)
    page = client.get(reverse("catalogue:book", args=[book.slug])).content.decode()
    assert "avatar-stack" in page
    assert "AL" in page
    assert "GH" in page
    assert reader.get_absolute_url() in page
    assert other.get_absolute_url() in page


def test_the_quick_look_suggests_other_books(client):
    from catalogue.services import work_create

    pride = work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813, categories=["classics"])
    emma = work_create(title="Emma", author_name="Jane Austen", year=1815, categories=["classics"])
    dickens = work_create(title="Great Expectations", author_name="Charles Dickens", year=1861, categories=["classics"])
    for work, isbn in ((pride, "9780141439518"), (emma, "9780141439587"), (dickens, "9780141439563")):
        _with_cover(work)
        _with_edition(work, isbn)

    page = client.get(reverse("catalogue:quick", args=[pride.slug])).content.decode()
    assert "More by Jane Austen" in page
    assert "Emma" in page
    assert "Popular in Classics" in page
    assert "Great Expectations" in page


def test_more_by_and_the_author_page_include_books_without_a_cover_or_edition(client):
    from catalogue.models import Author
    from catalogue.services import work_create

    pride = work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813)
    _with_cover(pride)
    _with_edition(pride, "9780141439518")
    persuasion = work_create(title="Persuasion", author_name="Jane Austen", year=1817)
    _with_cover(persuasion)
    work_create(title="Northanger Abbey", author_name="Jane Austen", year=1817)

    page = client.get(reverse("catalogue:quick", args=[pride.slug])).content.decode()
    assert "More by Jane Austen" in page
    assert "Persuasion" in page
    assert "Northanger Abbey" in page

    author = Author.objects.get(name="Jane Austen")
    listing = client.get(reverse("catalogue:author", args=[author.slug])).content.decode()
    assert "Pride and Prejudice" in listing
    assert "Persuasion" in listing
    assert "Northanger Abbey" in listing

    tracks = client.get(reverse("discover")).content.decode()
    assert "A subject, a book, a movie or an author" in tracks
    assert "site-search-key" in tracks
    assert "A title or an author" not in tracks


def test_the_bookshelf_shows_every_shelf_on_one_page(reader_client):
    page = reader_client.get(reverse("bookshelf:index")).content.decode()
    assert "Nothing on your shelf yet" in page
    assert 'id="bookshelf-body"' in page
    assert "shelf-tab" not in page
    assert 'id="placeholder-shelf-books"' not in page
    assert ">Import<" not in page
    assert ">Shelf<" in page
    assert "Bookshelf" not in page
    assert reverse("tracks:create") in page
    assert "Suggest a title" in page


def test_the_shelf_loads_books_without_a_query_per_title(reader_client, reader, django_assert_max_num_queries):
    from catalogue.services import work_create

    for index in range(8):
        work = work_create(title=f"Shelf book {index}", author_name="A Writer", year=1900 + index)
        Reading.objects.create(user=reader, work=work, status=Reading.Status.FINISHED)
    with django_assert_max_num_queries(25):
        page = reader_client.get(reverse("bookshelf:index")).content.decode()
    assert "Finished" in page
    assert "Shelf book 0" in page
    assert "Shelf book 7" in page


def test_the_tracks_shelf_is_one_grid(reader_client, book, another_book):
    following = track_create(owner=None, title="Following one", description="A pair.", works=[book, another_book])
    saved = track_create(owner=None, title="Saved one", description="A pair.", works=[book])
    reader_client.post(reverse("tracks:follow", args=[following.slug]), {"state": "following"})
    reader_client.post(reverse("tracks:follow", args=[saved.slug]), {"state": "saved"})
    page = reader_client.get(reverse("bookshelf:index")).content.decode()
    assert "Following one" in page
    assert "Saved one" in page
    assert "Following" in page
    assert "Saved" in page
    assert "0 of 2" in page
    assert "Saved for later" not in page
    assert ">Following</h2>" not in page
    assert ">Completed</h2>" not in page
    assert ">Made by you</h2>" not in page
    shelf = page.split('id="bookshelf-body"', 1)[1].split("<footer", 1)[0]
    assert "Create a track" not in shelf


def test_the_shelf_swap_keeps_the_next_book_on_a_track(reader_client, book, another_book):
    track = track_create(owner=None, title="Two books", description="A pair.", works=[book, another_book])
    reader_client.post(reverse("tracks:follow", args=[track.slug]), {"state": "following"})
    page = reader_client.get(
        reverse("bookshelf:index"),
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="bookshelf-body",
    )
    body = page.content.decode()
    assert "Up next" in body
    assert "Up next on your tracks" not in body
    assert "Your picks" not in body
    assert "Pride and Prejudice" in body
    assert "media-poster-title" in body
    assert "Jane Eyre" not in body

    reader_client.post(reverse("bookshelf:status", args=[book.slug]), {"status": "finished"})
    later = reader_client.get(
        reverse("bookshelf:index"),
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="bookshelf-body",
    )
    moved = later.content.decode()
    want = moved.split('id="shelf-want"', 1)[1].split("</section>", 1)[0]
    finished = moved.split('id="shelf-finished"', 1)[1].split("</section>", 1)[0]
    assert "Jane Eyre" in want
    assert "Pride and Prejudice" not in want
    assert "Pride and Prejudice" in finished


def test_track_search_keeps_every_chosen_tag(client, book):
    from tracks.services import track_create

    both = track_create(owner=None, title="The peloton", description="July.", works=[book])
    only = track_create(owner=None, title="A bicycle", description="One tag.", works=[])
    both.tags = ["cycling", "france", "sport"]
    only.tags = ["cycling"]
    both.save(update_fields=["tags"])
    only.save(update_fields=["tags"])
    page = client.get(reverse("discover"), {"tags": "cycling,france"}, HTTP_HX_REQUEST="true").content.decode()
    assert both.title in page
    assert only.title not in page

    by_book = client.get(reverse("discover"), {"q": "Pride"}, HTTP_HX_REQUEST="true")
    assert by_book.status_code == 200
    assert both.title in by_book.content.decode()
    assert only.title not in by_book.content.decode()

    scoped_books = client.get(
        reverse("discover"),
        {"q": "Pride", "tags": "cycling"},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    assert both.title in scoped_books
    assert "Not on OpenRead yet?" not in scoped_books

    other_topic = client.get(
        reverse("discover"),
        {"q": "Pride", "tags": "art"},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    assert both.title not in other_topic


def test_a_topic_label_scopes_matching_books(client, book):
    _with_cover(book)
    _with_edition(book, "9780141439518")
    novel = track_create(owner=None, title="The English novel", description="A subject.", works=[book])
    novel.tags = ["classics"]
    novel.save(update_fields=["tags"])
    ride = track_create(owner=None, title="The Tour", description="A race.", works=[])
    ride.tags = ["cycling"]
    ride.save(update_fields=["tags"])

    scoped = client.get(
        reverse("discover"),
        {"q": "Pride", "tags": "classics"},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    assert "Pride and Prejudice" in scoped

    other = client.get(
        reverse("discover"),
        {"q": "Pride", "tags": "cycling"},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    assert "Pride and Prejudice" not in other
    assert "No tracks match that." in other


def test_reflections_are_not_on_the_site(reader_client, book):
    missing = reader_client.get("/reflections/")
    assert missing.status_code == 404
    page = reader_client.get(reverse("catalogue:book", args=[book.slug]))
    assert b"Write a reflection" not in page.content
    assert b"Reflections" not in page.content


def test_message_between_readers(reader_client, reader, other):
    response = reader_client.post(
        reverse("messaging:thread", args=[other.handle]),
        {"body": "What did you make of the first line?"},
    )
    assert response.status_code == 200
    assert Message.objects.filter(sender=reader, recipient=other).exists()
    inbox = reader_client.get(reverse("messaging:inbox"))
    assert other.name.encode() in inbox.content

    other_client = reader_client
    other_client.force_login(other)
    discover = other_client.get(reverse("discover"))
    assert b"avatar-status status-message" in discover.content
    assert b"New message" in discover.content


def test_create_suggest_and_import_live_across_the_site(reader_client):
    discover = reader_client.get(reverse("discover")).content.decode()
    assert "Suggest a title" in discover
    assert "Create a track" in discover
    assert "Import your shelf" in discover
    assert 'class="menu-item" type="submit">Create a track' not in discover
    assert ">Suggest a book<" not in discover
    assert ">Import books<" not in discover
    settings = reader_client.get(reverse("accounts:settings")).content.decode()
    assert "Import books and movies" in settings
    start = reader_client.get(reverse("tracks:create"))
    assert start.status_code == 200
    assert "Start a track" in start.content.decode()


def test_suggestion_becomes_a_book(reader_client, client, admin_reader):
    reader_client.post(
        reverse("suggestions:suggest"),
        {
            "title": "Middlemarch",
            "author": "George Eliot",
            "year": "1871",
            "difficulty": "demanding",
            "note": "A town, closely watched.",
            "url": "",
            "ol_work": "",
        },
    )
    suggestion = Suggestion.objects.get()
    assert suggestion.status == Suggestion.Status.PENDING
    client.force_login(admin_reader)
    client.post(
        reverse("suggestions:decide", args=[suggestion.pk]),
        {"status": "approved", "reason": "", "difficulty": "demanding"},
    )
    suggestion.refresh_from_db()
    assert suggestion.status == Suggestion.Status.APPROVED
    assert suggestion.work_id is not None


def test_a_movie_suggestion_can_be_approved(reader_client, client, admin_reader):
    page = reader_client.get(reverse("suggestions:suggest"), {"title": "Stalker", "kind": "movie"}).content.decode()
    assert "Suggest a book or movie" in page
    assert 'value="Stalker"' in page
    reader_client.post(
        reverse("suggestions:suggest"),
        {
            "kind": "movie",
            "title": "Stalker",
            "author": "Andrei Tarkovsky",
            "year": "1979",
            "difficulty": "",
            "note": "A journey into the Zone.",
            "url": "",
            "ol_work": "",
        },
    )
    suggestion = Suggestion.objects.get(title="Stalker")
    assert suggestion.kind == Suggestion.Kind.MOVIE
    client.force_login(admin_reader)
    client.post(
        reverse("suggestions:decide", args=[suggestion.pk]),
        {"status": "approved", "reason": "", "difficulty": "challenging"},
    )
    suggestion.refresh_from_db()
    assert suggestion.status == Suggestion.Status.APPROVED
    assert suggestion.movie_id is not None
    assert suggestion.movie.title == "Stalker"


def test_import_matches_a_title(reader_client, reader, book):
    csv = "Title,Author,Exclusive Shelf\nPride and Prejudice,Jane Austen,read\nMissing Book,Nobody,to-read\n"
    chooser = reader_client.get(reverse("bookshelf:import"))
    assert b"Goodreads" in chooser.content
    assert b"The StoryGraph" in chooser.content
    response = reader_client.post(reverse("bookshelf:import"), {"source": "goodreads", "export": _file(csv)})
    assert response.status_code == 200
    assert b"Pride and Prejudice" in response.content
    reader_client.post(reverse("bookshelf:import"), {"confirm": "1"})
    assert Reading.objects.get(user=reader, work=book).status == Reading.Status.FINISHED

    storygraph = "Title,Authors,Read Status\nPride and Prejudice,Jane Austen,read\n"
    wrong = reader_client.post(reverse("bookshelf:import"), {"source": "storygraph", "export": _file(csv)})
    assert wrong.status_code == 302
    story = reader_client.post(reverse("bookshelf:import"), {"source": "storygraph", "export": _file(storygraph)})
    assert b"Pride and Prejudice" in story.content


def test_letterboxd_import_matches_a_movie(reader_client, reader):
    from catalogue.services import movie_create

    movie = movie_create(title="The Matrix", director="Lana Wachowski, Lilly Wachowski", year=1999)
    chooser = reader_client.get(reverse("bookshelf:import")).content.decode()
    assert "Letterboxd" in chooser
    csv = "Date,Name,Year,Letterboxd URI\n2024-01-01,The Matrix,1999,https://boxd.it/matrix\nMissing Film,1990,\n"
    preview = reader_client.post(
        reverse("bookshelf:import"),
        {"source": "letterboxd", "export": _file(csv, name="watched.csv")},
    )
    assert preview.status_code == 200
    assert b"The Matrix" in preview.content
    reader_client.post(reverse("bookshelf:import"), {"confirm": "1"})
    from bookshelf.models import Watch

    assert Watch.objects.get(user=reader, movie=movie).status == Watch.Status.WATCHED


def test_signup_can_skip_the_profile_and_the_import(client, reader):
    reader.welcome = reader.Welcome.PROFILE
    reader.save(update_fields=["welcome"])
    client.force_login(reader)
    page = client.get(reverse("accounts:welcome"))
    body = page.content.decode()
    assert "Set up your account" in body
    assert "Your profile" in body
    assert "Import your shelf" in body
    assert "Languages you speak" not in body
    assert "Science" in body
    assert "Mythology" in body
    imported = client.get(reverse("accounts:welcome_import"))
    # still on the profile step until they continue
    assert imported.url == reverse("accounts:welcome")
    skipped = client.post(reverse("accounts:welcome"), {"skip": "1"})
    assert skipped.url == reverse("accounts:welcome_import")
    step = client.get(skipped.url).content.decode()
    assert "Goodreads" in step
    assert "The StoryGraph" in step
    assert "Import your shelf" in step
    assert "Letterboxd" in step
    reader.refresh_from_db()
    assert reader.welcome == reader.Welcome.IMPORT
    done = client.post(reverse("accounts:welcome_import"), {"skip": "1"})
    assert done.url == reverse("discover")
    reader.refresh_from_db()
    assert reader.welcome == reader.Welcome.DONE


def test_a_profile_reads_like_the_public_page(reader_client, reader, other):
    mine = reader_client.get(reader.get_absolute_url()).content.decode()
    assert "Edit your profile" in mine
    assert "0 finished" in mine
    assert "No bio yet" in mine
    theirs = reader_client.get(other.get_absolute_url()).content.decode()
    assert "Ask Grace a question" in theirs
    assert "hasn't written a bio yet" in theirs


def test_open_library_uses_an_isbn_cover_when_the_work_has_no_cover_id(client, monkeypatch):
    def fake(url, params=None, timeout=20):
        return {
            "docs": [
                {
                    "key": "/works/OL3W",
                    "title": "Only an ISBN",
                    "author_name": ["Cara"],
                    "isbn": ["9780141439518"],
                }
            ]
        }

    monkeypatch.setattr("catalogue.elsewhere.get_json", fake)
    page = client.get(reverse("catalogue:open_library"), {"q": "isbn"})
    assert b"Only an ISBN" in page.content
    assert b"https://covers.openlibrary.org/b/isbn/9780141439518-M.jpg?default=false" in page.content
    assert b"cover-fallback" in page.content


def test_saving_from_open_library_adds_the_work_without_a_shelf_mark(reader_client, reader, monkeypatch):
    from catalogue.models import Work

    monkeypatch.setattr("catalogue.elsewhere.get_json", lambda url, params=None, timeout=20: {"docs": []})
    response = reader_client.post(
        reverse("catalogue:open_library_add"),
        {"ol": "OL2W", "title": "Not here yet", "author": "Bea", "year": "1999", "cover": "5", "q": "pride"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="book-dialog-body",
    )
    work = Work.objects.get(ol_work="OL2W")
    assert work.source == Work.Source.OPENLIBRARY
    edition = work.expressions.get(is_original=True).editions.get()
    assert edition.cover_source.endswith("/5-L.jpg")
    assert edition.year == 1999
    assert not Reading.objects.filter(user=reader, work=work).exists()
    assert b"is on OpenRead now" in response.content
    assert b"Not here yet" in response.content
    assert b'hx-swap-oob="beforeend:#flash"' in response.content
    listing = response.content.split(b'id="open-library-results"', 1)[1]
    assert b"is on OpenRead now" not in listing
    assert b"Want to read" in response.content


def _file(text: str, name: str = "export.csv"):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, text.encode(), content_type="text/csv")
