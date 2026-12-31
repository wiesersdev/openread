from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render

from catalogue.selectors import (
    books_for_discover,
    for_languages,
    present_movie,
    present_works,
    search_movies,
    search_works,
    with_covers,
    with_editions,
    works_for_cards,
)
from common.context import search_scope, selected_tags
from common.http import partial_htmx
from common.languages import reading_languages
from tracks.selectors import mark_track_cards, matching_tracks, public_tracks, tracks_for_cards

FEATURED_TRACKS = ("french-revolution", "tour-de-france", "modern-art")
TRACK_PAGE = 25
BOOK_MATCHES = 24


def _shelf_books(request, limit: int = 12):
    languages = reading_languages(request)
    approachable = for_languages(works_for_cards(languages).filter(difficulty="approachable"), languages)
    works = list(with_editions(with_covers(approachable)).order_by("slug")[:limit])
    if len(works) < limit:
        seen = {work.pk for work in works}
        for work in books_for_discover(limit=limit + len(seen), languages=languages):
            if work.pk in seen:
                continue
            works.append(work)
            if len(works) == limit:
                break
    return present_works(works=works, languages=languages)


def home(request):
    if request.user.is_authenticated:
        return redirect("discover")
    catalogue = public_tracks()
    featured = list(tracks_for_cards(catalogue.filter(slug__in=FEATURED_TRACKS)))
    by_slug = {track.slug: track for track in featured}
    featured = [by_slug[slug] for slug in FEATURED_TRACKS if slug in by_slug]
    if not featured:
        featured = list(tracks_for_cards(catalogue)[:3])
    featured = mark_track_cards(user=request.user, tracks=featured)
    tags = []
    seen = set()
    track_count = 0
    for row in catalogue.values_list("tags", flat=True).iterator(chunk_size=500):
        track_count += 1
        for tag in row or []:
            key = tag.casefold()
            if key not in seen:
                seen.add(key)
                tags.append(tag)
    return render(
        request,
        "pages/home.html",
        {
            "tracks": featured,
            "books": _shelf_books(request),
            "track_count": track_count,
            "tag_count": len(seen),
            "tags": tags[:8],
        },
    )


def _tracks_matching(request):
    """Public tracks that have every chosen tag, and every word in the search."""
    return matching_tracks(tags=selected_tags(request), words=request.GET.get("q", "").split())


def _track_page(request, page: int):
    found = _tracks_matching(request)
    start = (page - 1) * TRACK_PAGE
    rows = list(tracks_for_cards(found)[start : start + TRACK_PAGE + 1])
    page_rows = mark_track_cards(user=request.user, tracks=rows[:TRACK_PAGE])
    return page_rows, len(rows) > TRACK_PAGE


def _matching_books(request):
    """Books for a Discover search. Tracks stay the first result."""
    query = request.GET.get("q", "").strip()
    if not query:
        return []
    languages = reading_languages(request)
    found = search_works(
        query=query,
        limit=BOOK_MATCHES,
        languages=languages,
        cards=True,
    )
    tags = selected_tags(request)
    if tags:
        on_tracks = set(matching_tracks(tags=tags, words=[]).values_list("stops__work_id", flat=True))
        found = [work for work in found if work.id in on_tracks]
    return present_works(works=found, languages=languages)


def _matching_movies(request):
    query = request.GET.get("q", "").strip()
    if not query:
        return []
    found = search_movies(query=query, limit=BOOK_MATCHES)
    tags = selected_tags(request)
    if tags:
        on_tracks = set(matching_tracks(tags=tags, words=[]).values_list("stops__movie_id", flat=True))
        found = [movie for movie in found if movie.id in on_tracks]
    return [present_movie(movie) for movie in found]


def suggest(request):
    """Search-bar suggestions: topics, tracks, books and movies."""
    from common.context import search_scope

    context = search_scope(request)
    current = request.headers.get("HX-Current-URL", "")
    context["on_discover"] = "/discover" in current or request.GET.get("from") == "discover"
    context["oob_search"] = False
    return render(request, "includes/search_topics.html", context)


def discover(request):
    query = request.GET.get("q", "").strip()
    try:
        page = max(1, int(request.GET.get("page", "1")))
    except ValueError:
        page = 1

    htmx = partial_htmx(request)
    target = request.headers.get("HX-Target", "")
    # Load more replaces itself, so a later page is only that page of cards.
    paging = htmx and page > 1
    # Typing swaps #results. A topic in the search menu swaps #discover-body.

    tracks, more_tracks = _track_page(request, page)
    books = []
    movies = []
    if not paging:
        books = _matching_books(request)
        movies = _matching_movies(request)

    if paging:
        return render(
            request,
            "discover/track_page.html",
            {
                "page": page,
                "next_page": page + 1,
                "more": more_tracks,
                "tracks": tracks,
            },
        )

    context = {
        "query": query,
        "page": page,
        "next_page": page + 1,
        "more": more_tracks,
        "tracks": tracks,
        "books": books,
        "movies": movies,
        "partial": htmx,
        "oob_search": htmx and target == "discover-body",
    }
    if context["oob_search"]:
        context.update(search_scope(request))
    if htmx and target == "discover-body":
        return render(request, "discover/discover.html#discover-body", context)
    if htmx:
        return render(request, "discover/discover.html#results", context)
    return render(request, "discover/discover.html", context)


def terms(request):
    return render(request, "pages/terms.html")


def privacy(request):
    return render(request, "pages/privacy.html")


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok", "environment": settings.ENVIRONMENT, "version": settings.IMAGE_TAG})


def not_found(request, exception):
    return render(request, "404.html", status=404)
