from urllib.parse import urlencode

from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_POST

from bookshelf.logs import log_context
from bookshelf.models import OwnedWork, Reading, Watch
from catalogue.elsewhere import adopt, search_elsewhere
from catalogue.films import adopt_film, search_films
from catalogue.models import Author, Movie
from catalogue.selectors import (
    author_books,
    books_for_discover,
    present_movie,
    present_work,
    present_works,
    works_queryset,
)
from common.http import login_required
from common.languages import reading_languages
from tracks.models import Track
from tracks.selectors import tracks_for_cards


def _book_context(request, work, *, track_cards: bool = True):
    languages = reading_languages(request)
    card = present_work(work, languages=languages)
    reading = None
    owned = False
    if request.user.is_authenticated:
        reading = Reading.objects.filter(user=request.user, work=work).first()
        owned = OwnedWork.objects.filter(user=request.user, work=work).exists()
    on_tracks = (
        Track.objects.filter(stops__work=work, retired_at__isnull=True)
        .filter(Q(owner__isnull=True) | Q(is_public=True))
        .distinct()
        .order_by("position", "title")
    )
    if track_cards:
        on_tracks = tracks_for_cards(on_tracks)
    return {
        "book": card,
        "reading": reading,
        "owned": owned,
        "tracks": on_tracks,
        "statuses": Reading.Status,
        "span": _edition_span(card),
    }


def _edition_span(card) -> str:
    years = [edition.year for expression in card.expressions for edition in expression.editions if edition.year]
    if not years:
        return ""
    oldest, newest = min(years), max(years)
    if oldest == newest:
        return str(oldest)
    return f"{oldest} to {newest}"


LANGUAGE_SUMMARY = 3
EDITION_PREVIEW = 6


def _language_row(expression) -> dict:
    editions = sorted(
        expression.editions,
        key=lambda edition: (-(edition.year or 0), edition.publisher or "", edition.isbn or ""),
    )
    named = expression.language_name.lower() != expression.language.lower()
    return {
        "language": expression.language,
        "language_name": expression.language_name,
        "label": expression.language_name if named else (expression.title or expression.language_name),
        "named": named,
        "title": expression.title,
        "original": expression.original,
        "year": expression.year,
        "edition_count": len(editions),
        "edition_label": f"{len(editions):,}",
        "editions": editions[:EDITION_PREVIEW],
    }


def _language_summary(languages: list[dict]) -> str:
    bits = []
    for row in languages[:LANGUAGE_SUMMARY]:
        bit = row["label"]
        if row["original"]:
            bit = f"{bit} · Original"
        bits.append(bit)
    extra = len(languages) - len(bits)
    text = ", ".join(bits)
    if extra == 1:
        return f"{text}, and 1 more"
    if extra > 1:
        return f"{text}, and {extra} more"
    return text


def book(request, slug: str):
    work = get_object_or_404(works_queryset(), slug=slug)
    readers = (
        Reading.objects.filter(work=work, status__in=[Reading.Status.READING, Reading.Status.FINISHED])
        .select_related("user")
        .order_by("status", "user__name")
    )
    context = _book_context(request, work)
    languages = [
        _language_row(expression)
        for expression in sorted(
            context["book"].expressions,
            key=lambda expression: (
                not expression.original,
                -len(expression.editions),
                expression.language_name.lower() == expression.language.lower(),
                expression.language_name,
            ),
        )
    ]
    context["languages"] = languages
    context["language_summary"] = _language_summary(languages)
    context["edition_total"] = sum(row["edition_count"] for row in languages)
    context["edition_label"] = f"{context['edition_total']:,}"
    context["readers"] = readers
    context.update(log_context(user=request.user, work=work))
    return render(request, "catalogue/book.html", context)


def _suggestions(request, work, card):
    """Other books by the same authors, then other books in the same category."""
    languages = reading_languages(request)
    seen = {work.id}
    found = []
    for person in work.authors.all():
        for item in author_books(author=person, languages=languages):
            if item.id in seen:
                continue
            seen.add(item.id)
            found.append(item)
    more = present_works(works=found, languages=languages)
    category = work.categories[0] if work.categories else ""
    similar = []
    if category:
        same = books_for_discover(category=category, limit=24, languages=languages)
        picked = [item for item in same if item.id not in seen][:12]
        similar = present_works(works=picked, languages=languages)
    original = next(
        (
            expression.title
            for expression in card.expressions
            if expression.original and expression.title and expression.title != card.title
        ),
        "",
    )
    return more, similar, category.title() if category else "", original


def quick(request, slug: str):
    work = get_object_or_404(works_queryset(), slug=slug)
    context = _book_context(request, work, track_cards=False)
    more, similar, category, original = _suggestions(request, work, context["book"])
    context["more_by_author"] = more
    context["similar"] = similar
    context["category_label"] = category
    context["original_title"] = original
    return render(request, "catalogue/quick.html", context)


def _from_dialog(request) -> bool:
    return request.headers.get("HX-Target") == "book-dialog-body"


def _saved_notice(request, added, *, watch: bool = False) -> str:
    return render_to_string("includes/saved_flash.html", {"added": added, "watch": watch}, request=request)


def _elsewhere_context(request, query: str):
    works = search_elsewhere(query)
    params = {"q": query}
    tags = request.GET.get("tags", "").strip() or request.POST.get("tags", "").strip()
    if tags:
        params["tags"] = tags
    found = [] if works is None else works
    for work in found:
        preview = {"q": query, "ol": work["ol"]}
        if tags:
            preview["tags"] = tags
        work["preview"] = f"{reverse('catalogue:open_library_preview')}?{urlencode(preview)}"
    return {
        "query": query,
        "works": found,
        "unavailable": works is None,
        "next": f"{reverse('discover')}?{urlencode(params)}",
    }


def open_library(request):
    query = request.GET.get("q", "").strip()
    return render(request, "catalogue/open_library.html", _elsewhere_context(request, query))


def open_library_preview(request):
    query = request.GET.get("q", "").strip()
    ol = request.GET.get("ol", "").strip()
    works = search_elsewhere(query)
    work = next((row for row in works or [] if row["ol"] == ol), None)
    if work is None:
        raise Http404("No Open Library work with that id.")
    params = {"q": query}
    tags = request.GET.get("tags", "").strip()
    if tags:
        params["tags"] = tags
    return render(
        request,
        "catalogue/open_library_quick.html",
        {
            "query": query,
            "work": work,
            "next": f"{reverse('discover')}?{urlencode(params)}",
        },
    )


def _book_quick_html(request, work) -> str:
    card_work = get_object_or_404(works_queryset(), pk=work.pk)
    context = _book_context(request, card_work, track_cards=False)
    more, similar, category, original = _suggestions(request, card_work, context["book"])
    context["more_by_author"] = more
    context["similar"] = similar
    context["category_label"] = category
    context["original_title"] = original
    return render_to_string("catalogue/quick.html", context, request=request)


@require_POST
@login_required
def open_library_add(request):
    ol = request.POST.get("ol", "")
    title = request.POST.get("title", "")[:500]
    author = request.POST.get("author", "")[:300]
    year_raw = request.POST.get("year", "")
    year = int(year_raw) if year_raw.isdigit() and 0 < int(year_raw) < 3000 else None
    cover_raw = request.POST.get("cover", "")
    cover_id = int(cover_raw) if cover_raw.isdigit() else None
    cover_source = request.POST.get("cover_source", "")[:500]
    try:
        work = adopt(ol=ol, title=title, author=author, year=year, cover_id=cover_id, cover_source=cover_source)
    except ValueError as error:
        raise Http404("No Open Library work with that id.") from error
    original = work.expressions.filter(is_original=True).first()
    added = {"title": original.title if original else title, "url": work.get_absolute_url()}
    query = request.POST.get("q", "").strip()
    listing = render_to_string("catalogue/open_library.html", _elsewhere_context(request, query), request=request)
    notice = _saved_notice(request, added)
    if _from_dialog(request):
        html = _book_quick_html(request, work)
        html += notice
        html += f'<div id="open-library-results" hx-swap-oob="innerHTML">{listing}</div>'
        return HttpResponse(html)
    return HttpResponse(notice + listing)


def _movie_context(request, movie):
    watch = None
    if request.user.is_authenticated:
        watch = Watch.objects.filter(user=request.user, movie=movie).first()
    on_tracks = (
        Track.objects.filter(stops__movie=movie, retired_at__isnull=True)
        .filter(Q(owner__isnull=True) | Q(is_public=True))
        .distinct()
        .order_by("position", "title")
    )
    return {
        "movie": present_movie(movie),
        "watch": watch,
        "tracks": tracks_for_cards(on_tracks),
        "statuses": Watch.Status,
    }


def movie(request, slug: str):
    found = Movie.objects.filter(slug=slug).first()
    if found is None:
        raise Http404("No movie with that name.")
    watchers = (
        Watch.objects.filter(movie=found, status__in=[Watch.Status.WATCHING, Watch.Status.WATCHED])
        .select_related("user")
        .order_by("status", "user__name")
    )
    context = _movie_context(request, found)
    context["watchers"] = watchers
    context.update(log_context(user=request.user, movie=found))
    return render(request, "catalogue/movie.html", context)


def movie_quick(request, slug: str):
    found = Movie.objects.filter(slug=slug).first()
    if found is None:
        raise Http404("No movie with that name.")
    return render(request, "catalogue/movie_quick.html", _movie_context(request, found))


def _film_context(request, query: str):
    films = search_films(query)
    params = {"q": query}
    tags = request.GET.get("tags", "").strip() or request.POST.get("tags", "").strip()
    if tags:
        params["tags"] = tags
    found = [] if films is None else films
    for film in found:
        preview = {"q": query, "wikidata": film["wikidata"]}
        if tags:
            preview["tags"] = tags
        film["preview"] = f"{reverse('catalogue:films_preview')}?{urlencode(preview)}"
    return {
        "query": query,
        "films": found,
        "unavailable": films is None,
        "next": f"{reverse('discover')}?{urlencode(params)}",
    }


def films(request):
    query = request.GET.get("q", "").strip()
    return render(request, "catalogue/films.html", _film_context(request, query))


def films_preview(request):
    query = request.GET.get("q", "").strip()
    wikidata = request.GET.get("wikidata", "").strip()
    films = search_films(query)
    film = next((row for row in films or [] if row["wikidata"] == wikidata), None)
    if film is None:
        raise Http404("No Wikidata film with that id.")
    params = {"q": query}
    tags = request.GET.get("tags", "").strip()
    if tags:
        params["tags"] = tags
    return render(
        request,
        "catalogue/films_quick.html",
        {
            "query": query,
            "film": film,
            "next": f"{reverse('discover')}?{urlencode(params)}",
        },
    )


@require_POST
@login_required
def films_add(request):
    wikidata = request.POST.get("wikidata", "")
    title = request.POST.get("title", "")[:500]
    director = request.POST.get("director", "")[:300]
    year_raw = request.POST.get("year", "")
    year = int(year_raw) if year_raw.lstrip("-").isdigit() else None
    poster = request.POST.get("poster", "")[:1000]
    overview = request.POST.get("overview", "")[:500]
    try:
        found = adopt_film(
            wikidata=wikidata,
            title=title,
            director=director,
            year=year,
            poster=poster,
            overview=overview,
        )
    except ValueError as error:
        raise Http404("No Wikidata film with that id.") from error
    added = {"title": found.title, "url": found.get_absolute_url()}
    query = request.POST.get("q", "").strip()
    listing = render_to_string("catalogue/films.html", _film_context(request, query), request=request)
    notice = _saved_notice(request, added, watch=True)
    if _from_dialog(request):
        html = render_to_string("catalogue/movie_quick.html", _movie_context(request, found), request=request)
        html += notice
        html += f'<div id="film-results" hx-swap-oob="innerHTML">{listing}</div>'
        return HttpResponse(html)
    return HttpResponse(notice + listing)


def author(request, slug: str):
    person = Author.objects.filter(slug=slug).first()
    if person is None:
        raise Http404("No author with that name.")
    languages = reading_languages(request)
    works = author_books(author=person, languages=languages)
    return render(
        request,
        "catalogue/author.html",
        {
            "author": person,
            "books": present_works(works=works, languages=languages),
        },
    )
