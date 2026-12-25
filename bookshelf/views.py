from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from bookshelf.forms import OwnedForm, StatusForm
from bookshelf.imports import SOURCES, parse_export
from bookshelf.models import OwnedWork, Reading
from bookshelf.services import import_statuses, owned_set, reading_set
from catalogue.models import Work
from catalogue.selectors import present_work, works_for_cards
from common.http import login_required, partial_htmx
from common.languages import reading_languages
from tracks.models import Track, TrackFollow
from tracks.selectors import progress_summary, tracks_for_cards

SHELVES = (
    ("reading", "Reading now"),
    ("want", "Want to read"),
    ("finished", "Finished"),
    ("stopped", "Stopped"),
    ("owned", "Owned"),
    ("tracks", "Tracks"),
)


def _shelf_counts(user) -> dict[str, int]:
    grouped = {status: 0 for status in Reading.Status.values}
    rows = Reading.objects.filter(user=user).values("status").annotate(total=Count("id"))
    for row in rows:
        grouped[row["status"]] = row["total"]
    return {
        "reading": grouped[Reading.Status.READING] + grouped[Reading.Status.PAUSED],
        "want": grouped[Reading.Status.WANT],
        "finished": grouped[Reading.Status.FINISHED],
        "stopped": grouped[Reading.Status.STOPPED],
        "owned": OwnedWork.objects.filter(user=user).count(),
        "tracks": TrackFollow.objects.filter(user=user).count() + Track.objects.filter(owner=user).count(),
    }


def _cards_for(user, languages, statuses):
    order = list(
        Reading.objects.filter(user=user, status__in=statuses).order_by("-updated_at").values_list("work_id", flat=True)
    )
    works = {work.id: work for work in works_for_cards(languages).filter(id__in=order)}
    return [present_work(works[work_id], languages=languages) for work_id in order if work_id in works]


@login_required
def index(request):
    """One shelf at a time. A tab swap used to rebuild every shelf, covers included."""
    languages = reading_languages(request)
    counts = _shelf_counts(request.user)
    shelf = request.GET.get("shelf", "")
    if shelf not in counts:
        shelf = next((key for key, _label in SHELVES if counts[key]), "reading")

    reading_now = []
    up_next = []
    picks = []
    finished = []
    stopped = []
    owned = []
    following = []
    saved = []
    completed = []
    own_tracks = []
    if shelf == "reading":
        reading = _cards_for(request.user, languages, [Reading.Status.READING])
        paused = _cards_for(request.user, languages, [Reading.Status.PAUSED])
        reading_now = reading + paused
    elif shelf == "want":
        want = _cards_for(request.user, languages, [Reading.Status.WANT])
        follows = TrackFollow.objects.filter(user=request.user, state=TrackFollow.State.FOLLOWING).select_related(
            "track"
        )
        summary = progress_summary(user=request.user, tracks=[follow.track for follow in follows])
        up_next_ids = {nxt for _done, _total, nxt in summary.values() if nxt is not None}
        up_next = [card for card in want if card.work.id in up_next_ids]
        picks = [card for card in want if card.work.id not in up_next_ids]
    elif shelf == "finished":
        finished = _cards_for(request.user, languages, [Reading.Status.FINISHED])
    elif shelf == "stopped":
        stopped = _cards_for(request.user, languages, [Reading.Status.STOPPED])
    elif shelf == "owned":
        owned_ids = list(OwnedWork.objects.filter(user=request.user).values_list("work_id", flat=True))
        owned_works = works_for_cards(languages).filter(id__in=owned_ids)
        owned = [present_work(work, languages=languages) for work in owned_works]
    else:
        follows = list(TrackFollow.objects.filter(user=request.user).select_related("track").order_by("track__title"))
        own = list(Track.objects.filter(owner=request.user).order_by("-updated_at"))
        summary = progress_summary(user=request.user, tracks=[follow.track for follow in follows])
        prepared = {
            track.id: track
            for track in tracks_for_cards(
                Track.objects.filter(id__in=[follow.track_id for follow in follows] + [row.id for row in own])
            )
        }
        groups = {"following": [], "saved": [], "paused": [], "completed": []}
        for follow in follows:
            track = prepared.get(follow.track_id)
            done, total, _nxt = summary.get(follow.track_id, (0, 0, None))
            if track is None or follow.state not in groups:
                continue
            groups[follow.state].append({"track": track, "done": done, "total": total})
        groups["following"].extend(groups["paused"])
        following = groups["following"]
        saved = groups["saved"]
        completed = groups["completed"]
        own_tracks = [prepared[row.id] for row in own if row.id in prepared]

    template = "bookshelf/index.html"
    if partial_htmx(request) and request.headers.get("HX-Target") == "bookshelf-body":
        template = "bookshelf/index.html#bookshelf-body"
    return render(
        request,
        template,
        {
            "shelf": shelf,
            "pills": [(key, label, counts[key]) for key, label in SHELVES],
            "reading_now": reading_now,
            "up_next": up_next,
            "picks": picks,
            "finished": finished,
            "stopped": stopped,
            "owned": owned,
            "following": following,
            "saved": saved,
            "completed": completed,
            "own_tracks": own_tracks,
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
