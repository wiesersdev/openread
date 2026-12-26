from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from bookshelf.models import Reading, Watch
from catalogue.models import Movie, Work
from catalogue.selectors import present_movie, present_works, search_movies, search_works, works_queryset
from common.http import login_required
from common.languages import reading_languages
from tracks.backdrops import for_track
from tracks.forms import FollowForm, SkipForm, TrackForm
from tracks.models import Track, TrackFollow
from tracks.selectors import follow_for, ordered_stops, progress_for, skipped_keys, stop_token, track_with_stops
from tracks.services import follow_set, skip_set, track_create, track_delete, track_update


def _year_label(card) -> str:
    if card.year is None:
        return ""
    year = f"{-card.year} BC" if card.year < 0 else str(card.year)
    return f"c. {year}" if card.approximate else year


def detail(request, slug: str):
    track = track_with_stops(slug)
    if track is None or (track.is_retired and not _can_see_retired(request, track)):
        raise Http404("No track with that name.")
    languages = reading_languages(request)
    ordered = ordered_stops(track)
    work_ids = [stop.work_id for stop in ordered if stop.work_id]
    found = {work.id: work for work in works_queryset().filter(id__in=work_ids)}
    works = [found[work_id] for work_id in work_ids if work_id in found]
    movies = [stop.movie for stop in ordered if stop.movie_id]
    cards = {card.work.id: card for card in present_works(works=works, languages=languages)}
    movie_cards = {card.movie.id: card for card in (present_movie(movie) for movie in movies)}
    skipped = skipped_keys(user=request.user, track=track)
    book_status = {}
    movie_status = {}
    done, total, nxt = (0, len(ordered), None)
    if request.user.is_authenticated:
        done, total, nxt = progress_for(user=request.user, track=track)
        book_status = dict(Reading.objects.filter(user=request.user, work__in=works).values_list("work_id", "status"))
        movie_status = dict(Watch.objects.filter(user=request.user, movie__in=movies).values_list("movie_id", "status"))
    follow = follow_for(user=request.user, track=track)
    following = bool(follow and follow.state == TrackFollow.State.FOLLOWING)
    stops = []
    years = []
    for number, stop in enumerate(track.stops.all(), start=1):
        if stop.movie_id:
            card = movie_cards.get(stop.movie_id)
            if card is None:
                continue
            year = str(card.year) if card.year else ""
            finished = movie_status.get(stop.movie_id) == Watch.Status.WATCHED
            skipped_here = ("movie", stop.movie_id) in skipped
            url = card.movie.get_absolute_url()
            skip_url = "movie"
        else:
            card = cards.get(stop.work_id)
            if card is None:
                continue
            year = _year_label(card)
            finished = book_status.get(stop.work_id) == Reading.Status.FINISHED
            skipped_here = ("book", stop.work_id) in skipped
            url = card.work.get_absolute_url()
            skip_url = "book"
        if card.year is not None:
            years.append(card)
        stops.append(
            {
                "number": number,
                "title": card.title,
                "authors": card.authors,
                "year": year,
                "cover": card.cover,
                "url": url,
                "slug": card.slug,
                "kind": skip_url,
                "note": stop.note,
                "window": stop.canon_window,
                "skipped": skipped_here,
                "finished": finished,
                "up_next": bool(following and nxt and nxt.id == stop.id),
            }
        )
    span = ""
    if len(years) > 1:
        oldest = min(years, key=lambda card: card.year)
        newest = max(years, key=lambda card: card.year)
        span = f"{_year_label(oldest)} – {_year_label(newest)}"
    next_stop = next((stop for stop in stops if stop["up_next"]), None)
    book_count = sum(1 for stop in stops if stop["kind"] == "book")
    movie_count = sum(1 for stop in stops if stop["kind"] == "movie")
    return render(
        request,
        "tracks/detail.html",
        {
            "track": track,
            "stops": stops,
            "follow": follow,
            "done": done,
            "total": total or len(stops),
            "span": span,
            "next_stop": next_stop,
            "has_notes": any(stop["note"] for stop in stops),
            "finished_count": sum(1 for stop in stops if stop["finished"]),
            "book_count": book_count,
            "movie_count": movie_count,
        },
    )


def _can_see_retired(request, track: Track) -> bool:
    if track.owner_id and request.user.is_authenticated and track.owner_id == request.user.id:
        return True
    if not request.user.is_authenticated:
        return False
    return TrackFollow.objects.filter(user=request.user, track=track).exists()


@login_required
@require_POST
def follow(request, slug: str):
    track = _track_or_404(slug)
    form = FollowForm(request.POST)
    if not form.is_valid():
        return HttpResponse("Choose what to do with this track.", status=422)
    follow_set(user=request.user, track=track, state=form.cleaned_data["state"])
    return redirect(track)


@login_required
@require_POST
def skip(request, slug: str, work_slug: str):
    track = _track_or_404(slug)
    work = get_object_or_404(Work, slug=work_slug)
    form = SkipForm(request.POST)
    if not form.is_valid():
        return HttpResponse("Choose a reason.", status=422)
    try:
        skip_set(user=request.user, track=track, work=work, reason=form.cleaned_data["reason"])
    except ValidationError as exc:
        return HttpResponse(exc.messages[0], status=422)
    return redirect(track)


@login_required
@require_POST
def skip_movie(request, slug: str, movie_slug: str):
    track = _track_or_404(slug)
    movie = get_object_or_404(Movie, slug=movie_slug)
    form = SkipForm(request.POST)
    if not form.is_valid():
        return HttpResponse("Choose a reason.", status=422)
    try:
        skip_set(user=request.user, track=track, movie=movie, reason=form.cleaned_data["reason"])
    except ValidationError as exc:
        return HttpResponse(exc.messages[0], status=422)
    return redirect(track)


@login_required
@require_POST
def create(request):
    track = track_create(owner=request.user, title="Untitled track", description="", works=[])
    return redirect("tracks:edit", slug=track.slug)


@login_required
@require_http_methods(["GET", "POST"])
def edit(request, slug: str):
    track = _own_track(request, slug)
    languages = reading_languages(request)
    if request.method == "POST":
        form = TrackForm(request.POST, request.FILES, track=track)
        if form.is_valid():
            items = _items_for_tokens(form.cleaned_data["slugs"])
            try:
                track_update(
                    user=request.user,
                    track=track,
                    title=form.cleaned_data["title"],
                    description=form.cleaned_data["description"],
                    items=items,
                    backdrop=form.cleaned_data["backdrop"],
                    image=form.cleaned_data.get("image"),
                )
            except PermissionDenied:
                raise Http404 from None
            messages.success(request, "Track saved.")
            return redirect(track)
        posted = [part.strip() for part in request.POST.get("slugs", "").split(",") if part.strip()]
        items = _items_for_tokens(posted)
    else:
        stops = ordered_stops(track)
        form = TrackForm(
            track=track,
            initial={
                "title": track.title,
                "description": track.description,
                "slugs": ",".join(stop_token(stop) for stop in stops),
                "backdrop": for_track(track),
            },
        )
        items = [stop.movie if stop.movie_id else stop.work for stop in stops]
    books = _present_items(items, languages)
    return render(request, "tracks/edit.html", {"track": track, "form": form, "books": books})


@login_required
def search(request):
    languages = reading_languages(request)
    query = request.GET.get("q", "")
    books = present_works(works=search_works(query=query, limit=6, cards=True), languages=languages)
    movies = [present_movie(movie) for movie in search_movies(query=query, limit=6)]
    return render(
        request,
        "tracks/search_results.html",
        {"books": books, "movies": movies},
    )


@login_required
@require_POST
def delete(request, slug: str):
    track = _own_track(request, slug)
    track_delete(user=request.user, track=track)
    messages.info(request, "Track deleted.")
    return redirect("bookshelf:index")


def _track_or_404(slug: str) -> Track:
    track = Track.objects.filter(slug=slug).first()
    if track is None:
        raise Http404("No track with that name.")
    return track


def _own_track(request, slug: str) -> Track:
    track = _track_or_404(slug)
    if track.owner_id != request.user.id:
        raise Http404("No track with that name.")
    return track


def _items_for_tokens(tokens: list[str]):
    items = []
    for token in tokens:
        kind, slug = token.split(":", 1) if ":" in token else ("book", token)
        if kind == "movie":
            movie = Movie.objects.filter(slug=slug).first()
            if movie is not None:
                items.append(movie)
        else:
            work = Work.objects.filter(slug=slug).first()
            if work is not None:
                items.append(work)
    return items


def _present_items(items, languages):
    cards = []
    for item in items:
        if isinstance(item, Movie):
            card = present_movie(item)
            cards.append(
                {
                    "slug": f"movie:{card.slug}",
                    "title": card.title,
                    "authors": card.authors,
                    "kind": "movie",
                }
            )
        else:
            card = present_works(works=[item], languages=languages)[0]
            cards.append(
                {
                    "slug": f"book:{card.slug}",
                    "title": card.title,
                    "authors": card.authors,
                    "kind": "book",
                }
            )
    return cards
