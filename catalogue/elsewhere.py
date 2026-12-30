"""Books Open Library has that OpenRead does not, so a search can offer them."""

import re

from catalogue.clients.openlibrary import BASE, Unavailable, get_json
from catalogue.models import Edition, Expression, Work
from catalogue.services import work_create

COVERS = "https://covers.openlibrary.org/b/id"
COVERS_OLID = "https://covers.openlibrary.org/b/olid"
COVERS_ISBN = "https://covers.openlibrary.org/b/isbn"
OL_WORK = re.compile(r"OL\d+W")
OL_EDITION = re.compile(r"OL\d+M")
ISBN = re.compile(r"\d{9}[\dXx]|\d{13}")
SKIP_SUBJECT = re.compile(r":|^reading level\b", re.IGNORECASE)


def _first_sentence(doc: dict) -> str:
    sentences = doc.get("first_sentence") or []
    if not sentences:
        return ""
    first = sentences[0]
    if isinstance(first, dict):
        first = first.get("value") or ""
    return str(first).strip()[:240]


def _subjects(doc: dict) -> str:
    found = []
    for subject in doc.get("subject") or []:
        label = str(subject).strip()
        if not label or SKIP_SUBJECT.search(label) or label in found:
            continue
        if "," in label and re.search(r"\d{4}", label):
            continue
        found.append(label)
        if len(found) == 3:
            break
    return " · ".join(found)


def _isbn(doc: dict) -> str:
    for value in doc.get("isbn") or []:
        digits = re.sub(r"[^0-9Xx]", "", str(value))
        if ISBN.fullmatch(digits):
            return digits
    return ""


def _cover(doc: dict) -> tuple[str, int | None, str]:
    cover = doc.get("cover_i")
    if isinstance(cover, int) and cover > 0:
        return f"{COVERS}/{cover}-M.jpg", cover, f"{COVERS}/{cover}-L.jpg"
    edition = str(doc.get("cover_edition_key") or "").strip()
    if OL_EDITION.fullmatch(edition):
        return (
            f"{COVERS_OLID}/{edition}-M.jpg?default=false",
            None,
            f"{COVERS_OLID}/{edition}-L.jpg",
        )
    isbn = _isbn(doc)
    if isbn:
        return f"{COVERS_ISBN}/{isbn}-M.jpg?default=false", None, f"{COVERS_ISBN}/{isbn}-L.jpg"
    return "", None, ""


def search_elsewhere(query: str) -> list[dict] | None:
    """Works for this search that are not stored yet. None when Open Library doesn't answer."""
    query = query.strip()
    if len(query) < 3:
        return []
    try:
        payload = get_json(
            f"{BASE}/search.json",
            {
                "q": query,
                "limit": 8,
                "fields": (
                    "key,title,subtitle,author_name,first_publish_year,cover_i,"
                    "cover_edition_key,edition_count,first_sentence,subject,isbn"
                ),
            },
            timeout=8,
        )
    except Unavailable:
        return None
    rows = []
    for doc in payload.get("docs") or []:
        ol = str(doc.get("key") or "").rsplit("/", 1)[-1]
        title = str(doc.get("title") or "").strip()
        if not OL_WORK.fullmatch(ol) or not title:
            continue
        authors = doc.get("author_name") or []
        year = doc.get("first_publish_year")
        editions = doc.get("edition_count")
        cover, cover_id, cover_source = _cover(doc)
        subtitle = str(doc.get("subtitle") or "").strip()
        rows.append(
            {
                "ol": ol,
                "title": title[:500],
                "subtitle": subtitle[:300],
                "author": (str(authors[0]).strip() if authors else "")[:300],
                "year": year if isinstance(year, int) else None,
                "cover": cover,
                "cover_id": cover_id,
                "cover_source": cover_source,
                "editions": editions if isinstance(editions, int) else 0,
                "blurb": _first_sentence(doc) or _subjects(doc),
            }
        )
    if not rows:
        return []
    ids = [row["ol"] for row in rows]
    stored = set(Work.objects.filter(ol_work__in=ids).values_list("ol_work", flat=True))
    for extras in Work.objects.filter(other_ol_works__overlap=ids).values_list("other_ol_works", flat=True):
        stored.update(extras or [])
    held = set()
    titles = [row["title"] for row in rows]
    expressions = Expression.objects.filter(title__in=titles).prefetch_related("work__work_authors__author")
    for expression in expressions:
        author = next((link.author.name for link in expression.work.work_authors.all()), "")
        held.add((expression.title.casefold(), author.casefold()))
    found = [
        row
        for row in rows
        if row["ol"] not in stored and (row["title"].casefold(), row["author"].casefold()) not in held
    ]
    return found


def adopt(
    *,
    ol: str,
    title: str,
    author: str,
    year: int | None,
    cover_id: int | None,
    cover_source: str = "",
) -> Work:
    """The work for this Open Library id, creating it the first time a reader asks."""
    if not OL_WORK.fullmatch(ol):
        raise ValueError(ol)
    found = Work.objects.filter(ol_work=ol).first() or Work.objects.filter(other_ol_works__contains=[ol]).first()
    if found is not None:
        return found
    work = work_create(
        title=title.strip() or "Untitled",
        author_name=author.strip() or "Unknown author",
        year=year,
        source=Work.Source.OPENLIBRARY,
        ol_work=ol,
    )
    source = cover_source.strip()
    if not source and cover_id:
        source = f"{COVERS}/{cover_id}-L.jpg"
    original = work.expressions.filter(is_original=True).first() or work.expressions.first()
    if original is not None and (source.startswith("https://covers.openlibrary.org/") or year):
        Edition.objects.create(
            expression=original,
            cover_source=source if source.startswith("https://covers.openlibrary.org/") else "",
            year=year,
        )
    return work
