from django.conf import settings
from django.db import models

from common.models import TimeStampedModel


class Reading(TimeStampedModel):
    """Where a reader is with a work, whatever language or edition they have."""

    class Status(models.TextChoices):
        WANT = "want", "Want to read"
        READING = "reading", "Reading"
        PAUSED = "paused", "Paused"
        FINISHED = "finished", "Finished"
        STOPPED = "stopped", "Stopped"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="readings")
    work = models.ForeignKey("catalogue.Work", on_delete=models.CASCADE, related_name="readings")
    status = models.CharField(max_length=10, choices=Status.choices)
    started_on = models.DateField(null=True, blank=True)
    finished_on = models.DateField(null=True, blank=True)
    progress = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = "readings"
        constraints = [
            models.UniqueConstraint(fields=["user", "work"], name="one_status_per_book"),
            models.CheckConstraint(
                condition=models.Q(status__in=["want", "reading", "paused", "finished", "stopped"]),
                name="readings_status_known",
            ),
            models.CheckConstraint(
                condition=models.Q(progress__isnull=True) | models.Q(progress__gte=0, progress__lte=100),
                name="readings_progress_percent",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} {self.status} {self.work_id}"


class Watch(TimeStampedModel):
    """Where a reader is with a movie."""

    class Status(models.TextChoices):
        WANT = "want", "Want to watch"
        WATCHING = "watching", "Watching"
        PAUSED = "paused", "Paused"
        WATCHED = "watched", "Watched"
        STOPPED = "stopped", "Stopped"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="watches")
    movie = models.ForeignKey("catalogue.Movie", on_delete=models.CASCADE, related_name="watches")
    status = models.CharField(max_length=10, choices=Status.choices)
    started_on = models.DateField(null=True, blank=True)
    finished_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "watches"
        constraints = [
            models.UniqueConstraint(fields=["user", "movie"], name="one_status_per_movie"),
            models.CheckConstraint(
                condition=models.Q(status__in=["want", "watching", "paused", "watched", "stopped"]),
                name="watches_status_known",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} {self.status} {self.movie_id}"


class OwnedWork(models.Model):
    """A copy the reader owns, apart from where they are with reading it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_works")
    work = models.ForeignKey("catalogue.Work", on_delete=models.CASCADE, related_name="owned_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "owned_works"
        constraints = [
            models.UniqueConstraint(fields=["user", "work"], name="owned_work_once"),
        ]
