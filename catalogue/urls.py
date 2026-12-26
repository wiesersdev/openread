from django.urls import path

from catalogue import views

app_name = "catalogue"

urlpatterns = [
    path("open-library/", views.open_library, name="open_library"),
    path("open-library/add/", views.open_library_add, name="open_library_add"),
    path("books/<slug:slug>/", views.book, name="book"),
    path("books/<slug:slug>/quick/", views.quick, name="quick"),
    path("movies/<slug:slug>/", views.movie, name="movie"),
    path("movies/<slug:slug>/quick/", views.movie_quick, name="movie_quick"),
    path("films/", views.films, name="films"),
    path("films/add/", views.films_add, name="films_add"),
    path("authors/<slug:slug>/", views.author, name="author"),
]
