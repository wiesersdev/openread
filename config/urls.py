from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from pages import views as pages

admin.site.site_header = "OpenRead"
admin.site.site_title = "OpenRead"
admin.site.index_title = "Catalogue"

handler404 = "pages.views.not_found"

urlpatterns = [
    path("", pages.home, name="home"),
    path("health/", pages.health, name="health"),
    path("discover/", pages.discover, name="discover"),
    path("discover/suggest/", pages.suggest, name="discover_suggest"),
    path("terms/", pages.terms, name="terms"),
    path("privacy/", pages.privacy, name="privacy"),
    path("", include("accounts.urls")),
    path("books/", include("suggestions.urls")),
    path("", include("catalogue.urls")),
    path("bookshelf/", include("bookshelf.urls")),
    path("tracks/", include("tracks.urls")),
    path("messages/", include("messaging.urls")),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
    path("log-in/", RedirectView.as_view(pattern_name="account_login", query_string=True)),
    path("sign-up/", RedirectView.as_view(pattern_name="account_signup", query_string=True)),
    path("forgot-password/", RedirectView.as_view(pattern_name="account_reset_password")),
    path("my-reading/", RedirectView.as_view(pattern_name="bookshelf:index")),
    path("import/", RedirectView.as_view(pattern_name="bookshelf:import")),
    path("meetups/", RedirectView.as_view(pattern_name="discover")),
    path("meetups/<path:rest>/", RedirectView.as_view(pattern_name="discover")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
