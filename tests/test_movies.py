import pytest
from django.urls import reverse

from bookshelf.models import Watch
from catalogue.services import movie_create, work_create
from tracks.services import track_create

pytestmark = pytest.mark.django_db


def _movie(**kwargs):
    defaults = {
        "title": "The Matrix",
        "director": "Lana Wachowski, Lilly Wachowski",
        "year": 1999,
        "wikidata": "Q83495",
        "poster_source": "https://example.test/matrix.jpg",
    }
    defaults.update(kwargs)
    return movie_create(**defaults)


def test_a_movie_page_lists_tracks_as_compact_rows(client):
    movie = _movie()
    track = track_create(owner=None, title="Night films", description="A watch.", items=[movie])
    page = client.get(reverse("catalogue:movie", args=[movie.slug])).content.decode()
    tracks = page.split('id="tracks"', 1)[1]
    assert "book-track-row" in tracks
    assert "Night films" in tracks
    assert "1 movie" in tracks
    assert track.get_absolute_url() in tracks
    assert "track-card" not in tracks
    assert "Why this track" not in tracks


def test_a_long_movie_overview_is_cut_off_with_read_more(client):
    movie = _movie(
        overview=(
            "A hacker discovers the world is a simulation. "
            "He is offered a choice between staying in that world and seeing what is outside it.\n\n"
            "The film was released in 1999."
        )
    )
    page = client.get(reverse("catalogue:movie", args=[movie.slug])).content.decode()
    assert "movie-overview" in page
    assert "Read more" in page
    assert "Read less" in page
    assert "A hacker discovers the world is a simulation." in page
    assert "The film was released in 1999." in page


def test_a_movie_page_can_be_marked_want_to_watch(reader_client, reader):
    movie = _movie()
    page = reader_client.get(reverse("catalogue:movie", args=[movie.slug])).content.decode()
    assert "The Matrix" in page
    assert "Want to watch" in page
    assert 'aria-label="Movie"' in page

    reader_client.post(reverse("bookshelf:watch", args=[movie.slug]), {"status": "want"})
    assert Watch.objects.get(user=reader, movie=movie).status == Watch.Status.WANT

    shelf = reader_client.get(reverse("bookshelf:index"), {"shelf": "want"}).content.decode()
    assert "The Matrix" in shelf

    reader_client.post(reverse("bookshelf:watch", args=[movie.slug]), {"status": "watched"})
    finished = reader_client.get(reverse("bookshelf:index"), {"shelf": "finished"}).content.decode()
    assert "The Matrix" in finished


def test_the_shelf_keeps_books_and_movies_apart(reader_client, book):
    movie = _movie()
    reader_client.post(reverse("bookshelf:status", args=[book.slug]), {"status": "want"})
    reader_client.post(reverse("bookshelf:watch", args=[movie.slug]), {"status": "want"})

    mixed = reader_client.get(reverse("bookshelf:index"), {"shelf": "want"}).content.decode()
    assert "Pride and Prejudice" in mixed
    assert "The Matrix" in mixed
    assert "Your picks" not in mixed
    assert 'id="picks-books"' not in mixed
    assert 'id="picks-movies"' not in mixed
    assert "kind=movies" not in mixed
    assert ">All<" not in mixed
    assert 'aria-label="Book"' in mixed
    assert 'aria-label="Movie"' in mixed


def test_discover_finds_a_stored_movie(client):
    _movie()
    page = client.get(reverse("discover"), {"q": "Matrix"}, HTTP_HX_REQUEST="true").content.decode()
    assert "The Matrix" in page
    assert 'id="movies"' in page
    assert 'aria-label="Movie"' in page


def test_a_track_can_mix_a_book_and_a_movie(reader_client, reader):
    book = work_create(title="Sophie's World", author_name="Jostein Gaarder", year=1991)
    movie = _movie()
    track = track_create(owner=None, title="Questions", description="A mixed track.", items=[book, movie])
    page = reader_client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "sophies-world" in page
    assert "The Matrix" in page
    assert 'aria-label="Movie"' in page
    assert "2 items" in page

    reader_client.post(reverse("tracks:follow", args=[track.slug]), {"state": "following"})
    reader_client.post(reverse("bookshelf:status", args=[book.slug]), {"status": "finished"})
    shelf = reader_client.get(reverse("bookshelf:index"), {"shelf": "want"}).content.decode()
    assert "The Matrix" in shelf

    reader_client.post(reverse("bookshelf:watch", args=[movie.slug]), {"status": "watched"})
    done = reader_client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "You've been through the whole track." in done


def test_wikidata_can_offer_a_film_that_is_not_stored(client, monkeypatch):
    def fake_search(term):
        assert term == "arrival"
        return [
            {
                "wikidata": "Q22074142",
                "title": "Arrival",
                "director": "Denis Villeneuve",
                "year": 2016,
                "poster": "",
                "blurb": "A linguist is recruited to talk with aliens.",
            }
        ]

    monkeypatch.setattr("catalogue.views.search_films", fake_search)
    page = client.get(reverse("catalogue:films"), {"q": "arrival"}).content.decode()
    assert "Arrival" in page
    assert "Denis Villeneuve" in page
    assert "A linguist is recruited to talk with aliens." not in page
    assert "Save for later" not in page
    assert "cover-fallback" in page
    assert "Wikidata" in page
    assert "media-poster" in page
    preview = client.get(
        reverse("catalogue:films_preview"),
        {"q": "arrival", "wikidata": "Q22074142"},
    ).content.decode()
    assert "Arrival" in preview
    assert "A linguist is recruited to talk with aliens." in preview
    assert "Save for later" in preview


def test_saving_from_wikidata_adds_the_film_without_a_shelf_mark(reader_client, reader, monkeypatch):
    from catalogue.models import Movie

    monkeypatch.setattr("catalogue.views.search_films", lambda term: [])
    response = reader_client.post(
        reverse("catalogue:films_add"),
        {
            "wikidata": "Q22074142",
            "title": "Arrival",
            "director": "Denis Villeneuve",
            "year": "2016",
            "poster": "",
            "overview": "A linguist is recruited to talk with aliens.",
            "q": "arrival",
        },
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="book-dialog-body",
    )
    movie = Movie.objects.get(wikidata="Q22074142")
    assert movie.overview == "A linguist is recruited to talk with aliens."
    assert not Watch.objects.filter(user=reader, movie=movie).exists()
    assert b"is on OpenRead now" in response.content
    assert b"want to watch it" in response.content
    assert b'hx-swap-oob="beforeend:#flash"' in response.content
    listing = response.content.split(b'id="film-results"', 1)[1]
    assert b"is on OpenRead now" not in listing
