from decimal import ROUND_HALF_UP, Decimal

from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db import connection
from django.db.models import Avg, Count, Exists, Func, OuterRef, Prefetch, Q, TextField, Value

from catalogue.models import Author, Edition, Expression, Work
from catalogue.selectors import search_tsquery, works_for_cards
from tracks.models import Track, TrackFollow, TrackPost, TrackRating, TrackSkip, TrackStop


def public_tracks():
    """Official tracks, and a reader's own track once they make it public."""
    return (
        Track.objects.filter(retired_at__isnull=True)
        .filter(Q(owner__isnull=True) | Q(is_public=True))
        .order_by("position", "title")
    )


def can_view_track(*, track: Track, user) -> bool:
    if track.owner_id is None:
        return True
    if track.is_public:
        return True
    return bool(getattr(user, "is_authenticated", False) and user.id == track.owner_id)


def _stops_with_covers():
    """Stops in order, with only the editions a cover can come from.

    The shelf looks for a stored cover, then a cover URL. The rest of the
    edition rows are the Open Library catalogue and are not needed here.
    """
    covers = Edition.objects.filter(Q(cover__gt="") | Q(cover_source__gt=""))
    expressions = Expression.objects.filter(Exists(covers.filter(expression_id=OuterRef("pk")))).prefetch_related(
        Prefetch("editions", queryset=covers)
    )
    return (
        TrackStop.objects.select_related("work", "movie")
        .prefetch_related(Prefetch("work__expressions", queryset=expressions))
        .order_by("position")
    )


def tracks_for_cards(queryset):
    """Tracks with their stops and covers, ready for the shelf on a card."""
    return queryset.annotate(book_count=Count("stops")).prefetch_related(
        Prefetch("stops", queryset=_stops_with_covers())
    )


def track_with_stops(slug: str) -> Track | None:
    return (
        Track.objects.filter(slug=slug)
        .select_related("owner")
        .prefetch_related(Prefetch("stops", queryset=_stops_with_covers()))
        .first()
    )


def ordered_stops(track: Track) -> list[TrackStop]:
    return list(track.stops.select_related("work", "movie").order_by("position"))


def ordered_works(track: Track) -> list[Work]:
    ids = [stop.work_id for stop in ordered_stops(track) if stop.work_id]
    if not ids:
        return []
    found = {work.id: work for work in works_for_cards().filter(id__in=ids)}
    return [found[work_id] for work_id in ids if work_id in found]


def stop_token(stop: TrackStop) -> str:
    if stop.movie_id:
        return f"movie:{stop.movie.slug}"
    return f"book:{stop.work.slug}"


def progress_summary(*, user, tracks) -> dict[int, tuple[int, int, int | None]]:
    """Done, total, and the next stop id for each track. The items themselves stay unloaded."""
    from bookshelf.models import Reading, Watch

    track_ids = [track.id for track in tracks]
    if not track_ids:
        return {}
    by_track: dict[int, list[tuple[int, int | None, int | None]]] = {track_id: [] for track_id in track_ids}
    work_ids: set[int] = set()
    movie_ids: set[int] = set()
    stops = (
        TrackStop.objects.filter(track_id__in=track_ids)
        .order_by("track_id", "position")
        .values_list("id", "track_id", "work_id", "movie_id")
    )
    for stop_id, track_id, work_id, movie_id in stops:
        by_track[track_id].append((stop_id, work_id, movie_id))
        if work_id:
            work_ids.add(work_id)
        if movie_id:
            movie_ids.add(movie_id)
    skipped_works = set(
        TrackSkip.objects.filter(user=user, track_id__in=track_ids, work_id__isnull=False).values_list(
            "track_id", "work_id"
        )
    )
    skipped_movies = set(
        TrackSkip.objects.filter(user=user, track_id__in=track_ids, movie_id__isnull=False).values_list(
            "track_id", "movie_id"
        )
    )
    finished_works: set[int] = set()
    watched: set[int] = set()
    if work_ids:
        finished_works = set(
            Reading.objects.filter(
                user=user,
                work_id__in=work_ids,
                status=Reading.Status.FINISHED,
            ).values_list("work_id", flat=True)
        )
    if movie_ids:
        watched = set(
            Watch.objects.filter(
                user=user,
                movie_id__in=movie_ids,
                status=Watch.Status.WATCHED,
            ).values_list("movie_id", flat=True)
        )
    summary = {}
    for track_id, rows in by_track.items():
        done = 0
        nxt = None
        for stop_id, work_id, movie_id in rows:
            finished = (work_id and work_id in finished_works) or (movie_id and movie_id in watched)
            skipped = (work_id and (track_id, work_id) in skipped_works) or (
                movie_id and (track_id, movie_id) in skipped_movies
            )
            if finished or skipped:
                done += 1
            elif nxt is None:
                nxt = stop_id
        summary[track_id] = (done, len(rows), nxt)
    return summary


def progress_for(*, user, track: Track) -> tuple[int, int, TrackStop | None]:
    """How many stops are done, how many there are, and the next one."""
    done, total, nxt_id = progress_summary(user=user, tracks=[track]).get(track.id, (0, 0, None))
    nxt = TrackStop.objects.select_related("work", "movie").filter(pk=nxt_id).first() if nxt_id else None
    return done, total, nxt


def follow_for(*, user, track: Track) -> TrackFollow | None:
    if not user.is_authenticated:
        return None
    return TrackFollow.objects.filter(user=user, track=track).first()


def rating_for(*, user, track: Track) -> TrackRating | None:
    if not user.is_authenticated:
        return None
    return TrackRating.objects.filter(user=user, track=track).first()


def rating_label(value) -> str:
    """A score as 4.0, 4.5, or 4.25."""
    if value is None:
        return ""
    number = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    text = f"{number:.2f}".rstrip("0")
    return f"{text}0" if text.endswith(".") else text


def rating_stars(score) -> list[dict]:
    """Fill for each of five stars, plus the quarter scores that belong to it."""
    value = Decimal(str(score or 0))
    stars = []
    for index in range(1, 6):
        filled = max(Decimal("0"), min(Decimal("1"), value - (index - 1)))
        stars.append(
            {
                "fill": int((filled * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
                "quarters": [f"{(Decimal(index - 1) + Decimal('0.25') * quarter):.2f}" for quarter in range(1, 5)],
            }
        )
    return stars


def rating_summaries(tracks) -> dict[int, tuple[float, int]]:
    """Average score and how many readers rated each track."""
    track_ids = [track.id for track in tracks]
    if not track_ids:
        return {}
    rows = (
        TrackRating.objects.filter(track_id__in=track_ids)
        .values("track_id")
        .annotate(average=Avg("score"), total=Count("id"))
    )
    return {row["track_id"]: (float(row["average"]), int(row["total"])) for row in rows}


def mark_track_cards(*, user, tracks):
    """Attach rating, follow state, and progress so a card can show them."""
    tracks = list(tracks)
    ratings = rating_summaries(tracks)
    follows = {}
    progress = {}
    if getattr(user, "is_authenticated", False):
        track_ids = [track.id for track in tracks]
        follows = {follow.track_id: follow for follow in TrackFollow.objects.filter(user=user, track_id__in=track_ids)}
        progress = progress_summary(user=user, tracks=tracks)
    for track in tracks:
        average, count = ratings.get(track.id, (None, 0))
        track.rating_average = average
        track.rating_count = count
        track.rating_label = rating_label(average)
        follow = follows.get(track.id)
        done, total, _nxt = progress.get(track.id, (0, 0, None))
        track.card_done = done
        track.card_total = total
        track.card_show_progress = False
        track.card_status = ""
        if follow is not None:
            finished = follow.state == TrackFollow.State.COMPLETED
            track.card_status = "Finished" if finished else follow.get_state_display()
            track.card_show_progress = follow.state != TrackFollow.State.SAVED
            if finished and total:
                track.card_done = total
        elif getattr(user, "is_authenticated", False) and track.owner_id == user.id:
            track.card_status = "Made by you"
            track.card_show_progress = bool(total)
    return tracks


def skipped_keys(*, user, track: Track) -> set[tuple[str, int]]:
    if not user.is_authenticated:
        return set()
    keys = set()
    for work_id, movie_id in TrackSkip.objects.filter(user=user, track=track).values_list("work_id", "movie_id"):
        if work_id:
            keys.add(("book", work_id))
        if movie_id:
            keys.add(("movie", movie_id))
    return keys


def follows_in(*, track: Track, states: list[str]):
    return TrackFollow.objects.filter(track=track, state__in=states).select_related("user").order_by("-updated_at")


def posts_for(*, track: Track):
    posts = list(
        TrackPost.objects.filter(track=track)
        .select_related("user", "work", "movie", "target_work", "target_movie", "parent", "parent__user")
        .order_by("created_at")
    )
    children: dict[int, list[TrackPost]] = {}
    roots = []
    for post in posts:
        if post.parent_id is None:
            roots.append(post)
        else:
            children.setdefault(post.parent_id, []).append(post)
    for root in roots:
        root.thread = _thread(root.id, children)
    roots.reverse()
    return roots


def thread_for(*, post: TrackPost) -> list[TrackPost]:
    posts = list(
        TrackPost.objects.filter(track_id=post.track_id)
        .select_related("user", "parent", "parent__user")
        .order_by("created_at")
    )
    children: dict[int, list[TrackPost]] = {}
    for row in posts:
        if row.parent_id is not None:
            children.setdefault(row.parent_id, []).append(row)
    return _thread(post.thread_root().id, children)


def _thread(root_id: int, children: dict[int, list[TrackPost]]) -> list[TrackPost]:
    found = []
    queue = list(children.get(root_id, []))
    while queue:
        post = queue.pop(0)
        found.append(post)
        queue.extend(children.get(post.id, []))
    found.sort(key=lambda row: (row.created_at, row.id))
    return found


def skipped_ids(*, user, track: Track) -> set[int]:
    """Work ids skipped on this track. Kept for callers that still speak in books."""
    if not user.is_authenticated:
        return set()
    return set(
        TrackSkip.objects.filter(user=user, track=track, work_id__isnull=False).values_list("work_id", flat=True)
    )


class _ArrayToString(Func):
    """array_to_string so a search word can match inside a tag."""

    function = "array_to_string"
    output_field = TextField()


def _track_word(word: str) -> Q:
    clauses = [
        Q(title__icontains=word),
        Q(tagline__icontains=word),
        Q(description__icontains=word),
        Q(_tag_text__icontains=word),
        Q(stops__movie__title__icontains=word),
        Q(stops__movie__director__icontains=word),
    ]
    tsq = search_tsquery(word)
    if tsq:
        # Titles and author names are the large tables. The track's own text is not.
        query = SearchQuery(tsq, config="simple", search_type="raw")
        title = Expression.objects.annotate(search=SearchVector("title", config="simple")).filter(
            search=query, work__stops__track_id=OuterRef("pk")
        )
        author = Author.objects.annotate(search=SearchVector("name", config="simple")).filter(
            search=query, works__stops__track_id=OuterRef("pk")
        )
        clauses.extend((Q(Exists(title)), Q(Exists(author))))
    return Q(*clauses, _connector=Q.OR)


def matching_tracks(*, tags: list[str], words: list[str]):
    """Public tracks that have every chosen tag, and every word in the search."""
    found = public_tracks()
    for tag in tags:
        found = found.filter(tags__contains=[tag])
    words = [word for word in words if word]
    if not words:
        return found
    found = found.annotate(_tag_text=_ArrayToString("tags", Value(" ")))
    for word in words:
        found = found.filter(_track_word(word))
    return found.distinct()


def public_tag_counts(selected: list[str]) -> list[tuple[str, int]]:
    """Tags still on the public tracks the chosen tags leave, most used first."""
    clauses = ["retired_at IS NULL", "(owner_id IS NULL OR is_public)"]
    params: list = []
    for tag in selected:
        clauses.append("tags @> %s::varchar[]")
        params.append([tag])
    exclude = ""
    if selected:
        exclude = "WHERE tag <> ALL(%s::varchar[])"
        params.append(selected)
    sql = f"""
        SELECT tag, count(*)::int
        FROM (
            SELECT unnest(tags) AS tag
            FROM tracks
            WHERE {" AND ".join(clauses)}
        ) offered
        {exclude}
        GROUP BY tag
        ORDER BY count(*) DESC, lower(tag)
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return [(row[0], row[1]) for row in cursor.fetchall()]
