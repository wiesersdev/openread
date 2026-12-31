from django.contrib import admin

from accounts.admin_views import install
from accounts.models import User

install()


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    ordering = ("email",)
    list_display = ("email", "handle", "name", "role", "is_staff", "created_at")
    search_fields = ("email", "handle", "name")
    readonly_fields = ("created_at", "updated_at", "last_login")
    fieldsets = (
        (None, {"fields": ("email",)}),
        ("Profile", {"fields": ("name", "handle", "tagline", "location", "bio", "photo")}),
        ("Languages", {"fields": ("site_language", "reading_languages", "languages", "study_fields")}),
        ("Access", {"fields": ("role", "is_active", "is_staff", "is_superuser", "groups")}),
        ("Dates", {"fields": ("last_login", "created_at", "updated_at")}),
    )
