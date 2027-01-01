from django.urls import path

from accounts import views
from bookshelf.log_views import tracking

app_name = "accounts"

urlpatterns = [
    path("welcome/", views.welcome, name="welcome"),
    path("welcome/import/", views.welcome_import, name="welcome_import"),
    path("account/", views.settings, name="settings"),
    path("account/tracking/", tracking, name="tracking"),
    path("account/sign-in/<slug:provider>/", views.provider_unavailable, name="provider_unavailable"),
    path("account/delete/", views.delete_account, name="delete"),
    path("readers/<slug:handle>/", views.profile, name="profile"),
]
