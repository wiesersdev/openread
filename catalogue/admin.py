from django.contrib import admin

from catalogue.admin_views import install
from catalogue.models import Author, AuthorName, Edition, Expression, Movie, Work, WorkAuthor

install()


class AuthorNameInline(admin.TabularInline):
    model = AuthorName
    extra = 0


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "wikidata")
    search_fields = ("name", "slug")
    inlines = [AuthorNameInline]
    prepopulated_fields = {"slug": ("name",)}


class WorkAuthorInline(admin.TabularInline):
    model = WorkAuthor
    extra = 0
    autocomplete_fields = ("author",)


class ExpressionInline(admin.TabularInline):
    model = Expression
    extra = 0


@admin.register(Work)
class WorkAdmin(admin.ModelAdmin):
    list_display = ("slug", "year", "is_curated", "source", "difficulty")
    list_filter = ("is_curated", "source", "difficulty")
    search_fields = ("slug", "expressions__title", "ol_work")
    inlines = [WorkAuthorInline, ExpressionInline]


class EditionInline(admin.TabularInline):
    model = Edition
    extra = 0


@admin.register(Expression)
class ExpressionAdmin(admin.ModelAdmin):
    list_display = ("title", "language", "is_original", "work")
    list_filter = ("language", "is_original")
    search_fields = ("title",)
    autocomplete_fields = ("work",)
    inlines = [EditionInline]


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ("title", "director", "year", "slug", "wikidata")
    search_fields = ("title", "director", "slug", "wikidata")
