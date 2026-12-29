from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.text import Truncator

from catalogue.models import Movie, Work
from tracks.models import Track, TrackFollow, TrackPost, TrackSkip, TrackStop
from tracks.selectors import ordered_stops
from tracks.services import _replace_stops, advance_track

NOTE_LIMIT = 20000


def can_moderate(*, user, track: Track) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_admin:
        return True
    return track.owner_id == user.id


def _body(text: str) -> str:
    body = (text or "").strip()
    if not body:
        raise ValidationError("Write a note.")
    if len(body) > NOTE_LIMIT:
        raise ValidationError("That is too long.")
    return body


def item_title(item: Work | Movie) -> str:
    if isinstance(item, Movie):
        return item.title
    original = item.expressions.filter(is_original=True).first() or item.expressions.first()
    return original.title if original is not None else item.slug


def _item_label(item: Work | Movie) -> str:
    return Truncator(item_title(item)).chars(200)


def _stop_item(stop: TrackStop) -> Work | Movie:
    return stop.movie if stop.movie_id else stop.work


def _on_track(track: Track, *, work: Work | None, movie: Movie | None) -> bool:
    if work is not None:
        return track.stops.filter(work=work).exists()
    return track.stops.filter(movie=movie).exists()


def _suggestion_fields(
    *,
    track: Track,
    action: str,
    target_work: Work | None,
    target_movie: Movie | None,
    work: Work | None,
    movie: Movie | None,
) -> dict:
    if not action:
        return {
            "action": "",
            "status": "",
            "target_work": None,
            "target_movie": None,
            "work": None,
            "movie": None,
            "target_label": "",
            "item_label": "",
        }
    if action not in TrackPost.Action.values:
        raise ValidationError("Choose whether to add, replace, or remove.")
    if action in {TrackPost.Action.REPLACE, TrackPost.Action.REMOVE}:
        if (target_work is None) == (target_movie is None):
            raise ValidationError("Choose the stop this is about.")
        if not _on_track(track, work=target_work, movie=target_movie):
            raise ValidationError("That stop is not on this track.")
    else:
        target_work = None
        target_movie = None
    if action in {TrackPost.Action.ADD, TrackPost.Action.REPLACE}:
        if (work is None) == (movie is None):
            raise ValidationError("Choose a book or a movie.")
        if _on_track(track, work=work, movie=movie) and action == TrackPost.Action.ADD:
            raise ValidationError("That is already on this track.")
        if action == TrackPost.Action.REPLACE:
            same_book = work is not None and target_work is not None and work.id == target_work.id
            same_movie = movie is not None and target_movie is not None and movie.id == target_movie.id
            if same_book or same_movie:
                raise ValidationError("Choose a different book or movie.")
            if _on_track(track, work=work, movie=movie):
                raise ValidationError("That is already on this track.")
    else:
        work = None
        movie = None
    target = target_movie or target_work
    item = movie or work
    return {
        "action": action,
        "status": TrackPost.Status.OPEN,
        "target_work": target_work,
        "target_movie": target_movie,
        "work": work,
        "movie": movie,
        "target_label": _item_label(target) if target is not None else "",
        "item_label": _item_label(item) if item is not None else "",
    }


@transaction.atomic
def note_create(
    *,
    user,
    track: Track,
    body: str,
    title: str = "",
    action: str = "",
    target_work: Work | None = None,
    target_movie: Movie | None = None,
    work: Work | None = None,
    movie: Movie | None = None,
    parent: TrackPost | None = None,
) -> TrackPost:
    title = (title or "").strip()
    if len(title) > 200:
        raise ValidationError("Keep the title shorter.")
    if parent is not None:
        if parent.track_id != track.id:
            raise ValidationError("That note is not on this track.")
        if title or action:
            raise ValidationError("A reply is just a note.")
        title = ""
        action = ""
        target_work = None
        target_movie = None
        work = None
        movie = None
    return TrackPost.objects.create(
        track=track,
        user=user,
        parent=parent,
        title=title,
        body=_body(body),
        **_suggestion_fields(
            track=track,
            action=action,
            target_work=target_work,
            target_movie=target_movie,
            work=work,
            movie=movie,
        ),
    )


def _current_items(track: Track) -> list[Work | Movie]:
    return [_stop_item(stop) for stop in ordered_stops(track)]


def _apply_suggestion(post: TrackPost) -> None:
    track = post.track
    items = _current_items(track)
    if post.action == TrackPost.Action.ADD:
        item = post.movie or post.work
        if item is None:
            raise ValidationError("That note no longer names a book or a movie.")
        if any(existing.id == item.id and type(existing) is type(item) for existing in items):
            return
        items.append(item)
    elif post.action == TrackPost.Action.REMOVE:
        items = [
            item
            for item in items
            if not (
                (post.target_work_id and isinstance(item, Work) and item.id == post.target_work_id)
                or (post.target_movie_id and isinstance(item, Movie) and item.id == post.target_movie_id)
            )
        ]
    elif post.action == TrackPost.Action.REPLACE:
        item = post.movie or post.work
        if item is None:
            raise ValidationError("That note no longer names a book or a movie.")
        replaced = False
        next_items = []
        for existing in items:
            match = (post.target_work_id and isinstance(existing, Work) and existing.id == post.target_work_id) or (
                post.target_movie_id and isinstance(existing, Movie) and existing.id == post.target_movie_id
            )
            if match:
                next_items.append(item)
                replaced = True
            else:
                next_items.append(existing)
        if not replaced:
            raise ValidationError("That stop is no longer on this track.")
        items = next_items
    else:
        raise ValidationError("That note cannot change the track.")
    _replace_stops(track=track, items=items)
    keep_works = [item.id for item in items if isinstance(item, Work)]
    keep_movies = [item.id for item in items if isinstance(item, Movie)]
    TrackSkip.objects.filter(track=track, work_id__isnull=False).exclude(work_id__in=keep_works).delete()
    TrackSkip.objects.filter(track=track, movie_id__isnull=False).exclude(movie_id__in=keep_movies).delete()
    for follow in TrackFollow.objects.filter(track=track, state=TrackFollow.State.FOLLOWING):
        advance_track(user=follow.user, track=track)


@transaction.atomic
def suggestion_decide(*, user, post: TrackPost, accept: bool) -> TrackPost:
    if not post.action:
        raise ValidationError("That note does not suggest a change.")
    if not can_moderate(user=user, track=post.track):
        raise PermissionDenied("Only the track's keeper can decide this.")
    if post.status != TrackPost.Status.OPEN:
        raise ValidationError("That suggestion is already decided.")
    if accept:
        _apply_suggestion(post)
        post.status = TrackPost.Status.ACCEPTED
    else:
        post.status = TrackPost.Status.DECLINED
    post.save(update_fields=["status", "updated_at"])
    return post


@transaction.atomic
def post_delete(*, user, post: TrackPost) -> None:
    if post.user_id != user.id and not can_moderate(user=user, track=post.track):
        raise PermissionDenied("You can only delete your own notes.")
    post.delete()
