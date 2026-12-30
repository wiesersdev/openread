import pytest
from django.core.management import call_command

from catalogue.catalog_books import import_more_books
from catalogue.models import Edition, Work
from catalogue.more_books import MORE_BOOKS
from catalogue.services import work_create

pytestmark = pytest.mark.django_db


def test_the_notable_book_list_has_one_wikidata_item_each():
    ids = [row["wikidata"] for row in MORE_BOOKS]
    assert len(MORE_BOOKS) == 975
    assert len(set(ids)) == 975
    assert MORE_BOOKS[0]["title"] == "Iliad"
    assert MORE_BOOKS[0]["author"] == "Homer"
    pride = next(row for row in MORE_BOOKS if row["wikidata"] == "Q170583")
    assert pride["title"] == "Pride and Prejudice"
    assert pride["author"] == "Jane Austen"
    assert pride["ol_work"] == "OL66554W"


def test_import_more_books_adds_a_book_and_fills_one_already_stored(monkeypatch):
    monkeypatch.setattr(
        "catalogue.catalog_books.MORE_BOOKS",
        [
            {
                "wikidata": "Q170583",
                "title": "Pride and Prejudice",
                "author": "Jane Austen",
                "year": 1813,
                "ol_work": "OL66554W",
            },
            {
                "wikidata": "Q208460",
                "title": "Nineteen Eighty-Four",
                "author": "George Orwell",
                "year": 1949,
                "ol_work": "OL1168091W",
            },
        ],
    )
    existing = work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813)
    saved = import_more_books()
    assert [work.wikidata for work in saved] == ["Q170583", "Q208460"]
    pride = Work.objects.get(pk=existing.pk)
    assert pride.wikidata == "Q170583"
    assert pride.ol_work == "OL66554W"
    assert pride.is_curated
    orwell = Work.objects.get(wikidata="Q208460")
    assert orwell.year == 1949
    assert orwell.is_curated
    assert orwell.ol_work == "OL1168091W"
    assert Edition.objects.filter(expression__work=orwell, year=1949).exists()
    assert Work.objects.filter(wikidata__in=["Q170583", "Q208460"]).count() == 2

    import_more_books()
    assert Work.objects.filter(wikidata__in=["Q170583", "Q208460"]).count() == 2


def test_the_more_books_command_uses_the_same_store(monkeypatch):
    monkeypatch.setattr(
        "catalogue.catalog_books.MORE_BOOKS",
        [
            {
                "wikidata": "Q208460",
                "title": "Nineteen Eighty-Four",
                "author": "George Orwell",
                "year": 1949,
                "ol_work": "OL1168091W",
            }
        ],
    )
    call_command("import_more_books")
    assert Work.objects.filter(wikidata="Q208460", is_curated=True).exists()
