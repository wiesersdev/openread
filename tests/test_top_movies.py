import pytest
from django.core.management import call_command

from catalogue.models import Movie
from catalogue.more_movies import MORE_MOVIES
from catalogue.services import movie_create
from catalogue.top_movies import TOP_MOVIES, import_more_movies, import_top_movies

pytestmark = pytest.mark.django_db


def test_the_top_100_list_has_one_wikidata_item_each():
    ids = [row["wikidata"] for row in TOP_MOVIES]
    assert len(TOP_MOVIES) == 100
    assert len(set(ids)) == 100
    assert TOP_MOVIES[0]["title"] == "The Shawshank Redemption"
    assert TOP_MOVIES[15]["wikidata"] == "Q83495"


def _fetch(url, params=None, timeout=20):
    params = params or {}
    if "wikidata.org" in url:
        ids = (params.get("ids") or "").split("|")
        entities = {}
        for item in ids:
            if item == "Q172241":
                entities[item] = {
                    "labels": {"mul": {"value": "The Shawshank Redemption"}},
                    "claims": {
                        "P57": [{"mainsnak": {"datavalue": {"value": {"id": "Q295445"}}}}],
                        "P577": [{"mainsnak": {"datavalue": {"value": {"time": "+1994-09-23T00:00:00Z"}}}}],
                    },
                    "sitelinks": {"enwiki": {"title": "The Shawshank Redemption"}},
                }
            elif item == "Q83495":
                entities[item] = {
                    "labels": {"en": {"value": "The Matrix"}},
                    "claims": {
                        "P57": [
                            {"mainsnak": {"datavalue": {"value": {"id": "Q230047"}}}},
                            {"mainsnak": {"datavalue": {"value": {"id": "Q230044"}}}},
                        ],
                        "P577": [{"mainsnak": {"datavalue": {"value": {"time": "+1999-03-31T00:00:00Z"}}}}],
                        "P18": [{"mainsnak": {"datavalue": {"value": "The Matrix.png"}}}],
                    },
                    "sitelinks": {"enwiki": {"title": "The Matrix"}},
                }
            elif item == "Q295445":
                entities[item] = {"labels": {"en": {"value": "Frank Darabont"}}}
            elif item == "Q230047":
                entities[item] = {"labels": {"en": {"value": "Lana Wachowski"}}}
            elif item == "Q230044":
                entities[item] = {"labels": {"en": {"value": "Lilly Wachowski"}}}
        return {"entities": entities}
    titles = (params.get("titles") or "").split("|")
    pages = []
    for title in titles:
        if title == "The Shawshank Redemption":
            pages.append(
                {
                    "title": title,
                    "extract": (
                        "Two imprisoned men bond over a number of years. "
                        "The story follows Andy Dufresne after he is sentenced to life at Shawshank, "
                        "and the friendship he forms with Red while the sentence runs on."
                    ),
                    "thumbnail": {
                        "source": "https://upload.wikimedia.org/wikipedia/en/8/81/ShawshankRedemptionMoviePoster.jpg?utm_source=en.wikipedia.org"
                    },
                }
            )
        elif title == "The Matrix":
            pages.append(
                {
                    "title": title,
                    "extract": "A hacker discovers the world is a simulation.",
                    "thumbnail": {
                        "source": "https://upload.wikimedia.org/wikipedia/en/d/db/The_Matrix.png?utm_source=en.wikipedia.org"
                    },
                }
            )
    return {"query": {"pages": pages}}


def test_import_top_movies_adds_films_and_fills_one_already_stored(monkeypatch):
    monkeypatch.setattr(
        "catalogue.top_movies.TOP_MOVIES",
        [
            {"wikidata": "Q172241", "title": "The Shawshank Redemption", "year": 1994},
            {"wikidata": "Q83495", "title": "The Matrix", "year": 1999},
        ],
    )
    movie_create(title="The Matrix", director="", year=1999, wikidata="Q83495")

    saved = import_top_movies(fetch=_fetch)
    assert [movie.wikidata for movie in saved] == ["Q172241", "Q83495"]
    shawshank = Movie.objects.get(wikidata="Q172241")
    assert shawshank.title == "The Shawshank Redemption"
    assert shawshank.director == "Frank Darabont"
    assert shawshank.year == 1994
    assert "imprisoned men" in shawshank.overview
    assert "sentence runs on" in shawshank.overview
    assert not shawshank.overview.endswith("…")
    assert shawshank.poster_source.endswith("ShawshankRedemptionMoviePoster.jpg")
    matrix = Movie.objects.get(wikidata="Q83495")
    assert matrix.director == "Lana Wachowski, Lilly Wachowski"
    assert "simulation" in matrix.overview
    assert matrix.poster_source.endswith("The_Matrix.png")
    assert Movie.objects.filter(wikidata__in=["Q172241", "Q83495"]).count() == 2

    import_top_movies(fetch=_fetch)
    assert Movie.objects.filter(wikidata__in=["Q172241", "Q83495"]).count() == 2


def test_the_next_1000_list_has_one_wikidata_item_each():
    ids = [row["wikidata"] for row in MORE_MOVIES]
    top = {row["wikidata"] for row in TOP_MOVIES}
    assert len(MORE_MOVIES) == 1000
    assert len(set(ids)) == 1000
    assert not (set(ids) & top)
    assert MORE_MOVIES[0]["title"] == "Lawrence of Arabia"
    assert MORE_MOVIES[149]["title"] == "Hera Pheri"


def test_import_more_movies_adds_a_film(monkeypatch):
    monkeypatch.setattr(
        "catalogue.more_movies.MORE_MOVIES",
        [{"wikidata": "Q172241", "title": "The Shawshank Redemption", "year": 1994}],
    )
    monkeypatch.setattr("catalogue.top_movies.get_json", _fetch)
    saved = import_more_movies(fetch=_fetch)
    assert [movie.wikidata for movie in saved] == ["Q172241"]
    assert Movie.objects.get(wikidata="Q172241").director == "Frank Darabont"


def test_the_more_movies_command_uses_the_same_store(monkeypatch):
    monkeypatch.setattr(
        "catalogue.more_movies.MORE_MOVIES",
        [{"wikidata": "Q172241", "title": "The Shawshank Redemption", "year": 1994}],
    )
    monkeypatch.setattr("catalogue.top_movies.get_json", _fetch)
    call_command("import_more_movies")
    assert Movie.objects.filter(wikidata="Q172241", director="Frank Darabont").exists()


def test_the_import_command_uses_the_same_store(monkeypatch):
    monkeypatch.setattr(
        "catalogue.top_movies.TOP_MOVIES",
        [{"wikidata": "Q172241", "title": "The Shawshank Redemption", "year": 1994}],
    )
    monkeypatch.setattr("catalogue.top_movies.get_json", _fetch)
    call_command("import_top_movies")
    assert Movie.objects.filter(wikidata="Q172241", director="Frank Darabont").exists()
