from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.urls import reverse

from common.models import TimeStampedModel


class Author(TimeStampedModel):
    """Someone who wrote works. The name here is the English one."""

    slug = models.SlugField(max_length=200, unique=True)
    name = models.CharField(max_length=200, db_index=True)
    wikidata = models.CharField(max_length=20, unique=True, null=True, blank=True)

    class Meta:
        db_table = "authors"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("catalogue:author", kwargs={"slug": self.slug})


class AuthorName(models.Model):
    """An author's name in one language. "ru": "Лев Толстой"."""

    author = models.ForeignKey(Author, on_delete=models.CASCADE, related_name="names")
    language = models.CharField(max_length=20)
    name = models.CharField(max_length=200)

    class Meta:
        db_table = "author_names"
        constraints = [
            models.UniqueConstraint(fields=["author", "language"], name="author_name_per_language"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.language})"


class Work(TimeStampedModel):
    """A book as its author made it, in any language or print. The site calls these books."""

    class Difficulty(models.TextChoices):
        APPROACHABLE = "approachable", "Approachable"
        CHALLENGING = "challenging", "Challenging"
        DEMANDING = "demanding", "Demanding"

    class Source(models.TextChoices):
        CATALOGUE = "catalogue", "Catalogue"
        SUGGESTION = "suggestion", "Suggestion"
        OPENLIBRARY = "openlibrary", "Open Library"
        DATASET = "dataset", "Dataset"

    slug = models.SlugField(max_length=200, unique=True)
    year = models.IntegerField(null=True, blank=True)
    is_year_approximate = models.BooleanField(default=False)
    url = models.URLField(blank=True)
    difficulty = models.CharField(max_length=20, choices=Difficulty.choices, blank=True)
    is_curated = models.BooleanField(default=False)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.CATALOGUE)
    ol_work = models.CharField(max_length=20, unique=True, null=True, blank=True)
    other_ol_works = ArrayField(models.CharField(max_length=20), default=list, blank=True)
    wikidata = models.CharField(max_length=20, unique=True, null=True, blank=True)
    categories = ArrayField(models.CharField(max_length=100), default=list, blank=True)
    identified_at = models.DateTimeField(null=True, blank=True)
    authors = models.ManyToManyField(Author, through="WorkAuthor", related_name="works")

    class Meta:
        db_table = "works"
        indexes = [
            GinIndex(fields=["categories"], name="works_categories_gin"),
            models.Index(fields=["-is_curated", "slug"], name="works_curated_slug"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(difficulty="")
                | models.Q(difficulty__in=["approachable", "challenging", "demanding"]),
                name="works_difficulty_known",
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=["catalogue", "suggestion", "openlibrary", "dataset"]),
                name="works_source_known",
            ),
        ]

    def __str__(self) -> str:
        return self.slug

    def get_absolute_url(self) -> str:
        return reverse("catalogue:book", kwargs={"slug": self.slug})


class Movie(TimeStampedModel):
    """A film. Readers watch movies, and a track can mix them with books."""

    slug = models.SlugField(max_length=200, unique=True)
    title = models.CharField(max_length=500)
    director = models.CharField(max_length=300, blank=True)
    year = models.IntegerField(null=True, blank=True)
    overview = models.TextField(blank=True)
    poster = models.ImageField(upload_to="movie_posters/", max_length=255, blank=True)
    poster_source = models.TextField(blank=True)
    wikidata = models.CharField(max_length=20, unique=True, null=True, blank=True)

    class Meta:
        db_table = "movies"
        ordering = ["title", "year"]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("catalogue:movie", kwargs={"slug": self.slug})

    @property
    def cover_url(self) -> str:
        if self.poster:
            return self.poster.url
        return self.poster_source


class WorkAuthor(models.Model):
    """Who wrote a work, in the order they're named on it."""

    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="work_authors")
    author = models.ForeignKey(Author, on_delete=models.CASCADE, related_name="work_authors")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "work_authors"
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["work", "author"], name="work_author_once"),
        ]


class Expression(TimeStampedModel):
    """One text of a work in one language, with its own title."""

    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="expressions")
    language = models.CharField(max_length=20)
    title = models.CharField(max_length=500, blank=True, db_index=True)
    is_original = models.BooleanField(default=False)
    year = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "expressions"
        constraints = [
            models.UniqueConstraint(fields=["work", "language"], name="expression_per_language"),
            models.UniqueConstraint(
                fields=["work"],
                condition=models.Q(is_original=True),
                name="one_original_expression",
            ),
        ]

    def __str__(self) -> str:
        return self.title or f"{self.work_id} ({self.language})"


class Edition(TimeStampedModel):
    """One publication of an expression. A cover lives on an edition without an ISBN."""

    expression = models.ForeignKey(Expression, on_delete=models.CASCADE, related_name="editions")
    isbn = models.CharField(max_length=13, unique=True, null=True, blank=True)
    ol_edition = models.CharField(max_length=20, unique=True, null=True, blank=True)
    publisher = models.CharField(max_length=300, blank=True)
    year = models.IntegerField(null=True, blank=True)
    cover = models.ImageField(upload_to="book_covers/", max_length=255, blank=True)
    cover_source = models.TextField(blank=True)

    class Meta:
        db_table = "editions"
        ordering = ["-year", "publisher"]

    def __str__(self) -> str:
        return self.isbn or self.publisher or f"Edition {self.pk}"
