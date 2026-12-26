"""Read the catalogue. Presentation for templates lives here, not in the models."""

import re
from dataclasses import dataclass

from django.core.cache import cache
from django.db import connection
from django.db.models import Exists, OuterRef, Prefetch, Q

from catalogue.models import Author, Edition, Expression, Movie, Work, WorkAuthor
from common.languages import language_name
from common.slugs import escape_like


@dataclass(frozen=True)
class EditionView:
    publisher: str
    year: int | None
    isbn: str


@dataclass(frozen=True)
class ExpressionView:
    language: str
    language_name: str
    title: str
    original: bool
    year: int | None
    editions: tuple[EditionView, ...]


@dataclass(frozen=True)
class BookCard:
    work: Work
    slug: str
    title: str
    authors: str
    author_links: tuple[tuple[str, str], ...]
    year: int | None
    approximate: bool
    cover: str | None
    language: str | None
    language_name: str
    categories: tuple[str, ...]
    difficulty: str
    curated: bool
    url: str
    expressions: tuple[ExpressionView, ...]
    kind: str = "book"


@dataclass(frozen=True)
class MovieCard:
    movie: Movie
    slug: str
    title: str
    authors: str
    year: int | None
    cover: str | None
    overview: str
    approximate: bool = False
    kind: str = "movie"


def present_movie(movie: Movie) -> MovieCard:
    return MovieCard(
        movie=movie,
        slug=movie.slug,
        title=movie.title,
        authors=movie.director or "Unknown director",
        year=movie.year,
        cover=movie.cover_url or None,
        overview=movie.overview,
    )


def movies_for_cards():
    return Movie.objects.all()


def search_movies(*, query: str, limit: int = 24, covers: bool = False) -> list[Movie]:
    query = query.strip()
    if not query:
        return []
    found = Movie.objects.filter(Q(title__icontains=query) | Q(director__icontains=query)).order_by("title", "year")
    if covers:
        found = found.filter(Q(poster__gt="") | Q(poster_source__gt=""))
    return list(found[:limit])


def _author_prefetch():
    authors = WorkAuthor.objects.select_related("author").prefetch_related("author__names").order_by("position")
    return Prefetch("work_authors", queryset=authors)


def works_queryset():
    return Work.objects.prefetch_related(
        _author_prefetch(),
        Prefetch(
            "expressions", queryset=Expression.objects.prefetch_related("editions").order_by("-is_original", "language")
        ),
    )


def works_for_cards(languages: list[str] | None = None):
    """Cover, title and authors. The rest of the Open Library edition rows stay out.

    A production work can have a title in dozens of languages. A card only needs
    the reader's languages and the original.
    """
    covers = Edition.objects.filter(Q(cover__gt="") | Q(cover_source__gt=""))
    expressions = Expression.objects.prefetch_related(Prefetch("editions", queryset=covers)).order_by(
        "-is_original", "language"
    )
    if languages:
        expressions = expressions.filter(Q(language__in=languages) | Q(is_original=True))
    return Work.objects.prefetch_related(_author_prefetch(), Prefetch("expressions", queryset=expressions))


def _author_label(author: Author, languages: list[str]) -> str:
    by_language = {row.language: row.name for row in author.names.all()}
    for language in languages:
        if language in by_language:
            return by_language[language]
    return author.name


def _cover(work: Work) -> str | None:
    source = ""
    for expression in work.expressions.all():
        for edition in expression.editions.all():
            if edition.cover:
                return edition.cover.url
            if edition.cover_source and not source:
                source = edition.cover_source
    return source or None


def _title(work: Work, languages: list[str]) -> tuple[str, str | None]:
    expressions = list(work.expressions.all())
    by_language = {row.language: row for row in expressions if row.title}
    for language in languages:
        row = by_language.get(language)
        if row is not None:
            return row.title, row.language
    original = next((row for row in expressions if row.is_original and row.title), None)
    if original is not None:
        return original.title, original.language
    titled = next((row for row in expressions if row.title), None)
    if titled is not None:
        return titled.title, titled.language
    return work.slug, None


def present_work(work: Work, *, languages: list[str]) -> BookCard:
    title, language = _title(work, languages)
    links = tuple((row.author.slug, _author_label(row.author, languages)) for row in work.work_authors.all())
    expressions = []
    for row in work.expressions.all():
        editions = tuple(
            EditionView(publisher=edition.publisher, year=edition.year, isbn=edition.isbn or "")
            for edition in row.editions.all()
            if edition.isbn or edition.publisher or edition.year or edition.ol_edition
        )
        expressions.append(
            ExpressionView(
                language=row.language,
                language_name=language_name(row.language),
                title=row.title,
                original=row.is_original,
                year=row.year,
                editions=editions,
            )
        )
    return BookCard(
        work=work,
        slug=work.slug,
        title=title,
        authors=", ".join(name for _slug, name in links) or "Unknown author",
        author_links=links,
        year=work.year,
        approximate=work.is_year_approximate,
        cover=_cover(work),
        language=language,
        language_name=language_name(language) if language else "",
        categories=tuple(work.categories),
        difficulty=work.get_difficulty_display() or "",
        curated=work.is_curated,
        url=work.url,
        expressions=tuple(expressions),
    )


def present_works(*, works, languages: list[str]) -> list[BookCard]:
    return [present_work(work, languages=languages) for work in works]


def for_languages(queryset, languages: list[str] | None):
    """Works that have a title in one of these languages. None leaves the list unfiltered."""
    if not languages:
        return queryset
    # Exists keeps one row per work, so a later LIMIT can stop instead of
    # distinct-ing a join of every expression first.
    titled = Expression.objects.filter(work_id=OuterRef("pk"), language__in=languages)
    return queryset.filter(Exists(titled))


def with_covers(queryset):
    """Works that have a picture: a file we keep, or a source URL."""
    covers = Edition.objects.filter(expression__work_id=OuterRef("pk")).filter(Q(cover__gt="") | Q(cover_source__gt=""))
    return queryset.filter(Exists(covers))


def with_editions(queryset):
    """Works with a publication. A row that only holds the cover does not count."""
    editions = Edition.objects.filter(expression__work_id=OuterRef("pk")).filter(
        Q(isbn__gt="") | Q(publisher__gt="") | Q(ol_edition__gt="") | Q(year__isnull=False)
    )
    return queryset.filter(Exists(editions))


def search_tsquery(query: str) -> str:
    """Prefix query for the built-in simple text search. No extension required.

    ILIKE '%word%' scans every title once the catalogue is large. Azure
    Database for PostgreSQL will not let the app install pg_trgm, so the
    index is to_tsvector, which ships with Postgres.
    """
    terms = []
    for word in query.split():
        terms.extend(f"{piece}:*" for piece in re.findall(r"\w+", word, flags=re.UNICODE))
    return " & ".join(terms)


_FOUND = """
    WITH found AS (
        SELECT expression.work_id, expression.title AS words
        FROM expressions expression
        WHERE to_tsvector('simple', expression.title) @@ to_tsquery('simple', %(tsq)s)
        UNION ALL
        SELECT link.work_id, author.name
        FROM authors author
        JOIN work_authors link ON link.author_id = author.id
        WHERE to_tsvector('simple', author.name) @@ to_tsquery('simple', %(tsq)s)
        UNION ALL
        SELECT link.work_id, translated.name
        FROM author_names translated
        JOIN work_authors link ON link.author_id = translated.author_id
        WHERE to_tsvector('simple', translated.name) @@ to_tsquery('simple', %(tsq)s)
    )
"""


def _search_clauses(*, category: str, languages: list[str] | None, covers: bool) -> tuple[str, dict]:
    clauses = ""
    params: dict = {}
    if category:
        clauses += " AND work_id IN (SELECT id FROM works WHERE %(category)s = ANY(categories))"
        params["category"] = category
    if languages:
        clauses += """
            AND work_id IN (
                SELECT expression.work_id FROM expressions expression WHERE expression.language = ANY(%(languages)s)
            )
        """
        params["languages"] = languages
    if covers:
        clauses += """
            AND work_id IN (
                SELECT expression.work_id
                FROM expressions expression
                JOIN editions edition ON edition.expression_id = expression.id
                WHERE edition.cover <> '' OR edition.cover_source <> ''
            )
            AND work_id IN (
                SELECT expression.work_id
                FROM expressions expression
                JOIN editions edition ON edition.expression_id = expression.id
                WHERE edition.isbn <> ''
                   OR edition.publisher <> ''
                   OR edition.ol_edition <> ''
                   OR edition.year IS NOT NULL
            )
        """
    return clauses, params


def _prepare_search(query: str, *, category: str, languages: list[str] | None, covers: bool):
    words = query.strip()
    tsq = search_tsquery(words)
    if not words or not tsq:
        return None
    clauses, params = _search_clauses(category=category, languages=languages, covers=covers)
    params["tsq"] = tsq
    params["start"] = f"{escape_like(words)}%"
    return clauses, params


def count_search_works(
    *,
    query: str,
    category: str = "",
    languages: list[str] | None = None,
    covers: bool = False,
) -> int:
    """How many works match, without loading them."""
    prepared = _prepare_search(query, category=category, languages=languages, covers=covers)
    if prepared is None:
        return 0
    clauses, params = prepared
    sql = f"""
        {_FOUND}
        SELECT count(*) FROM (
            SELECT work_id
            FROM found
            WHERE TRUE
            {clauses}
            GROUP BY work_id
        ) matched
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        row = cursor.fetchone()
    return int(row[0]) if row else 0


def search_works(
    *,
    query: str,
    category: str = "",
    limit: int | None = 24,
    offset: int = 0,
    languages: list[str] | None = None,
    covers: bool = False,
    cards: bool = False,
):
    """Title or author, in any language. A match at the start ranks first."""
    prepared = _prepare_search(query, category=category, languages=languages, covers=covers)
    if prepared is None:
        return works_queryset().none()
    clauses, params = prepared
    limit_sql = ""
    if limit is not None:
        params["limit"] = limit
        params["offset"] = offset
        limit_sql = "LIMIT %(limit)s OFFSET %(offset)s"
    sql = f"""
        {_FOUND}
        SELECT work_id
        FROM found
        WHERE TRUE
        {clauses}
        GROUP BY work_id
        ORDER BY max(CASE WHEN words ILIKE %(start)s ESCAPE '\\' THEN 2 ELSE 1 END) DESC, work_id
        {limit_sql}
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        ids = [row[0] for row in cursor.fetchall()]
    if not ids:
        return []
    base = works_for_cards(languages) if cards else works_queryset()
    found = {work.id: work for work in base.filter(id__in=ids)}
    return [found[work_id] for work_id in ids if work_id in found]


def categories() -> list[str]:
    cached = cache.get("catalogue.categories")
    if cached is not None:
        return cached
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT DISTINCT category
            FROM works
            CROSS JOIN LATERAL unnest(categories) AS category
            ORDER BY category
            """
        )
        found = [row[0] for row in cursor.fetchall()]
    cache.set("catalogue.categories", found, 300)
    return found


def books_for_discover(*, category: str = "", limit: int = 24, offset: int = 0, languages: list[str] | None = None):
    queryset = works_for_cards(languages).order_by("-is_curated", "slug")
    if category:
        queryset = queryset.filter(categories__contains=[category])
    queryset = with_editions(with_covers(for_languages(queryset, languages)))
    return queryset[offset : offset + limit]


def author_books(*, author: Author, languages: list[str] | None = None):
    found = for_languages(works_for_cards(languages).filter(authors=author), languages)
    return with_editions(with_covers(found)).order_by("year", "slug")


def edition_by_isbn(isbn: str) -> Edition | None:
    return Edition.objects.select_related("expression__work").filter(isbn=isbn).first()
