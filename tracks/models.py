from decimal import Decimal

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.urls import reverse

from common.models import TimeStampedModel

RATING_SCORES = tuple(Decimal("0.25") * step for step in range(1, 21))


class Track(TimeStampedModel):
    """A reading track. Ours have no owner. A reader's own track stays private until they make it public."""

    slug = models.SlugField(max_length=120, unique=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="tracks",
    )
    title = models.CharField(max_length=120)
    tagline = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    tags = ArrayField(models.CharField(max_length=100), default=list, blank=True)
    image = models.ImageField(upload_to="track_covers/", max_length=255, blank=True)
    backdrop = models.CharField(max_length=20, blank=True, default="")
    source_label = models.CharField(max_length=200, blank=True)
    source_url = models.URLField(blank=True)
    position = models.IntegerField(default=0)
    retired_at = models.DateTimeField(null=True, blank=True)
    is_public = models.BooleanField(default=False)

    class Meta:
        db_table = "tracks"
        ordering = ["position", "title"]
        indexes = [
            GinIndex(fields=["tags"], name="tracks_tags_gin"),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("tracks:detail", kwargs={"slug": self.slug})

    @property
    def is_retired(self) -> bool:
        return self.retired_at is not None

    @property
    def is_listed(self) -> bool:
        return self.owner_id is None or self.is_public


class TrackStop(models.Model):
    """One book or movie on a track, in order."""

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="stops")
    position = models.PositiveIntegerField()
    work = models.ForeignKey("catalogue.Work", on_delete=models.CASCADE, related_name="stops", null=True, blank=True)
    movie = models.ForeignKey("catalogue.Movie", on_delete=models.CASCADE, related_name="stops", null=True, blank=True)
    canon_window = models.CharField(max_length=200, blank=True)
    note = models.TextField(blank=True)

    class Meta:
        db_table = "track_stops"
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["track", "position"], name="track_stop_position"),
            models.UniqueConstraint(
                fields=["track", "work"],
                condition=models.Q(work__isnull=False),
                name="track_stop_work_once",
            ),
            models.UniqueConstraint(
                fields=["track", "movie"],
                condition=models.Q(movie__isnull=False),
                name="track_stop_movie_once",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(work__isnull=False, movie__isnull=True) | models.Q(work__isnull=True, movie__isnull=False)
                ),
                name="track_stop_book_or_movie",
            ),
        ]

    @property
    def is_movie(self) -> bool:
        return self.movie_id is not None


class TrackTranslation(TimeStampedModel):
    """A track's title, tagline and description in a language other than English."""

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="translations")
    language = models.CharField(max_length=20)
    title = models.CharField(max_length=120)
    tagline = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        db_table = "track_translations"
        constraints = [
            models.UniqueConstraint(fields=["track", "language"], name="track_translation_per_language"),
        ]


class TrackStopTranslation(TimeStampedModel):
    """A stop's note in a language other than English. Keyed by work, so reordering keeps it."""

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="stop_translations")
    work = models.ForeignKey(
        "catalogue.Work", on_delete=models.CASCADE, related_name="stop_translations", null=True, blank=True
    )
    movie = models.ForeignKey(
        "catalogue.Movie", on_delete=models.CASCADE, related_name="stop_translations", null=True, blank=True
    )
    language = models.CharField(max_length=20)
    note = models.TextField()

    class Meta:
        db_table = "track_stop_translations"
        constraints = [
            models.UniqueConstraint(
                fields=["track", "work", "language"],
                condition=models.Q(work__isnull=False),
                name="track_stop_translation_once",
            ),
            models.UniqueConstraint(
                fields=["track", "movie", "language"],
                condition=models.Q(movie__isnull=False),
                name="track_stop_movie_translation_once",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(work__isnull=False, movie__isnull=True) | models.Q(work__isnull=True, movie__isnull=False)
                ),
                name="track_stop_translation_book_or_movie",
            ),
        ]


class TrackFollow(TimeStampedModel):
    """A track a reader keeps. How far they are is derived from statuses and skips."""

    class State(models.TextChoices):
        SAVED = "saved", "Saved"
        FOLLOWING = "following", "Following"
        PAUSED = "paused", "Paused"
        COMPLETED = "completed", "Completed"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="track_follows")
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="follows")
    state = models.CharField(max_length=10, choices=State.choices)
    started_at = models.DateTimeField(null=True, blank=True)
    paused_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "track_follows"
        constraints = [
            models.UniqueConstraint(fields=["user", "track"], name="track_follow_once"),
            models.CheckConstraint(
                condition=models.Q(state__in=["saved", "following", "paused", "completed"]),
                name="track_follow_state_known",
            ),
        ]


class TrackSkip(models.Model):
    """A work skipped on one track. It still counts on the reader's other tracks."""

    class Reason(models.TextChoices):
        KNOW_IT = "know-it", "I already know it"
        NO_COPY = "no-copy", "I can't get a copy"
        NOT_USEFUL = "not-useful", "Not useful for me"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="track_skips")
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="skips")
    work = models.ForeignKey("catalogue.Work", on_delete=models.CASCADE, related_name="skips", null=True, blank=True)
    movie = models.ForeignKey("catalogue.Movie", on_delete=models.CASCADE, related_name="skips", null=True, blank=True)
    reason = models.CharField(max_length=20, choices=Reason.choices, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "track_skips"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "track", "work"],
                condition=models.Q(work__isnull=False),
                name="track_skip_once",
            ),
            models.UniqueConstraint(
                fields=["user", "track", "movie"],
                condition=models.Q(movie__isnull=False),
                name="track_skip_movie_once",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(work__isnull=False, movie__isnull=True) | models.Q(work__isnull=True, movie__isnull=False)
                ),
                name="track_skip_book_or_movie",
            ),
            models.CheckConstraint(
                condition=models.Q(reason="") | models.Q(reason__in=["know-it", "no-copy", "not-useful"]),
                name="track_skip_reason_known",
            ),
        ]


class TrackRating(TimeStampedModel):
    """One reader's score for a track, from a quarter star to 5, in quarter steps."""

    SCORES = RATING_SCORES

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="track_ratings")
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="ratings")
    score = models.DecimalField(max_digits=3, decimal_places=2)

    class Meta:
        db_table = "track_ratings"
        constraints = [
            models.UniqueConstraint(fields=["user", "track"], name="track_rating_once"),
            models.CheckConstraint(
                condition=models.Q(score__in=RATING_SCORES),
                name="track_rating_score_known",
            ),
        ]


class TrackPost(TimeStampedModel):
    """A note on a track. It can carry a suggested change to the list."""

    class Action(models.TextChoices):
        ADD = "add", "Add"
        REPLACE = "replace", "Replace"
        REMOVE = "remove", "Remove"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="posts")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="track_posts")
    parent = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="replies")
    title = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    action = models.CharField(max_length=20, choices=Action.choices, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, blank=True)
    target_work = models.ForeignKey(
        "catalogue.Work", on_delete=models.SET_NULL, null=True, blank=True, related_name="track_proposal_targets"
    )
    target_movie = models.ForeignKey(
        "catalogue.Movie", on_delete=models.SET_NULL, null=True, blank=True, related_name="track_proposal_targets"
    )
    work = models.ForeignKey(
        "catalogue.Work", on_delete=models.SET_NULL, null=True, blank=True, related_name="track_proposals"
    )
    movie = models.ForeignKey(
        "catalogue.Movie", on_delete=models.SET_NULL, null=True, blank=True, related_name="track_proposals"
    )
    target_label = models.CharField(max_length=200, blank=True)
    item_label = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "track_posts"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(action="") | models.Q(action__in=["add", "replace", "remove"]),
                name="track_post_action_known",
            ),
            models.CheckConstraint(
                condition=models.Q(status="") | models.Q(status__in=["open", "accepted", "declined"]),
                name="track_post_status_known",
            ),
        ]

    def __str__(self) -> str:
        return self.title or self.body[:40]

    def get_absolute_url(self) -> str:
        root = self.thread_root()
        if root.is_long:
            url = reverse("tracks:note", kwargs={"slug": self.track.slug, "post_id": root.id})
            return f"{url}#note-{self.id}" if self.parent_id else url
        return f"{self.track.get_absolute_url()}#note-{self.id}"

    def thread_root(self) -> "TrackPost":
        post = self
        seen = {post.id}
        while post.parent_id and post.parent_id not in seen:
            seen.add(post.parent_id)
            post = post.parent
        return post

    @property
    def is_reply(self) -> bool:
        return self.parent_id is not None

    @property
    def is_long(self) -> bool:
        return not self.parent_id and (bool(self.title) or len(self.body) > 480)

    @property
    def is_suggestion(self) -> bool:
        return bool(self.action)
