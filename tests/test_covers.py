import pytest
from django.core.files.base import ContentFile

from catalogue.clients.wikidata import cover_of, cover_url
from catalogue.management.commands.fetch_covers import _choose, _cover_id, _follow
from catalogue.models import Edition, Expression, Work


def image(name: str, of: str) -> dict:
    return {"of": {"value": of}, "image": {"value": f"https://commons.wikimedia.org/wiki/Special:FilePath/{name}"}}


def test_an_edition_cover_beats_a_portrait():
    def run(_query: str) -> list[dict]:
        return [image("Jane_Austen.jpg", "2"), image("Pride_and_Prejudice_cover.jpg", "1"), image("Map.jpg", "1")]

    url = cover_of("Q170583", run)
    assert url is not None
    assert "Pride_and_Prejudice_cover.jpg" in url
    assert url.endswith("?width=500")


def test_a_portrait_is_not_a_cover():
    def run(_query: str) -> list[dict]:
        return [image("Jane_Austen.jpg", "2")]

    assert cover_of("Q170583", run) is None
    assert cover_of("not-an-item", run) is None


def test_cover_url_uses_wikidata_when_there_is_no_open_library_picture():
    def run(query: str) -> list[dict]:
        if "P648" in query:
            return [{"item": {"value": "http://www.wikidata.org/entity/Q8092"}, "ol": {"value": "OL1W"}}]
        if "P18" in query:
            assert "wd:Q8092" in query
            return [image("Emma_title_page.jpg", "2")]
        raise AssertionError(query)

    url = cover_url(item=None, ol_id="OL1W", title="Emma", author="Jane Austen", run=run)
    assert url is not None
    assert "Emma_title_page.jpg" in url


def test_cover_url_searches_by_title_and_author():
    def run(query: str) -> list[dict]:
        if "rdfs:label" in query:
            assert "Emma" in query
            return [
                {"item": {"value": "http://www.wikidata.org/entity/Q1"}, "author": {"value": "Someone Else"}},
                {"item": {"value": "http://www.wikidata.org/entity/Q8092"}, "author": {"value": "Jane Austen"}},
            ]
        return [image("Emma_cover.jpg", "1")]

    url = cover_url(item=None, ol_id=None, title="Emma", author="Jane Austen", run=run)
    assert url is not None
    assert "Emma_cover.jpg" in url


def test_choose_keeps_a_cover_when_the_open_library_title_is_in_another_language():
    docs = [
        {
            "key": "/works/OL1W",
            "title": "海辺のカフカ",
            "author_name": ["村上春樹"],
            "cover_i": 4982600,
            "edition_count": 20,
            "first_publish_year": 2002,
        },
        {
            "key": "/works/OL2W",
            "title": "A Study Guide for Kafka on the Shore",
            "author_name": ["Gale"],
            "cover_i": 1,
            "edition_count": 1,
            "first_publish_year": 2002,
        },
    ]
    chosen = _choose(docs, "Kafka on the Shore", 2002, author="Haruki Murakami")
    assert chosen is not None
    assert chosen["cover_i"] == 4982600


def test_open_library_work_redirects_are_followed(monkeypatch):
    def fake_get(url, params=None, timeout=20):
        if url.endswith("/works/OL1W.json"):
            return {"type": {"key": "/type/redirect"}, "location": "/works/OL2W"}
        if url.endswith("/works/OL2W.json"):
            return {"title": "Kafka on the Shore", "covers": [-1, 4982600]}
        raise AssertionError(url)

    monkeypatch.setattr("catalogue.management.commands.fetch_covers.get_json", fake_get)
    assert _follow("/works/OL1W.json")["title"] == "Kafka on the Shore"
    assert _cover_id("OL1W") == 4982600


@pytest.mark.django_db
def test_a_long_book_slug_still_fits_in_the_cover_name():
    slug = "1001-muffins-biscuits-doughnuts-pancakes-waffles-popovers-fritters-scones-and-other-quick-breads"
    work = Work.objects.create(slug=slug)
    expression = Expression.objects.create(work=work, language="en", title=slug, is_original=True)
    edition = Edition.objects.create(expression=expression)
    edition.cover.save(f"{slug}.jpg", ContentFile(b"cover"), save=True)
    edition.refresh_from_db()
    assert edition.cover.name == f"book_covers/{slug}.jpg"
    assert len(edition.cover.name) > 100
