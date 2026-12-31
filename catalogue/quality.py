"""Catalogue quality: counts and the books and movies that are missing important data."""

from django.db.models import Exists, OuterRef, Prefetch, Q, QuerySet

from catalogue.models import Author, Edition, Expression, Movie, Work
from catalogue.selectors import _author_prefetch

PAGE_SIZE = 50

BOOK_ISSUES = {
    "no-cover": "Books without a cover",
    "no-edition": "Books without an edition",
    "no-author": "Books without an author",
    "no-title": "Books without a title",
    "no-year": "Books without a year",
    "no-id": "Books without an Open Library or Wikidata id",
}

MOVIE_ISSUES = {
    "no-poster": "Movies without a poster",
    "no-director": "Movies without a director",
    "no-year": "Movies without a year",
    "no-overview": "Movies without an overview",
    "no-id": "Movies without a Wikidata id",
}


def _has_cover():
    return Edition.objects.filter(expression__work_id=OuterRef("pk")).filter(Q(cover__gt="") | Q(cover_source__gt=""))


def _has_edition():
    return Edition.objects.filter(expression__work_id=OuterRef("pk"))


def _has_title():
    return Expression.objects.filter(work_id=OuterRef("pk")).exclude(title="")


def books_queryset() -> QuerySet[Work]:
    return Work.objects.prefetch_related(
        _author_prefetch(),
        Prefetch(
            "expressions",
            queryset=Expression.objects.prefetch_related("editions").order_by("-is_original", "language"),
        ),
    ).order_by("slug")


def movies_queryset() -> QuerySet[Movie]:
    return Movie.objects.order_by("title", "year")


def books_for_issue(issue: str) -> QuerySet[Work]:
    books = books_queryset()
    if issue == "no-cover":
        return books.exclude(Exists(_has_cover()))
    if issue == "no-edition":
        return books.exclude(Exists(_has_edition()))
    if issue == "no-author":
        return books.filter(work_authors__isnull=True)
    if issue == "no-title":
        return books.exclude(Exists(_has_title()))
    if issue == "no-year":
        return books.filter(year__isnull=True)
    if issue == "no-id":
        return books.filter(Q(ol_work__isnull=True) | Q(ol_work="")).filter(Q(wikidata__isnull=True) | Q(wikidata=""))
    raise KeyError(issue)


def movies_for_issue(issue: str) -> QuerySet[Movie]:
    movies = movies_queryset()
    if issue == "no-poster":
        return movies.filter(poster="").filter(poster_source="")
    if issue == "no-director":
        return movies.filter(director="")
    if issue == "no-year":
        return movies.filter(year__isnull=True)
    if issue == "no-overview":
        return movies.filter(overview="")
    if issue == "no-id":
        return movies.filter(Q(wikidata__isnull=True) | Q(wikidata=""))
    raise KeyError(issue)


def search_books(queryset: QuerySet[Work], query: str) -> QuerySet[Work]:
    query = query.strip()
    if not query:
        return queryset
    return queryset.filter(
        Q(slug__icontains=query)
        | Q(expressions__title__icontains=query)
        | Q(work_authors__author__name__icontains=query)
        | Q(ol_work__icontains=query)
        | Q(wikidata__icontains=query)
    ).distinct()


def search_movies(queryset: QuerySet[Movie], query: str) -> QuerySet[Movie]:
    query = query.strip()
    if not query:
        return queryset
    return queryset.filter(
        Q(title__icontains=query)
        | Q(director__icontains=query)
        | Q(slug__icontains=query)
        | Q(wikidata__icontains=query)
    )


def book_title(work: Work) -> str:
    expressions = list(work.expressions.all())
    original = next((row for row in expressions if row.is_original and row.title), None)
    if original is not None:
        return original.title
    titled = next((row for row in expressions if row.title), None)
    return titled.title if titled is not None else work.slug


def book_authors(work: Work) -> str:
    names = [link.author.name for link in work.work_authors.all()]
    return ", ".join(names)


def book_has_cover(work: Work) -> bool:
    for expression in work.expressions.all():
        for edition in expression.editions.all():
            if edition.cover or edition.cover_source:
                return True
    return False


def book_has_edition(work: Work) -> bool:
    return any(expression.editions.all() for expression in work.expressions.all())


def book_flags(work: Work) -> list[str]:
    flags = []
    if not book_has_cover(work):
        flags.append("No cover")
    if not book_has_edition(work):
        flags.append("No edition")
    if not list(work.work_authors.all()):
        flags.append("No author")
    if not any(expression.title for expression in work.expressions.all()):
        flags.append("No title")
    if work.year is None:
        flags.append("No year")
    if not work.ol_work and not work.wikidata:
        flags.append("No id")
    return flags


def movie_flags(movie: Movie) -> list[str]:
    flags = []
    if not movie.poster and not movie.poster_source:
        flags.append("No poster")
    if not movie.director:
        flags.append("No director")
    if movie.year is None:
        flags.append("No year")
    if not movie.overview:
        flags.append("No overview")
    if not movie.wikidata:
        flags.append("No id")
    return flags


def catalogue_stats() -> dict:
    books = Work.objects.all()
    movies = Movie.objects.all()
    return {
        "books": books.count(),
        "movies": movies.count(),
        "authors": Author.objects.count(),
        "books_with_cover": books.filter(Exists(_has_cover())).count(),
        "movies_with_poster": movies.exclude(poster="", poster_source="").count(),
        "book_issues": [
            {"key": key, "label": label, "count": books_for_issue(key).count(), "kind": "book"}
            for key, label in BOOK_ISSUES.items()
        ],
        "movie_issues": [
            {"key": key, "label": label, "count": movies_for_issue(key).count(), "kind": "movie"}
            for key, label in MOVIE_ISSUES.items()
        ],
    }
