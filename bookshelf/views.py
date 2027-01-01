from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from bookshelf.forms import OwnedForm, StatusForm, WatchForm
from bookshelf.imports import SOURCES, parse_upload
from bookshelf.logs import log_context
from bookshelf.models import OwnedWork, Reading, Watch
from bookshelf.services import import_statuses, import_watches, owned_set, reading_set, watch_set
from catalogue.models import Movie, Work
from catalogue.selectors import present_movie, present_work, works_for_cards
from common.http import htmx_response, login_required, on_path, partial_htmx
from common.languages import reading_languages
from tracks.models import Track, TrackFollow
from tracks.selectors import can_view_track, mark_track_cards, progress_summary, tracks_for_cards

WATCH_FOR_SHELF = {
    "reading": {Watch.Status.WATCHING, Watch.Status.PAUSED},
    "want": {Watch.Status.WANT},
    "finished": {Watch.Status.WATCHED},
    "stopped": {Watch.Status.STOPPED},
}

READING_FOR_SHELF = {
    "reading": {Reading.Status.READING, Reading.Status.PAUSED},
    "want": {Reading.Status.WANT},
    "finished": {Reading.Status.FINISHED},
    "stopped": {Reading.Status.STOPPED},
}


def _cards_by_work(languages, work_ids):
    if not work_ids:
        return {}
    return {
        work.id: present_work(work, languages=languages) for work in works_for_cards(languages).filter(id__in=work_ids)
    }


def _mixed_cards(readings, watches, cards_by_work):
    mixed = []
    for row in readings:
        card = cards_by_work.get(row.work_id)
        if card is not None:
            mixed.append((row.updated_at, card))
    for row in watches:
        mixed.append((row.updated_at, present_movie(row.movie)))
    mixed.sort(key=lambda row: row[0], reverse=True)
    return [card for _when, card in mixed]


def _want_rows(user, cards):
    if not cards:
        return []
    follows = TrackFollow.objects.filter(user=user, state=TrackFollow.State.FOLLOWING).select_related("track")
    summary = progress_summary(user=user, tracks=[follow.track for follow in follows])
    next_ids = {nxt for _done, _total, nxt in summary.values() if nxt is not None}
    from tracks.models import TrackStop

    next_stops = {stop.id: stop for stop in TrackStop.objects.filter(id__in=next_ids).only("id", "work_id", "movie_id")}
    next_works = {stop.work_id for stop in next_stops.values() if stop.work_id}
    next_movies = {stop.movie_id for stop in next_stops.values() if stop.movie_id}
    up_next = [
        card
        for card in cards
        if (card.kind == "book" and card.work.id in next_works)
        or (card.kind == "movie" and card.movie.id in next_movies)
    ]
    picks = [card for card in cards if card not in up_next]
    return [{"card": card, "up_next": True} for card in up_next] + [{"card": card, "up_next": False} for card in picks]


def _kept_tracks(user):
    follows = [
        follow
        for follow in TrackFollow.objects.filter(user=user).select_related("track").order_by("track__title")
        if can_view_track(track=follow.track, user=user)
    ]
    own = list(Track.objects.filter(owner=user).order_by("-updated_at"))
    followed_ids = {follow.track_id for follow in follows}
    kept = [follow.track for follow in follows] + [row for row in own if row.id not in followed_ids]
    if not kept:
        return []
    prepared = {
        track.id: track
        for track in mark_track_cards(
            user=user,
            tracks=tracks_for_cards(Track.objects.filter(id__in=[track.id for track in kept])),
        )
    }
    order = [
        TrackFollow.State.FOLLOWING,
        TrackFollow.State.PAUSED,
        TrackFollow.State.SAVED,
        TrackFollow.State.COMPLETED,
    ]
    grouped = {state: [] for state in order}
    for follow in follows:
        track = prepared.get(follow.track_id)
        if track is None or follow.state not in grouped:
            continue
        grouped[follow.state].append({"track": track})
    shelf_tracks = [row for state in order for row in grouped[state]]
    for row in own:
        track = prepared.get(row.id)
        if track is None or row.id in followed_ids:
            continue
        shelf_tracks.append({"track": track})
    return shelf_tracks


def _shelf_context(request) -> dict:
    """Every shelf on one page. Cards load in a handful of queries, covers included."""
    languages = reading_languages(request)
    user = request.user
    readings = list(Reading.objects.filter(user=user).order_by("-updated_at"))
    watches = list(Watch.objects.filter(user=user).select_related("movie").order_by("-updated_at"))
    owned_rows = list(OwnedWork.objects.filter(user=user).order_by("-created_at"))
    work_ids = {row.work_id for row in readings} | {row.work_id for row in owned_rows}
    cards_by_work = _cards_by_work(languages, work_ids)

    def shelf_cards(key):
        return _mixed_cards(
            [row for row in readings if row.status in READING_FOR_SHELF[key]],
            [row for row in watches if row.status in WATCH_FOR_SHELF[key]],
            cards_by_work,
        )

    reading_now = shelf_cards("reading")
    want = _want_rows(user, shelf_cards("want"))
    finished = shelf_cards("finished")
    stopped = shelf_cards("stopped")
    owned = [cards_by_work[row.work_id] for row in owned_rows if row.work_id in cards_by_work]
    shelf_tracks = _kept_tracks(user)

    sections = []
    if reading_now:
        sections.append({"key": "reading", "label": "In progress", "kind": "books", "cards": reading_now})
    if want:
        sections.append({"key": "want", "label": "Want", "kind": "want", "rows": want})
    if finished:
        sections.append({"key": "finished", "label": "Finished", "kind": "books", "cards": finished})
    if stopped:
        sections.append({"key": "stopped", "label": "Stopped", "kind": "books", "cards": stopped})
    if owned:
        sections.append({"key": "owned", "label": "Owned", "kind": "books", "cards": owned})
    if shelf_tracks:
        sections.append({"key": "tracks", "label": "Tracks", "kind": "tracks", "tracks": shelf_tracks})

    return {"sections": sections, "empty": not sections}


def _shelf_oob(request) -> list[str]:
    if not on_path(request, reverse("bookshelf:index")):
        return []
    html = render_to_string("bookshelf/index.html#bookshelf-body", _shelf_context(request), request=request)
    return [html.replace('<div id="bookshelf-body"', '<div id="bookshelf-body" hx-swap-oob="outerHTML"', 1)]


@login_required
def index(request):
    context = _shelf_context(request)
    template = "bookshelf/index.html"
    if partial_htmx(request) and request.headers.get("HX-Target") == "bookshelf-body":
        template = "bookshelf/index.html#bookshelf-body"
    return render(request, template, context)


@login_required
@require_POST
def set_status(request, slug: str):
    work = get_object_or_404(works_for_cards(), slug=slug)
    form = StatusForm(request.POST)
    if not form.is_valid():
        return render(request, "includes/book_status.html", _status_context(request, work), status=422)
    reading_set(user=request.user, work=work, status=form.cleaned_data["status"])
    if request.htmx:
        context = _status_context(request, work)
        return htmx_response(
            request,
            "includes/book_status.html",
            context,
            extras=[
                ("includes/title_log.html", {**context, "oob": True}),
                ("includes/title_readers.html", {**context, "oob": True}),
            ],
            html_extras=_shelf_oob(request),
        )
    return redirect(work)


@login_required
@require_POST
def set_owned(request, slug: str):
    work = get_object_or_404(works_for_cards(), slug=slug)
    form = OwnedForm(request.POST)
    if form.is_valid():
        owned_set(user=request.user, work=work, owned=form.cleaned_data["owned"])
    if request.htmx:
        owned = OwnedWork.objects.filter(user=request.user, work=work).exists()
        return htmx_response(
            request,
            "includes/book_owned.html",
            {"book": present_work(work, languages=reading_languages(request)), "owned": owned},
            html_extras=_shelf_oob(request),
        )
    return redirect(work)


@login_required
@require_POST
def set_watch(request, slug: str):
    movie = get_object_or_404(Movie, slug=slug)
    form = WatchForm(request.POST)
    if not form.is_valid():
        return render(request, "includes/movie_status.html", _watch_context(request, movie), status=422)
    watch_set(user=request.user, movie=movie, status=form.cleaned_data["status"])
    if request.htmx:
        context = _watch_context(request, movie)
        return htmx_response(
            request,
            "includes/movie_status.html",
            context,
            extras=[
                ("includes/title_log.html", {**context, "oob": True}),
                ("includes/title_watchers.html", {**context, "oob": True}),
            ],
            html_extras=_shelf_oob(request),
        )
    return redirect(movie)


def _watch_context(request, movie):
    watch = Watch.objects.filter(user=request.user, movie=movie).first()
    watchers = (
        Watch.objects.filter(movie=movie, status__in=[Watch.Status.WATCHING, Watch.Status.WATCHED])
        .select_related("user")
        .order_by("status", "user__name")
    )
    context = {
        "movie": present_movie(movie),
        "watch": watch,
        "watchers": watchers,
        "statuses": Watch.Status,
    }
    context.update(log_context(user=request.user, movie=movie))
    return context


def _status_context(request, work):
    reading = Reading.objects.filter(user=request.user, work=work).first()
    readers = (
        Reading.objects.filter(work=work, status__in=[Reading.Status.READING, Reading.Status.FINISHED])
        .select_related("user")
        .order_by("status", "user__name")
    )
    context = {
        "book": present_work(work, languages=reading_languages(request)),
        "reading": reading,
        "readers": readers,
        "statuses": Reading.Status,
    }
    context.update(log_context(user=request.user, work=work))
    return context


@login_required
@require_http_methods(["GET", "POST"])
def import_books(request):
    return render_import(request, welcome=False)


def render_import(request, *, welcome: bool):
    """Goodreads, The StoryGraph and Letterboxd are separate uploads. Signup can skip the whole step."""
    source_key = request.POST.get("source") or request.GET.get("source") or ""
    source = SOURCES.get(source_key)
    back = "accounts:welcome_import" if welcome else "bookshelf:import"

    if request.method == "POST" and request.POST.get("confirm"):
        stored = request.session.get("import_preview") or []
        book_rows = [row for row in stored if row.get("kind", "book") == "book"]
        movie_rows = [row for row in stored if row.get("kind") == "movie"]
        works = {work.slug: work for work in Work.objects.filter(slug__in=[row["slug"] for row in book_rows])}
        movies = {movie.slug: movie for movie in Movie.objects.filter(slug__in=[row["slug"] for row in movie_rows])}
        replace = request.POST.get("replace") == "1"
        book_counts = import_statuses(
            user=request.user,
            rows=[(works[row["slug"]], row["status"]) for row in book_rows if row["slug"] in works],
            replace=replace,
        )
        movie_counts = import_watches(
            user=request.user,
            rows=[(movies[row["slug"]], row["status"]) for row in movie_rows if row["slug"] in movies],
            replace=replace,
        )
        counts = {key: book_counts[key] + movie_counts[key] for key in book_counts}
        name = request.session.get("import_source_name") or "your export"
        request.session.pop("import_preview", None)
        request.session.pop("import_source_name", None)
        request.import_applied = True
        noun = "movies" if movie_rows and not book_rows else "titles" if movie_rows else "books"
        messages.success(
            request,
            f"Imported {counts['added']} {noun} from {name}"
            + (f", updated {counts['replaced']}" if counts["replaced"] else "")
            + (f", left {counts['kept']} as they were" if counts["kept"] else "")
            + ".",
        )
        return redirect("discover" if welcome else "bookshelf:index")

    if request.method == "POST" and request.FILES.get("export"):
        if source is None:
            messages.error(request, "Choose Goodreads, The StoryGraph or Letterboxd.")
            return redirect(back)
        upload = request.FILES["export"]
        try:
            matched = parse_upload(upload, source_key)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
            return redirect(f"{reverse(back)}?source={source_key}")
        found = [row for row in matched if row.work is not None or row.movie is not None]
        request.session["import_preview"] = [
            {
                "kind": row.kind,
                "slug": (row.movie.slug if row.movie is not None else row.work.slug),
                "status": row.status,
                "title": row.title,
            }
            for row in found
        ]
        request.session["import_source_name"] = source["name"]
        request.session.modified = True
        status_choices = Watch.Status.choices if source["kind"] == "movie" else Reading.Status.choices
        groups = []
        for value, label in status_choices:
            these = [row for row in found if row.status == value]
            if these:
                groups.append({"status": value, "label": label, "rows": these})
        return render(
            request,
            "bookshelf/import.html",
            {
                "source": source,
                "source_key": source_key,
                "matched": found,
                "missing": [row for row in matched if row.work is None and row.movie is None],
                "groups": groups,
                "welcome": welcome,
                "statuses": Reading.Status,
            },
        )

    groups = []
    for key, item in SOURCES.items():
        if not groups or groups[-1]["name"] != item["group"]:
            groups.append({"name": item["group"], "sources": []})
        groups[-1]["sources"].append((key, item))
    return render(
        request,
        "bookshelf/import.html",
        {
            "sources": SOURCES,
            "source_groups": groups,
            "source": source,
            "source_key": source_key,
            "matched": None,
            "missing": [],
            "groups": [],
            "welcome": welcome,
            "statuses": Reading.Status,
        },
    )
