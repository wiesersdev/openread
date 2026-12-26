from django.contrib import admin

from tracks.models import Track, TrackFollow, TrackStop


class TrackStopInline(admin.TabularInline):
    model = TrackStop
    extra = 0
    autocomplete_fields = ("work", "movie")


@admin.register(Track)
class TrackAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "owner", "position", "retired_at")
    list_filter = ("retired_at",)
    search_fields = ("title", "slug")
    autocomplete_fields = ("owner",)
    inlines = [TrackStopInline]


@admin.register(TrackFollow)
class TrackFollowAdmin(admin.ModelAdmin):
    list_display = ("user", "track", "state")
    list_filter = ("state",)
    autocomplete_fields = ("user", "track")
