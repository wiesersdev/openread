from django.conf import settings
from django.db import models

from common.models import TimeStampedModel


class Suggestion(TimeStampedModel):
    """A book or movie a reader asked us to add. An admin approves it, or rejects it."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class Kind(models.TextChoices):
        BOOK = "book", "Book"
        MOVIE = "movie", "Movie"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="suggestions")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.BOOK)
    title = models.CharField(max_length=300)
    author = models.CharField(max_length=200, blank=True)
    year = models.IntegerField(null=True, blank=True)
    url = models.URLField(blank=True)
    note = models.TextField(blank=True)
    difficulty = models.CharField(max_length=20, default="challenging")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reason = models.TextField(blank=True)
    work = models.ForeignKey(
        "catalogue.Work",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="suggestions",
    )
    movie = models.ForeignKey(
        "catalogue.Movie",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="suggestions",
    )
    ol_work = models.CharField(max_length=20, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "suggestions"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "approved", "rejected"]),
                name="suggestions_status_known",
            ),
            models.CheckConstraint(
                condition=models.Q(difficulty__in=["approachable", "challenging", "demanding"]),
                name="suggestions_difficulty_known",
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=["book", "movie"]),
                name="suggestions_kind_known",
            ),
        ]

    @property
    def credit(self) -> str:
        return self.author

    def __str__(self) -> str:
        return self.title
