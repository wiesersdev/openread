from django.urls import path

from tracks import views

app_name = "tracks"

urlpatterns = [
    path("new/", views.create, name="create"),
    path("search/", views.search, name="search"),
    path("<slug:slug>/", views.detail, name="detail"),
    path("<slug:slug>/edit/", views.edit, name="edit"),
    path("<slug:slug>/delete/", views.delete, name="delete"),
    path("<slug:slug>/follow/", views.follow, name="follow"),
    path("<slug:slug>/skip/<slug:work_slug>/", views.skip, name="skip"),
    path("<slug:slug>/skip-movie/<slug:movie_slug>/", views.skip_movie, name="skip_movie"),
]
