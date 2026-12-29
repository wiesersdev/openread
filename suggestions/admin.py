from django.contrib import admin

from suggestions.models import Suggestion


@admin.register(Suggestion)
class SuggestionAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "author", "user", "status", "created_at")
    list_filter = ("status", "kind", "difficulty")
    search_fields = ("title", "author", "user__email")
    autocomplete_fields = ("user", "work")
