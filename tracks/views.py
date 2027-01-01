from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from bookshelf.models import Reading, Watch
from catalogue.models import Movie, Work
from catalogue.selectors import present_movie, present_works, search_movies, search_works, works_queryset
from common.http import current_path, htmx_response, login_required
from common.languages import reading_languages
from tracks.backdrops import for_track
from tracks.community import can_moderate, note_create, suggestion_decide
from tracks.community import post_delete as delete_post
from tracks.forms import FollowForm, NoteForm, ReplyForm, SkipForm, TrackForm
from tracks.models import Track, TrackFollow, TrackPost
from tracks.selectors import (
    can_view_track,
    follow_for,
    follows_in,
    ordered_stops,
    posts_for,
    progress_for,
    rating_for,
    rating_label,
    rating_stars,
    rating_summaries,
    skipped_keys,
    stop_token,
    thread_for,
    track_with_stops,
)
from tracks.services import follow_set, rating_set, skip_set, track_create, track_delete, track_update


def _year_label(card) -> str:
    if card.year is None:
        return ""
    year = f"{-card.year} BC" if card.year < 0 else str(card.year)
    return f"c. {year}" if card.approximate else year


def detail(request, slug: str, **forms):
    track = track_with_stops(slug)
    if track is None or not _can_open(request, track):
        raise Http404("No track with that name.")
    return render(request, "tracks/detail.html", _detail_context(request, track, **forms))


def _detail_context(request, track: Track, **forms) -> dict:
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
                "id": stop.id,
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
    next_stop = next((stop for stop in stops if nxt and stop["id"] == nxt.id), None)
    book_count = sum(1 for stop in stops if stop["kind"] == "book")
    movie_count = sum(1 for stop in stops if stop["kind"] == "movie")
    reading = list(follows_in(track=track, states=[TrackFollow.State.FOLLOWING, TrackFollow.State.PAUSED]))
    finished = list(follows_in(track=track, states=[TrackFollow.State.COMPLETED]))
    average, rating_count = rating_summaries([track]).get(track.id, (None, 0))
    mine = rating_for(user=request.user, track=track)
    return {
        "track": track,
        "stops": stops,
        "follow": follow,
        "done": done,
        "total": total or len(stops),
        "span": span,
        "next_stop": next_stop,
        "finished_count": sum(1 for stop in stops if stop["finished"]),
        "book_count": book_count,
        "movie_count": movie_count,
        "reading": reading,
        "finished": finished,
        "activity": reading + finished,
        "activity_more": max(0, len(reading) + len(finished) - 8),
        "notes": list(posts_for(track=track)),
        "can_moderate": can_moderate(user=request.user, track=track),
        "note_form": forms.get("note_form") or NoteForm(stops=ordered),
        "reply_form": forms.get("reply_form") or ReplyForm(),
        "reply_to": forms.get("reply_to"),
        "rating_average": rating_label(average),
        "rating_count": rating_count,
        "rating_stars": rating_stars(average),
        "user_rating": f"{mine.score:.2f}" if mine is not None else "",
        "user_rating_label": rating_label(mine.score) if mine is not None else "",
        "user_stars": rating_stars(mine.score if mine is not None else 0),
    }


def _can_see_retired(request, track: Track) -> bool:
    if track.owner_id and request.user.is_authenticated and track.owner_id == request.user.id:
        return True
    if not request.user.is_authenticated:
        return False
    return TrackFollow.objects.filter(user=request.user, track=track).exists()


def _can_open(request, track: Track) -> bool:
    if not can_view_track(track=track, user=request.user):
        return False
    if track.is_retired and not _can_see_retired(request, track):
        return False
    return True


@login_required
@require_POST
def follow(request, slug: str):
    track = _track_or_404(request, slug)
    form = FollowForm(request.POST)
    if not form.is_valid():
        return HttpResponse("Choose what to do with this track.", status=422)
    follow_set(user=request.user, track=track, state=form.cleaned_data["state"])
    if request.htmx:
        return _track_swap(request, track, primary="status")
    return redirect(track)


def _rating_payload(*, user, track: Track) -> dict:
    average, rating_count = rating_summaries([track]).get(track.id, (None, 0))
    mine = rating_for(user=user, track=track)
    score = f"{mine.score:.2f}" if mine is not None else ""
    noun = "rating" if rating_count == 1 else "ratings"
    return {
        "score": score,
        "label": rating_label(mine.score) if mine is not None else "",
        "average_label": rating_label(average),
        "count": rating_count,
        "summary": f"{rating_label(average)} · {rating_count} {noun}" if rating_count else "",
        "stars": rating_stars(average),
        "user_stars": rating_stars(mine.score if mine is not None else 0),
    }


@login_required
@require_POST
def rate(request, slug: str):
    track = _visible_track(request, slug)
    try:
        rating_set(user=request.user, track=track, score=request.POST.get("score", ""))
    except ValidationError as exc:
        return HttpResponse(exc.messages[0], status=422)
    if "application/json" in request.headers.get("Accept", ""):
        return JsonResponse(_rating_payload(user=request.user, track=track))
    return redirect(track)


@login_required
@require_POST
def skip(request, slug: str, work_slug: str):
    track = _track_or_404(request, slug)
    work = get_object_or_404(Work, slug=work_slug)
    form = SkipForm(request.POST)
    if not form.is_valid():
        return HttpResponse("Choose a reason.", status=422)
    try:
        skip_set(user=request.user, track=track, work=work, reason=form.cleaned_data["reason"])
    except ValidationError as exc:
        return HttpResponse(exc.messages[0], status=422)
    if request.htmx:
        return _track_swap(request, track, primary="rail")
    return redirect(track)


@login_required
@require_POST
def skip_movie(request, slug: str, movie_slug: str):
    track = _track_or_404(request, slug)
    movie = get_object_or_404(Movie, slug=movie_slug)
    form = SkipForm(request.POST)
    if not form.is_valid():
        return HttpResponse("Choose a reason.", status=422)
    try:
        skip_set(user=request.user, track=track, movie=movie, reason=form.cleaned_data["reason"])
    except ValidationError as exc:
        return HttpResponse(exc.messages[0], status=422)
    if request.htmx:
        return _track_swap(request, track, primary="rail")
    return redirect(track)


@login_required
@require_http_methods(["GET", "POST"])
def create(request):
    if request.method == "POST":
        track = track_create(owner=request.user, title="Untitled track", description="", works=[])
        return redirect("tracks:edit", slug=track.slug)
    return render(request, "tracks/create.html")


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
                    is_public=form.cleaned_data["visibility"] == "public",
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
                "visibility": "public" if track.is_public else "private",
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
    picker = request.GET.get("picker") == "proposal"
    template = "tracks/proposal_results.html" if picker else "tracks/search_results.html"
    return render(
        request,
        template,
        {"books": books, "movies": movies},
    )


@login_required
@require_POST
def delete(request, slug: str):
    track = _own_track(request, slug)
    track_delete(user=request.user, track=track)
    messages.info(request, "Track deleted.")
    return redirect("bookshelf:index")


def _track_or_404(request, slug: str) -> Track:
    track = Track.objects.filter(slug=slug).first()
    if track is None or not _can_open(request, track):
        raise Http404("No track with that name.")
    return track


def _own_track(request, slug: str) -> Track:
    track = Track.objects.filter(slug=slug).first()
    if track is None or track.owner_id != request.user.id:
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


def _visible_track(request, slug: str) -> Track:
    track = track_with_stops(slug)
    if track is None or not _can_open(request, track):
        raise Http404("No track with that name.")
    return track


def _item_from_token(token: str) -> tuple[Work | None, Movie | None]:
    if not token:
        return None, None
    kind, slug = token.split(":", 1) if ":" in token else ("book", token)
    if kind == "movie":
        return None, Movie.objects.filter(slug=slug).first()
    return Work.objects.filter(slug=slug).first(), None


def _post_on_track(track: Track, post_id: int) -> TrackPost:
    post = TrackPost.objects.select_related("track", "user").filter(pk=post_id, track=track).first()
    if post is None:
        raise Http404("No post with that name.")
    return post


def _detail_with_error(request, track: Track, message: str, **forms):
    messages.error(request, message)
    if request.htmx:
        return _notes_swap(request, track, **forms)
    return render(request, "tracks/detail.html", _detail_context(request, track, **forms), status=422)


def _on_note_page(request) -> bool:
    parts = current_path(request).rstrip("/").split("/")
    return len(parts) >= 2 and parts[-2] == "notes" and parts[-1].isdigit()


def _track_swap(request, track: Track, *, primary: str, **forms):
    track = _visible_track(request, track.slug)
    context = _detail_context(request, track, **forms)
    extras = []
    if primary == "status":
        template = "includes/track_status.html"
        extras = [
            ("includes/track_rail.html", {**context, "oob": True}),
            ("tracks/community.html", {**context, "oob": True}),
        ]
    elif primary == "rail":
        template = "includes/track_rail.html"
        extras = [
            ("includes/track_status.html", {**context, "oob": True}),
            ("tracks/community.html", {**context, "oob": True}),
        ]
    else:
        template = "tracks/community.html"
        extras = [
            ("includes/track_status.html", {**context, "oob": True}),
            ("includes/track_rail.html", {**context, "oob": True}),
        ]
    return htmx_response(request, template, context, extras=extras)


def _notes_swap(request, track: Track, post: TrackPost | None = None, **forms):
    if _on_note_page(request) and post is not None:
        root = post.thread_root()
        root.thread = thread_for(post=root)
        return htmx_response(
            request,
            "tracks/note_article.html",
            {
                "track": track,
                "post": root,
                "can_moderate": can_moderate(user=request.user, track=track),
                "reply_form": forms.get("reply_form") or ReplyForm(),
                "reply_to": forms.get("reply_to"),
            },
        )
    return _track_swap(request, track, primary="notes", **forms)


@login_required
@require_POST
def note(request, slug: str):
    track = _visible_track(request, slug)
    form = NoteForm(request.POST, stops=ordered_stops(track))
    if not form.is_valid():
        if request.htmx:
            return _notes_swap(request, track, note_form=form)
        return render(request, "tracks/detail.html", _detail_context(request, track, note_form=form), status=422)
    target_work, target_movie = _item_from_token(form.cleaned_data["target"])
    work, movie = _item_from_token(form.cleaned_data["item"])
    try:
        post = note_create(
            user=request.user,
            track=track,
            title=form.cleaned_data["title"],
            body=form.cleaned_data["body"],
            action=form.cleaned_data["action"],
            target_work=target_work,
            target_movie=target_movie,
            work=work,
            movie=movie,
        )
    except ValidationError as exc:
        return _detail_with_error(request, track, exc.messages[0], note_form=form)
    messages.success(request, "Note posted.")
    if request.htmx:
        return _notes_swap(request, track)
    if post.is_long:
        return redirect(post)
    return redirect(f"{track.get_absolute_url()}#notes")


@login_required
@require_POST
def reply(request, slug: str, post_id: int):
    track = _visible_track(request, slug)
    parent = _post_on_track(track, post_id)
    form = ReplyForm(request.POST)
    if not form.is_valid():
        if request.htmx:
            return _notes_swap(request, track, post=parent, reply_form=form, reply_to=parent.id)
        if _on_note_page(request) or request.POST.get("from_note"):
            return redirect(parent.thread_root())
        return render(
            request,
            "tracks/detail.html",
            _detail_context(request, track, reply_form=form, reply_to=parent.id),
            status=422,
        )
    try:
        post = note_create(user=request.user, track=track, body=form.cleaned_data["body"], parent=parent)
    except ValidationError as exc:
        return _detail_with_error(request, track, exc.messages[0], reply_form=form, reply_to=parent.id)
    messages.success(request, "Reply posted.")
    if request.htmx:
        return _notes_swap(request, track, post=parent)
    return redirect(post)


def note_detail(request, slug: str, post_id: int):
    track = _visible_track(request, slug)
    post = _post_on_track(track, post_id)
    root = post.thread_root()
    if root.id != post.id:
        return redirect(root)
    root.thread = thread_for(post=root)
    return render(
        request,
        "tracks/note.html",
        {
            "track": track,
            "post": root,
            "can_moderate": can_moderate(user=request.user, track=track),
            "reply_form": ReplyForm(),
            "reply_to": None,
        },
    )


@login_required
@require_POST
def post_delete(request, slug: str, post_id: int):
    track = _visible_track(request, slug)
    post = _post_on_track(track, post_id)
    root = post.thread_root()
    try:
        delete_post(user=request.user, post=post)
    except PermissionDenied as exc:
        messages.error(request, str(exc))
        if request.htmx:
            return _notes_swap(request, track, post=root)
        return redirect(track)
    messages.info(request, "Post deleted.")
    if request.htmx and _on_note_page(request) and post.parent_id:
        return _notes_swap(request, track, post=root)
    if request.htmx and not _on_note_page(request):
        return _notes_swap(request, track)
    return redirect(track)


@login_required
@require_POST
def suggestion_accept(request, slug: str, post_id: int):
    return _suggestion_decide(request, slug, post_id, accept=True)


@login_required
@require_POST
def suggestion_decline(request, slug: str, post_id: int):
    return _suggestion_decide(request, slug, post_id, accept=False)


def _suggestion_decide(request, slug: str, post_id: int, *, accept: bool):
    track = _visible_track(request, slug)
    post = _post_on_track(track, post_id)
    try:
        suggestion_decide(user=request.user, post=post, accept=accept)
    except PermissionDenied as exc:
        messages.error(request, str(exc))
        if request.htmx:
            return _track_swap(request, track, primary="notes")
        return redirect(track)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        if request.htmx:
            return _track_swap(request, track, primary="notes")
        return redirect(f"{track.get_absolute_url()}#notes")
    messages.success(request, "The track is updated." if accept else "Suggestion declined.")
    if request.htmx:
        return _track_swap(request, track, primary="notes")
    return redirect(f"{track.get_absolute_url()}#notes")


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
