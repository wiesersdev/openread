from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render

from catalogue.models import Work
from catalogue.selectors import (
    books_for_discover,
    categories,
    count_search_works,
    for_languages,
    present_works,
    search_works,
    with_covers,
    with_editions,
    works_for_cards,
)
from common.languages import reading_languages
from tracks.selectors import matching_tracks, public_tag_counts, public_tracks, tracks_for_cards

FEATURED_TRACKS = ("french-revolution", "tour-de-france", "modern-art")
PAGE = 108
TRACK_PAGE = 12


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
    if request.htmx:
        return render(request, "pages/home_books.html", {"books": _shelf_books(request)})
    if request.user.is_authenticated:
        return redirect("discover")
    catalogue = public_tracks()
    featured = list(tracks_for_cards(catalogue.filter(slug__in=FEATURED_TRACKS)))
    by_slug = {track.slug: track for track in featured}
    featured = [by_slug[slug] for slug in FEATURED_TRACKS if slug in by_slug]
    if not featured:
        featured = list(tracks_for_cards(catalogue)[:3])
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
            "track_count": track_count,
            "tag_count": len(seen),
            "tags": tags[:8],
        },
    )


def _selected_tags(request) -> list[str]:
    """Tags the reader stacked, from ?tags=cycling,france and the older ?tag=."""
    found = []
    for part in request.GET.get("tags", "").split(","):
        part = part.strip()
        if part and part not in found:
            found.append(part)
    single = request.GET.get("tag", "").strip()
    if single and single not in found:
        found.append(single)
    return found


def _tracks_matching(request):
    """Public tracks that have every chosen tag, and every word in the search."""
    return matching_tracks(tags=_selected_tags(request), words=request.GET.get("q", "").split())


def _tag_chips(selected: list[str]):
    picked = []
    for tag in selected:
        rest = [item for item in selected if item != tag]
        picked.append({"name": tag, "tags": ",".join(rest)})
    shown = []
    extra = []
    for index, (name, count) in enumerate(public_tag_counts(selected)):
        chip = {"name": name, "count": count, "tags": ",".join([*selected, name])}
        (shown if index < 14 else extra).append(chip)
    return picked, shown, extra


def _track_page(request, page: int):
    found = _tracks_matching(request)
    start = (page - 1) * TRACK_PAGE
    rows = list(tracks_for_cards(found)[start : start + TRACK_PAGE + 1])
    return rows[:TRACK_PAGE], len(rows) > TRACK_PAGE


def _book_page(request, page: int):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    languages = reading_languages(request)
    start = (page - 1) * PAGE
    if query:
        found = search_works(
            query=query,
            category=category,
            limit=PAGE + 1,
            offset=start,
            languages=languages,
            covers=True,
            cards=True,
        )
    else:
        found = list(books_for_discover(category=category, limit=PAGE + 1, offset=start, languages=languages))
    more = len(found) > PAGE
    return present_works(works=found[:PAGE], languages=languages), more


def _track_count(request) -> int:
    return _tracks_matching(request).count()


def _book_count(request) -> int:
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    languages = reading_languages(request)
    if query:
        return count_search_works(query=query, category=category, languages=languages, covers=True)
    # The badge is the size of the whole discoverable catalogue. Counting it
    # walks every work, and a swap was doing that on every keystroke.
    key = f"book-count:{category}:{','.join(languages)}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    queryset = Work.objects.all()
    if category:
        queryset = queryset.filter(categories__contains=[category])
    total = with_editions(with_covers(for_languages(queryset, languages))).count()
    cache.set(key, total, 120)
    return total


def discover(request):
    view = request.GET.get("view", "tracks")
    if view not in {"tracks", "books"}:
        view = "tracks"
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    selected = _selected_tags(request)
    try:
        page = max(1, int(request.GET.get("page", "1")))
    except ValueError:
        page = 1

    htmx = bool(request.htmx)
    target = request.headers.get("HX-Target", "")
    # The next-page spinner has no id, so a later page is only that page of cards.
    paging = htmx and page > 1
    # Typing swaps #results. Tabs and topic chips swap the whole #discover-body.
    results_only = htmx and not paging and target != "discover-body"

    tracks = []
    books = []
    more_tracks = False
    more_books = False
    if htmx and view == "books":
        books, more_books = _book_page(request, page)
    elif htmx:
        tracks, more_tracks = _track_page(request, page)

    if paging:
        template = "discover/book_page.html" if view == "books" else "discover/track_page.html"
        return render(
            request,
            template,
            {
                "view": view,
                "page": page,
                "next_page": page + 1,
                "more": more_books if view == "books" else more_tracks,
                "tracks": tracks,
                "books": books,
            },
        )

    picked, shown_tags, extra_tags = ([], [], [])
    if not results_only and view != "books":
        picked, shown_tags, extra_tags = _tag_chips(selected)
    # A search swap only recounts the list on screen. The other tab keeps its badge.
    count_tracks = not results_only or view != "books"
    count_books = not results_only or view == "books"
    context = {
        "view": view,
        "query": query,
        "category": category,
        "tags_value": ",".join(selected),
        "picked_tags": picked,
        "shown_tags": shown_tags,
        "extra_tags": extra_tags,
        "page": page,
        "next_page": page + 1,
        "more": more_books if view == "books" else more_tracks,
        "more_tracks": more_tracks,
        "more_books": more_books,
        "track_next": 2,
        "book_next": 2,
        "tracks": tracks,
        "books": books,
        "categories": categories() if not results_only and view == "books" else [],
        "lazy": not htmx,
        "track_count": _track_count(request) if count_tracks else None,
        "book_count": _book_count(request) if count_books else None,
    }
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
