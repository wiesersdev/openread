from django.contrib import admin

from tracks.models import Track, TrackFollow, TrackPost, TrackRating, TrackStop


class TrackStopInline(admin.TabularInline):
    model = TrackStop
    extra = 0
    autocomplete_fields = ("work", "movie")


@admin.register(Track)
class TrackAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "owner", "is_public", "position", "retired_at")
    list_filter = ("is_public", "retired_at")
    search_fields = ("title", "slug")
    autocomplete_fields = ("owner",)
    inlines = [TrackStopInline]


@admin.register(TrackFollow)
class TrackFollowAdmin(admin.ModelAdmin):
    list_display = ("user", "track", "state")
    list_filter = ("state",)
    autocomplete_fields = ("user", "track")


@admin.register(TrackRating)
class TrackRatingAdmin(admin.ModelAdmin):
    list_display = ("user", "track", "score", "updated_at")
    list_filter = ("score",)
    autocomplete_fields = ("user", "track")


@admin.register(TrackPost)
class TrackPostAdmin(admin.ModelAdmin):
    list_display = ("track", "user", "parent", "action", "status", "created_at")
    list_filter = ("action", "status")
    search_fields = ("title", "body", "track__title", "user__name")
    autocomplete_fields = ("user", "track", "parent", "work", "movie", "target_work", "target_movie")
