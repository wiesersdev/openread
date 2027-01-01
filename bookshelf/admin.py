from django.contrib import admin

from bookshelf.models import LogField, LogTemplate, LogValue, OwnedWork, Reading, Watch


@admin.register(Reading)
class ReadingAdmin(admin.ModelAdmin):
    list_display = ("user", "work", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("user__email", "user__handle", "work__slug")
    autocomplete_fields = ("user", "work")


@admin.register(Watch)
class WatchAdmin(admin.ModelAdmin):
    list_display = ("user", "movie", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("user__email", "user__handle", "movie__title", "movie__slug")
    autocomplete_fields = ("user", "movie")


@admin.register(OwnedWork)
class OwnedWorkAdmin(admin.ModelAdmin):
    list_display = ("user", "work", "created_at")
    autocomplete_fields = ("user", "work")


@admin.register(LogField)
class LogFieldAdmin(admin.ModelAdmin):
    list_display = ("label", "key", "scope", "field_type", "user", "archived_at")
    list_filter = ("scope", "field_type")
    search_fields = ("label", "key")


@admin.register(LogTemplate)
class LogTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "key", "user", "position")


@admin.register(LogValue)
class LogValueAdmin(admin.ModelAdmin):
    list_display = ("user", "field", "work", "movie", "updated_at")
    autocomplete_fields = ("user", "field", "work", "movie")
