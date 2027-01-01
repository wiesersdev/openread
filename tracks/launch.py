"""Store the public launch tracks, reusing books and movies already in the catalogue."""

from django.db import transaction

from catalogue.models import Expression, Movie, Work
from catalogue.services import movie_create, work_create
from tracks.launch_tracks import TRACKS
from tracks.models import Track, TrackStop


def _author_names(work: Work) -> list[str]:
    return [link.author.name for link in work.work_authors.select_related("author")]


def _authors_compatible(wanted: str, found: str) -> bool:
    wanted = wanted.strip()
    found = found.strip()
    if not wanted or wanted.casefold() in {"unknown", "unknown author"}:
        return True
    if wanted.casefold() == found.casefold():
        return True
    wanted_parts = wanted.replace(".", " ").split()
    found_parts = found.replace(".", " ").split()
    if not wanted_parts or not found_parts:
        return False
    if wanted_parts[-1].casefold() != found_parts[-1].casefold():
        return False
    return wanted_parts[0][0].casefold() == found_parts[0][0].casefold()


def find_work(*, title: str, author: str = "", slug: str = "") -> Work | None:
    if slug:
        found = Work.objects.filter(slug=slug).first()
        if found is not None:
            return found
    matches = list(
        Expression.objects.filter(title__iexact=title).select_related("work").order_by("-work__is_curated", "work_id")
    )
    if author:
        for expression in matches:
            if any(_authors_compatible(author, name) for name in _author_names(expression.work)):
                return expression.work
        return None
    return matches[0].work if matches else None


def find_movie(*, title: str, year: int | None = None) -> Movie | None:
    matches = Movie.objects.filter(title__iexact=title)
    if year:
        dated = matches.filter(year=year).first()
        if dated is not None:
            return dated
    return matches.order_by("year", "id").first()


def ensure_work(spec: dict) -> Work:
    work = find_work(title=spec["title"], author=spec.get("author") or "", slug=spec.get("slug") or "")
    if work is not None:
        if not work.is_curated:
            work.is_curated = True
            work.save(update_fields=["is_curated", "updated_at"])
        return work
    return work_create(
        title=spec["title"],
        author_name=spec.get("author") or "Unknown author",
        year=spec.get("year"),
        language="en",
        difficulty=spec.get("difficulty") or "",
        categories=list(spec.get("categories") or []),
        is_curated=True,
    )


def ensure_movie(spec: dict) -> Movie:
    movie = find_movie(title=spec["title"], year=spec.get("year"))
    if movie is not None:
        return movie
    return movie_create(
        title=spec["title"],
        director=spec.get("director") or "",
        year=spec.get("year"),
        wikidata=spec.get("wikidata"),
        poster_source=spec.get("poster") or "",
    )


def store_track(spec: dict, position: int) -> Track:
    track, _created = Track.objects.get_or_create(
        slug=spec["slug"],
        defaults={
            "title": spec["title"],
            "tagline": spec["tagline"],
            "description": spec["description"],
            "tags": spec["tags"],
            "position": position,
        },
    )
    track.title = spec["title"]
    track.tagline = spec["tagline"]
    track.description = spec["description"]
    track.tags = spec["tags"]
    track.source_label = spec.get("source_label") or ""
    track.source_url = spec.get("source_url") or ""
    track.owner = None
    track.retired_at = None
    track.position = position
    track.save()
    track.stops.all().delete()
    stops = []
    order = 1
    for book in spec.get("books") or []:
        stops.append(TrackStop(track=track, work=ensure_work(book), position=order, note=book.get("note") or ""))
        order += 1
    for movie in spec.get("movies") or []:
        stops.append(TrackStop(track=track, movie=ensure_movie(movie), position=order, note=movie.get("note") or ""))
        order += 1
    TrackStop.objects.bulk_create(stops)
    return track


@transaction.atomic
def store_launch_tracks() -> list[Track]:
    existing = {
        slug: position
        for slug, position in Track.objects.filter(slug__in=[spec["slug"] for spec in TRACKS]).values_list(
            "slug", "position"
        )
    }
    next_position = (
        Track.objects.filter(owner=None).order_by("-position").values_list("position", flat=True).first() or 0
    ) + 1
    saved = []
    for spec in TRACKS:
        position = existing.get(spec["slug"])
        if not position:
            position = next_position
            next_position += 1
        saved.append(store_track(spec, position))
    return saved


def launch_book_slugs() -> list[str]:
    slugs = []
    seen = set()
    for spec in TRACKS:
        for book in spec.get("books") or []:
            work = find_work(title=book["title"], author=book.get("author") or "", slug=book.get("slug") or "")
            if work is None or work.slug in seen:
                continue
            seen.add(work.slug)
            slugs.append(work.slug)
    return slugs
