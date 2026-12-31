from django.conf import settings
from django.contrib.postgres.fields import ArrayField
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


class LogField(TimeStampedModel):
    """A fact a reader can record. Built-in fields have no owner. The key stays put when the label changes."""

    class Scope(models.TextChoices):
        BOOK = "book", "Book"
        MOVIE = "movie", "Movie"
        BOTH = "both", "Book and movie"

    class Type(models.TextChoices):
        TEXT = "text", "Short text"
        NOTE = "note", "Note"
        NUMBER = "number", "Number"
        DATE = "date", "Date"
        RATING = "rating", "Rating"
        FLAG = "flag", "Yes or no"
        CHOICE = "choice", "One choice"
        CHOICES = "choices", "Several choices"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="log_fields",
    )
    key = models.SlugField(max_length=60)
    scope = models.CharField(max_length=10, choices=Scope.choices)
    field_type = models.CharField(max_length=10, choices=Type.choices)
    label = models.CharField(max_length=80)
    unit = models.CharField(max_length=20, blank=True)
    choices = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "log_fields"
        constraints = [
            models.UniqueConstraint(
                fields=["key"],
                condition=models.Q(user__isnull=True),
                name="log_field_builtin_key",
            ),
            models.UniqueConstraint(
                fields=["user", "key"],
                condition=models.Q(user__isnull=False),
                name="log_field_user_key",
            ),
            models.CheckConstraint(
                condition=models.Q(scope__in=["book", "movie", "both"]),
                name="log_field_scope_known",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    field_type__in=["text", "note", "number", "date", "rating", "flag", "choice", "choices"]
                ),
                name="log_field_type_known",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def is_builtin(self) -> bool:
        return self.user_id is None

    def fits(self, scope: str) -> bool:
        return self.scope in {scope, self.Scope.BOTH}


class LogTemplate(TimeStampedModel):
    """A named set of fields. Starter templates have no owner."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="log_templates",
    )
    key = models.SlugField(max_length=60)
    name = models.CharField(max_length=80)
    blurb = models.CharField(max_length=200, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "log_templates"
        ordering = ["position", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["key"],
                condition=models.Q(user__isnull=True),
                name="log_template_builtin_key",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class LogTemplateField(models.Model):
    """One field on a template, for books or for movies."""

    template = models.ForeignKey(LogTemplate, on_delete=models.CASCADE, related_name="fields")
    field = models.ForeignKey(LogField, on_delete=models.CASCADE, related_name="template_fields")
    scope = models.CharField(max_length=10)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "log_template_fields"
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["template", "field", "scope"], name="log_template_field_once"),
            models.CheckConstraint(
                condition=models.Q(scope__in=["book", "movie"]),
                name="log_template_field_scope_known",
            ),
        ]


class ReaderLog(TimeStampedModel):
    """The templates a reader last applied. The visible fields live on ReaderLogField."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reader_log")
    book_template = models.ForeignKey(
        LogTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="book_readers"
    )
    movie_template = models.ForeignKey(
        LogTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="movie_readers"
    )

    class Meta:
        db_table = "reader_logs"


class ReaderLogField(models.Model):
    """A field the reader currently sees on a book or movie log."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reader_log_fields")
    field = models.ForeignKey(LogField, on_delete=models.CASCADE, related_name="reader_fields")
    scope = models.CharField(max_length=10)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "reader_log_fields"
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "field", "scope"], name="reader_log_field_once"),
            models.CheckConstraint(
                condition=models.Q(scope__in=["book", "movie"]),
                name="reader_log_field_scope_known",
            ),
        ]


class LogValue(TimeStampedModel):
    """One reader's value for one field on one book or movie. Hidden fields keep their values."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="log_values")
    work = models.ForeignKey(
        "catalogue.Work", null=True, blank=True, on_delete=models.CASCADE, related_name="log_values"
    )
    movie = models.ForeignKey(
        "catalogue.Movie", null=True, blank=True, on_delete=models.CASCADE, related_name="log_values"
    )
    field = models.ForeignKey(LogField, on_delete=models.CASCADE, related_name="values")
    text_value = models.TextField(blank=True)
    number_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    date_value = models.DateField(null=True, blank=True)
    flag_value = models.BooleanField(null=True, blank=True)
    choices_value = ArrayField(models.CharField(max_length=40), default=list, blank=True)

    class Meta:
        db_table = "log_values"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "work", "field"],
                condition=models.Q(work__isnull=False),
                name="log_value_book_once",
            ),
            models.UniqueConstraint(
                fields=["user", "movie", "field"],
                condition=models.Q(movie__isnull=False),
                name="log_value_movie_once",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(work__isnull=False, movie__isnull=True) | models.Q(work__isnull=True, movie__isnull=False)
                ),
                name="log_value_book_or_movie",
            ),
        ]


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
