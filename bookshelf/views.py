from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from bookshelf.forms import OwnedForm, StatusForm, WatchForm
from bookshelf.imports import SOURCES, parse_export
from bookshelf.models import OwnedWork, Reading, Watch
from bookshelf.services import import_statuses, owned_set, reading_set, watch_set
from catalogue.models import Movie, Work
from catalogue.selectors import present_movie, present_work, works_for_cards
from common.http import login_required, partial_htmx
from common.languages import reading_languages
from tracks.models import Track, TrackFollow
from tracks.selectors import progress_summary, tracks_for_cards

SHELVES = (
    ("reading", "In progress"),
    ("want", "Want"),
    ("finished", "Finished"),
    ("stopped", "Stopped"),
    ("owned", "Owned"),
    ("tracks", "Tracks"),
)

WATCH_FOR_SHELF = {
    "reading": [Watch.Status.WATCHING, Watch.Status.PAUSED],
    "want": [Watch.Status.WANT],
    "finished": [Watch.Status.WATCHED],
    "stopped": [Watch.Status.STOPPED],
}

KINDS = (("all", "All"), ("books", "Books"), ("movies", "Movies"))
MEDIA_SHELVES = {"reading", "want", "finished", "stopped"}

EMPTY = {
    "reading": {
        "all": "Nothing in progress. Open a book or a movie from Discover and mark it as started.",
        "books": "No books in progress. Open a book from Discover and mark it as started.",
        "movies": "No movies in progress. Open a movie from Discover and mark it as started.",
    },
    "want": {
        "all": "Nothing waiting.",
        "books": "No books waiting.",
        "movies": "No movies waiting.",
    },
    "finished": {
        "all": "You haven't finished a book or a movie here yet.",
        "books": "You haven't finished a book here yet.",
        "movies": "You haven't finished a movie here yet.",
    },
    "stopped": {
        "all": "Nothing you've set aside.",
        "books": "No books you've set aside.",
        "movies": "No movies you've set aside.",
    },
}


def _shelf_counts(user) -> dict[str, int]:
    grouped = {status: 0 for status in Reading.Status.values}
    rows = Reading.objects.filter(user=user).values("status").annotate(total=Count("id"))
    for row in rows:
        grouped[row["status"]] = row["total"]
    watched = {status: 0 for status in Watch.Status.values}
    for row in Watch.objects.filter(user=user).values("status").annotate(total=Count("id")):
        watched[row["status"]] = row["total"]
    return {
        "reading": grouped[Reading.Status.READING]
        + grouped[Reading.Status.PAUSED]
        + watched[Watch.Status.WATCHING]
        + watched[Watch.Status.PAUSED],
        "want": grouped[Reading.Status.WANT] + watched[Watch.Status.WANT],
        "finished": grouped[Reading.Status.FINISHED] + watched[Watch.Status.WATCHED],
        "stopped": grouped[Reading.Status.STOPPED] + watched[Watch.Status.STOPPED],
        "owned": OwnedWork.objects.filter(user=user).count(),
        "tracks": TrackFollow.objects.filter(user=user).count() + Track.objects.filter(owner=user).count(),
    }


def _cards_for(user, languages, statuses, shelf: str):
    books = [
        (row.updated_at, present_work(row.work, languages=languages))
        for row in Reading.objects.filter(user=user, status__in=statuses).select_related("work").order_by("-updated_at")
    ]
    work_ids = [card.work.id for _when, card in books]
    works = {work.id: work for work in works_for_cards(languages).filter(id__in=work_ids)}
    book_cards = []
    for when, card in books:
        work = works.get(card.work.id)
        if work is not None:
            book_cards.append((when, present_work(work, languages=languages)))
    movie_cards = [
        (row.updated_at, present_movie(row.movie))
        for row in Watch.objects.filter(user=user, status__in=WATCH_FOR_SHELF.get(shelf, []))
        .select_related("movie")
        .order_by("-updated_at")
    ]
    mixed = sorted([*book_cards, *movie_cards], key=lambda row: row[0], reverse=True)
    return [card for _when, card in mixed]


def _kind(request) -> str:
    kind = request.GET.get("kind", "all")
    return kind if kind in {key for key, _label in KINDS} else "all"


def _of_kind(cards, kind: str):
    if kind == "books":
        return [card for card in cards if getattr(card, "kind", "book") != "movie"]
    if kind == "movies":
        return [card for card in cards if getattr(card, "kind", "book") == "movie"]
    return list(cards)


def _media_counts(cards) -> dict[str, int]:
    movies = sum(1 for card in cards if getattr(card, "kind", "book") == "movie")
    return {"all": len(cards), "books": len(cards) - movies, "movies": movies}


def _shelf_href(shelf: str, kind: str) -> str:
    href = f"?shelf={shelf}"
    if kind != "all" and shelf in MEDIA_SHELVES:
        href += f"&kind={kind}"
    return href


@login_required
def index(request):
    """One shelf at a time. A tab swap used to rebuild every shelf, covers included."""
    languages = reading_languages(request)
    counts = _shelf_counts(request.user)
    shelf = request.GET.get("shelf", "")
    if shelf not in counts:
        shelf = next((key for key, _label in SHELVES if counts[key]), "reading")
    kind = _kind(request) if shelf in MEDIA_SHELVES else "all"

    reading_now = []
    want = []
    finished = []
    stopped = []
    owned = []
    shelf_tracks = []
    media_counts = {"all": 0, "books": 0, "movies": 0}
    if shelf == "reading":
        reading_now = _cards_for(request.user, languages, [Reading.Status.READING, Reading.Status.PAUSED], "reading")
        media_counts = _media_counts(reading_now)
        reading_now = _of_kind(reading_now, kind)
    elif shelf == "want":
        want = _cards_for(request.user, languages, [Reading.Status.WANT], "want")
        follows = TrackFollow.objects.filter(user=request.user, state=TrackFollow.State.FOLLOWING).select_related(
            "track"
        )
        summary = progress_summary(user=request.user, tracks=[follow.track for follow in follows])
        next_ids = {nxt for _done, _total, nxt in summary.values() if nxt is not None}
        from tracks.models import TrackStop

        next_stops = {
            stop.id: stop for stop in TrackStop.objects.filter(id__in=next_ids).only("id", "work_id", "movie_id")
        }
        next_works = {stop.work_id for stop in next_stops.values() if stop.work_id}
        next_movies = {stop.movie_id for stop in next_stops.values() if stop.movie_id}
        up_next = [
            card
            for card in want
            if (card.kind == "book" and card.work.id in next_works)
            or (card.kind == "movie" and card.movie.id in next_movies)
        ]
        picks = [card for card in want if card not in up_next]
        media_counts = _media_counts(want)
        up_next = _of_kind(up_next, kind)
        picks = _of_kind(picks, kind)
        want = [{"card": card, "up_next": True} for card in up_next] + [
            {"card": card, "up_next": False} for card in picks
        ]
    elif shelf == "finished":
        finished = _cards_for(request.user, languages, [Reading.Status.FINISHED], "finished")
        media_counts = _media_counts(finished)
        finished = _of_kind(finished, kind)
    elif shelf == "stopped":
        stopped = _cards_for(request.user, languages, [Reading.Status.STOPPED], "stopped")
        media_counts = _media_counts(stopped)
        stopped = _of_kind(stopped, kind)
    elif shelf == "owned":
        owned_ids = list(OwnedWork.objects.filter(user=request.user).values_list("work_id", flat=True))
        owned_works = works_for_cards(languages).filter(id__in=owned_ids)
        owned = [present_work(work, languages=languages) for work in owned_works]
    else:
        follows = list(TrackFollow.objects.filter(user=request.user).select_related("track").order_by("track__title"))
        own = list(Track.objects.filter(owner=request.user).order_by("-updated_at"))
        followed_ids = {follow.track_id for follow in follows}
        kept = [follow.track for follow in follows] + [row for row in own if row.id not in followed_ids]
        summary = progress_summary(user=request.user, tracks=kept)
        prepared = {
            track.id: track for track in tracks_for_cards(Track.objects.filter(id__in=[track.id for track in kept]))
        }
        labels = dict(TrackFollow.State.choices)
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
            done, total, _nxt = summary.get(follow.track_id, (0, 0, None))
            grouped[follow.state].append(
                {"track": track, "status": labels[follow.state], "progress": f"{done} of {total}"}
            )
        shelf_tracks = [row for state in order for row in grouped[state]]
        for row in own:
            track = prepared.get(row.id)
            if track is None or row.id in followed_ids:
                continue
            done, total, _nxt = summary.get(row.id, (0, 0, None))
            shelf_tracks.append({"track": track, "status": "Made by you", "progress": f"{done} of {total}"})

    template = "bookshelf/index.html"
    if partial_htmx(request) and request.headers.get("HX-Target") == "bookshelf-body":
        template = "bookshelf/index.html#bookshelf-body"
    return render(
        request,
        template,
        {
            "shelf": shelf,
            "kind": kind,
            "pills": [(key, label, counts[key], _shelf_href(key, kind)) for key, label in SHELVES],
            "kind_pills": [
                (key, label, media_counts[key], f"?shelf={shelf}&kind={key}" if key != "all" else f"?shelf={shelf}")
                for key, label in KINDS
            ]
            if shelf in MEDIA_SHELVES and media_counts["all"]
            else [],
            "empty": EMPTY.get(shelf, {}).get(kind, ""),
            "reading_now": reading_now,
            "want": want,
            "finished": finished,
            "stopped": stopped,
            "owned": owned,
            "shelf_tracks": shelf_tracks,
        },
    )


@login_required
@require_POST
def set_status(request, slug: str):
    work = get_object_or_404(works_for_cards(), slug=slug)
    form = StatusForm(request.POST)
    if not form.is_valid():
        return render(request, "includes/book_status.html", _status_context(request, work), status=422)
    reading_set(user=request.user, work=work, status=form.cleaned_data["status"])
    if request.htmx:
        return render(request, "includes/book_status.html", _status_context(request, work))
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
        return render(
            request,
            "includes/book_owned.html",
            {"book": present_work(work, languages=reading_languages(request)), "owned": owned},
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
        return render(request, "includes/movie_status.html", _watch_context(request, movie))
    return redirect(movie)


def _watch_context(request, movie):
    watch = Watch.objects.filter(user=request.user, movie=movie).first()
    return {
        "movie": present_movie(movie),
        "watch": watch,
        "statuses": Watch.Status,
    }


def _status_context(request, work):
    reading = Reading.objects.filter(user=request.user, work=work).first()
    return {
        "book": present_work(work, languages=reading_languages(request)),
        "reading": reading,
        "statuses": Reading.Status,
    }


@login_required
@require_http_methods(["GET", "POST"])
def import_books(request):
    return render_import(request, welcome=False)


def render_import(request, *, welcome: bool):
    """Goodreads and The StoryGraph are separate uploads. Signup can skip the whole step."""
    source_key = request.POST.get("source") or request.GET.get("source") or ""
    source = SOURCES.get(source_key)
    back = "accounts:welcome_import" if welcome else "bookshelf:import"

    if request.method == "POST" and request.POST.get("confirm"):
        stored = request.session.get("import_preview") or []
        slugs = [row["slug"] for row in stored]
        works = {work.slug: work for work in Work.objects.filter(slug__in=slugs)}
        rows = [(works[row["slug"]], row["status"]) for row in stored if row["slug"] in works]
        counts = import_statuses(user=request.user, rows=rows, replace=request.POST.get("replace") == "1")
        name = request.session.get("import_source_name") or "your export"
        request.session.pop("import_preview", None)
        request.session.pop("import_source_name", None)
        request.import_applied = True
        messages.success(
            request,
            f"Imported {counts['added']} books from {name}"
            + (f", updated {counts['replaced']}" if counts["replaced"] else "")
            + (f", left {counts['kept']} as they were" if counts["kept"] else "")
            + ".",
        )
        return redirect("discover" if welcome else "bookshelf:index")

    if request.method == "POST" and request.FILES.get("export"):
        if source is None:
            messages.error(request, "Choose Goodreads or The StoryGraph.")
            return redirect(back)
        upload = request.FILES["export"]
        try:
            text = upload.read().decode("utf-8-sig")
            matched = parse_export(text, source_key)
        except (UnicodeDecodeError, ValidationError) as exc:
            message = exc.messages[0] if isinstance(exc, ValidationError) else "Save the export as UTF-8 CSV."
            messages.error(request, message)
            return redirect(f"{reverse(back)}?source={source_key}")
        found = [row for row in matched if row.work is not None]
        request.session["import_preview"] = [
            {"slug": row.work.slug, "status": row.status, "title": row.title} for row in found
        ]
        request.session["import_source_name"] = source["name"]
        request.session.modified = True
        groups = []
        for value, label in Reading.Status.choices:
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
                "missing": [row for row in matched if row.work is None],
                "groups": groups,
                "welcome": welcome,
                "statuses": Reading.Status,
            },
        )

    return render(
        request,
        "bookshelf/import.html",
        {
            "sources": SOURCES,
            "source": source,
            "source_key": source_key,
            "matched": None,
            "missing": [],
            "groups": [],
            "welcome": welcome,
            "statuses": Reading.Status,
        },
    )
