"""Add the notable books in MORE_BOOKS to the catalogue.

A book already stored under the same Wikidata item, Open Library id, or title and
author is reused. Running the import a second time changes nothing except filling
in a missing Wikidata item, Open Library id, year, curated flag, or publication year.
"""

from collections.abc import Callable

from django.core.management import call_command
from django.db.models import Q

from catalogue.models import Edition, Work, WorkAuthor
from catalogue.more_books import MORE_BOOKS
from catalogue.services import author_get_or_create, work_create
from catalogue.upload import Index


def _authors(row: dict) -> list[str]:
    return [name.strip() for name in (row.get("author") or "").split(",") if name.strip()]


def _found(row: dict, index: Index) -> Work | None:
    qid = row.get("wikidata") or None
    ol_id = row.get("ol_work") or None
    if qid:
        work = Work.objects.filter(wikidata=qid).first()
        if work is not None:
            return work
    if ol_id:
        work = (
            Work.objects.filter(ol_work=ol_id).first() or Work.objects.filter(other_ol_works__contains=[ol_id]).first()
        )
        if work is not None:
            return work
    return index.match(qid, [row["title"]], _authors(row))


def _fill(work: Work, row: dict) -> None:
    changed = []
    qid = row.get("wikidata") or None
    ol_id = row.get("ol_work") or None
    if qid and not work.wikidata and not Work.objects.filter(wikidata=qid).exclude(pk=work.pk).exists():
        work.wikidata = qid
        changed.append("wikidata")
    if ol_id and not work.ol_work and not Work.objects.filter(ol_work=ol_id).exclude(pk=work.pk).exists():
        work.ol_work = ol_id
        changed.append("ol_work")
    if row.get("year") is not None and work.year is None:
        work.year = row["year"]
        changed.append("year")
    if not work.is_curated:
        work.is_curated = True
        changed.append("is_curated")
    if changed:
        work.save(update_fields=[*changed, "updated_at"])


def _published(work: Work) -> bool:
    return (
        Edition.objects.filter(expression__work=work)
        .filter(Q(isbn__gt="") | Q(publisher__gt="") | Q(ol_edition__gt="") | Q(year__isnull=False))
        .exists()
    )


def _publish(work: Work, row: dict) -> None:
    """Give Discover a publication to show. A cover on its own is not enough."""
    year = row.get("year")
    if year is None:
        year = work.year
    if year is None or _published(work):
        return
    expression = (
        work.expressions.filter(is_original=True).first()
        or work.expressions.exclude(title="").first()
        or work.expressions.first()
    )
    if expression is None:
        return
    edition = expression.editions.order_by("id").first()
    if edition is None:
        edition = Edition(expression=expression)
    edition.year = year
    edition.save()


def _create(row: dict) -> Work:
    authors = _authors(row) or ["Unknown author"]
    ol_id = row.get("ol_work") or None
    if ol_id and Work.objects.filter(ol_work=ol_id).exists():
        ol_id = None
    work = work_create(
        title=row["title"],
        author_name=authors[0],
        year=row.get("year"),
        source=Work.Source.CATALOGUE,
        ol_work=ol_id,
        is_curated=True,
        is_year_approximate=bool(row.get("year") is not None and abs(row["year"]) < 1000),
    )
    qid = row.get("wikidata") or None
    if qid and not Work.objects.filter(wikidata=qid).exists():
        work.wikidata = qid
        work.save(update_fields=["wikidata", "updated_at"])
    for position, name in enumerate(authors[1:], start=1):
        WorkAuthor.objects.get_or_create(
            work=work,
            author=author_get_or_create(name=name),
            defaults={"position": position},
        )
    return work


def import_more_books(
    *,
    rows: list[dict] | None = None,
    write: Callable[[str], None] | None = None,
    covers: bool = False,
) -> list[Work]:
    """Add the listed books, or fill in a book that is already stored."""
    say = write or (lambda _line: None)
    rows = MORE_BOOKS if rows is None else rows
    index = Index.load()
    saved = []
    added = 0
    for row in rows:
        work = _found(row, index)
        created = work is None
        if work is None:
            work = _create(row)
        else:
            _fill(work, row)
        _publish(work, row)
        index._remember(work)
        saved.append(work)
        added += int(created)
        say(f"{'Added' if created else 'Kept'} {row['title']}")
    say(f"Stored {len(saved)} books, {added} new.")
    if covers:
        call_command("fetch_covers")
    return saved
