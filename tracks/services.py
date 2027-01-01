from decimal import Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from bookshelf.models import Reading, Watch
from catalogue.models import Movie, Work
from common.slugs import unique_slug
from tracks.models import Track, TrackFollow, TrackRating, TrackSkip, TrackStop
from tracks.selectors import ordered_stops

StopItem = Work | Movie


@transaction.atomic
def track_create(
    *, owner, title: str, description: str, works: list[Work] | None = None, items: list[StopItem] | None = None
) -> Track:
    track = Track.objects.create(
        owner=owner,
        slug=unique_slug(Track, title),
        title=title.strip(),
        description=description.strip(),
    )
    _replace_stops(track=track, items=items if items is not None else list(works or []))
    return track


@transaction.atomic
def track_update(
    *,
    user,
    track: Track,
    title: str,
    description: str,
    works: list[Work] | None = None,
    items: list[StopItem] | None = None,
    backdrop: str,
    image=None,
    is_public: bool = False,
) -> Track:
    _owned(user, track)
    track.title = title.strip()
    track.description = description.strip()
    track.backdrop = backdrop
    track.is_public = is_public
    fields = ["title", "description", "backdrop", "is_public", "updated_at"]
    if image is not None:
        track.image.save(_picture_name(track, image), image, save=False)
        fields.append("image")
    track.save(update_fields=fields)
    chosen = items if items is not None else list(works or [])
    _replace_stops(track=track, items=chosen)
    keep_works = [item.id for item in chosen if isinstance(item, Work)]
    keep_movies = [item.id for item in chosen if isinstance(item, Movie)]
    TrackSkip.objects.filter(track=track, work_id__isnull=False).exclude(work_id__in=keep_works).delete()
    TrackSkip.objects.filter(track=track, movie_id__isnull=False).exclude(movie_id__in=keep_movies).delete()
    for follow in TrackFollow.objects.filter(track=track, state=TrackFollow.State.FOLLOWING):
        advance_track(user=follow.user, track=track)
    return track


@transaction.atomic
def track_delete(*, user, track: Track) -> None:
    _owned(user, track)
    track.delete()


def _picture_name(track: Track, upload) -> str:
    name = (getattr(upload, "name", "") or "").lower()
    if name.endswith(".png"):
        ext = "png"
    elif name.endswith(".webp"):
        ext = "webp"
    elif name.endswith(".gif"):
        ext = "gif"
    else:
        ext = "jpg"
    return f"{track.slug}.{ext}"


def _owned(user, track: Track) -> None:
    if track.owner_id != user.id:
        raise PermissionDenied("Only the reader who made this track can change it.")


def _replace_stops(*, track: Track, items: list[StopItem]) -> None:
    if len(items) > 100:
        raise ValidationError("A track can hold at most 100 items.")
    seen: set[tuple[str, int]] = set()
    ordered: list[StopItem] = []
    for item in items:
        key = ("movie", item.id) if isinstance(item, Movie) else ("book", item.id)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(item)
    track.stops.all().delete()
    TrackStop.objects.bulk_create(
        [
            TrackStop(
                track=track,
                position=position,
                work=item if isinstance(item, Work) else None,
                movie=item if isinstance(item, Movie) else None,
            )
            for position, item in enumerate(ordered, start=1)
        ]
    )


@transaction.atomic
def follow_set(*, user, track: Track, state: str | None) -> TrackFollow | None:
    if state is None:
        TrackFollow.objects.filter(user=user, track=track).delete()
        return None
    if state not in TrackFollow.State.values:
        raise ValidationError("Choose what to do with this track.")
    now = timezone.now()
    follow, _created = TrackFollow.objects.get_or_create(
        user=user,
        track=track,
        defaults={"state": state},
    )
    follow.state = state
    if state == TrackFollow.State.FOLLOWING and follow.started_at is None:
        follow.started_at = now
    if state == TrackFollow.State.PAUSED:
        follow.paused_at = now
    if state == TrackFollow.State.COMPLETED:
        follow.completed_at = now
    follow.save()
    if state == TrackFollow.State.FOLLOWING:
        advance_track(user=user, track=track)
    return follow


@transaction.atomic
def skip_set(*, user, track: Track, work: Work | None = None, movie: Movie | None = None, reason: str | None) -> None:
    if (work is None) == (movie is None):
        raise ValidationError("Choose a book or a movie on this track.")
    if work is not None and work.id not in set(track.stops.values_list("work_id", flat=True)):
        raise ValidationError("That book is not on this track.")
    if movie is not None and movie.id not in set(track.stops.values_list("movie_id", flat=True)):
        raise ValidationError("That movie is not on this track.")
    lookup = {"user": user, "track": track, "work": work, "movie": movie}
    if reason is None:
        TrackSkip.objects.filter(**lookup).delete()
    else:
        if reason not in TrackSkip.Reason.values:
            raise ValidationError("Choose a reason.")
        TrackSkip.objects.update_or_create(**lookup, defaults={"reason": reason})
    follow = TrackFollow.objects.filter(user=user, track=track).first()
    if follow is not None and follow.state == TrackFollow.State.FOLLOWING:
        advance_track(user=user, track=track)


def _stop_done(*, user, track: Track, stop: TrackStop, skipped_works: set[int], skipped_movies: set[int]) -> bool:
    if stop.work_id:
        if stop.work_id in skipped_works:
            return True
        return Reading.objects.filter(user=user, work_id=stop.work_id, status=Reading.Status.FINISHED).exists()
    if stop.movie_id in skipped_movies:
        return True
    return Watch.objects.filter(user=user, movie_id=stop.movie_id, status=Watch.Status.WATCHED).exists()


@transaction.atomic
def advance_track(*, user, track: Track) -> None:
    """Complete a followed track whose stops are all done, or queue the next item."""
    follow = TrackFollow.objects.filter(user=user, track=track, state=TrackFollow.State.FOLLOWING).first()
    if follow is None:
        return
    stops = ordered_stops(track)
    if not stops:
        return
    skipped_works = set(
        TrackSkip.objects.filter(user=user, track=track, work_id__isnull=False).values_list("work_id", flat=True)
    )
    skipped_movies = set(
        TrackSkip.objects.filter(user=user, track=track, movie_id__isnull=False).values_list("movie_id", flat=True)
    )
    nxt = next(
        (
            stop
            for stop in stops
            if not _stop_done(
                user=user, track=track, stop=stop, skipped_works=skipped_works, skipped_movies=skipped_movies
            )
        ),
        None,
    )
    if nxt is None:
        follow.state = TrackFollow.State.COMPLETED
        follow.completed_at = timezone.now()
        follow.save(update_fields=["state", "completed_at", "updated_at"])
        return
    if nxt.work_id and not Reading.objects.filter(user=user, work_id=nxt.work_id).exists():
        Reading.objects.create(user=user, work_id=nxt.work_id, status=Reading.Status.WANT)
    if nxt.movie_id and not Watch.objects.filter(user=user, movie_id=nxt.movie_id).exists():
        Watch.objects.create(user=user, movie_id=nxt.movie_id, status=Watch.Status.WANT)


def rating_score(raw) -> Decimal:
    try:
        score = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError("Choose a rating from a quarter star to 5.") from exc
    if score not in TrackRating.SCORES:
        raise ValidationError("Choose a rating from a quarter star to 5.")
    return score


def rating_set(*, user, track: Track, score) -> TrackRating:
    score = rating_score(score)
    rating, _created = TrackRating.objects.update_or_create(
        user=user,
        track=track,
        defaults={"score": score},
    )
    return rating


def advance_tracks_containing(*, user, work: Work | None = None, movie: Movie | None = None) -> None:
    follows = TrackFollow.objects.filter(user=user, state=TrackFollow.State.FOLLOWING)
    if work is not None:
        follows = follows.filter(track__stops__work=work)
    elif movie is not None:
        follows = follows.filter(track__stops__movie=movie)
    else:
        return
    track_ids = follows.values_list("track_id", flat=True)
    for track in Track.objects.filter(id__in=track_ids):
        advance_track(user=user, track=track)
