from django.db import transaction

from catalogue.models import Author, Expression, Movie, Work, WorkAuthor
from common.slugs import unique_slug


def author_get_or_create(*, name: str) -> Author:
    cleaned = name.strip()
    found = Author.objects.filter(name__iexact=cleaned).first()
    if found is not None:
        return found
    return Author.objects.create(name=cleaned, slug=unique_slug(Author, cleaned, max_length=200))


@transaction.atomic
def work_create(
    *,
    title: str,
    author_name: str,
    year: int | None = None,
    language: str = "en",
    difficulty: str = "",
    categories: list[str] | None = None,
    source: str = Work.Source.CATALOGUE,
    ol_work: str | None = None,
    url: str = "",
    is_curated: bool = False,
    is_year_approximate: bool = False,
) -> Work:
    """Add a work, its author and the original expression."""
    author = author_get_or_create(name=author_name)
    work = Work.objects.create(
        slug=unique_slug(Work, title, max_length=200),
        year=year,
        is_year_approximate=is_year_approximate,
        url=url,
        difficulty=difficulty or "",
        is_curated=is_curated,
        source=source,
        ol_work=ol_work or None,
        categories=categories or [],
    )
    WorkAuthor.objects.create(work=work, author=author, position=0)
    Expression.objects.create(
        work=work,
        language=language,
        title=title.strip(),
        is_original=True,
        year=year,
    )
    return work


@transaction.atomic
def expression_add(*, work: Work, language: str, title: str, year: int | None = None) -> Expression:
    expression, _created = Expression.objects.get_or_create(
        work=work,
        language=language,
        defaults={"title": title.strip(), "is_original": False, "year": year},
    )
    return expression


@transaction.atomic
def movie_create(
    *,
    title: str,
    director: str = "",
    year: int | None = None,
    overview: str = "",
    wikidata: str | None = None,
    poster_source: str = "",
) -> Movie:
    """Add a film, or return the one already stored for this Wikidata item."""
    if wikidata:
        found = Movie.objects.filter(wikidata=wikidata).first()
        if found is not None:
            return found
    return Movie.objects.create(
        slug=unique_slug(Movie, title, max_length=200),
        title=title.strip(),
        director=director.strip(),
        year=year,
        overview=overview.strip(),
        wikidata=wikidata or None,
        poster_source=poster_source,
    )
