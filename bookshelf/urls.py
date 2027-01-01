from django.urls import path

from bookshelf import log_views, views

app_name = "bookshelf"

urlpatterns = [
    path("", views.index, name="index"),
    path("import/", views.import_books, name="import"),
    path("books/<slug:slug>/status/", views.set_status, name="status"),
    path("books/<slug:slug>/owned/", views.set_owned, name="owned"),
    path("books/<slug:slug>/log/", log_views.save_book_log, name="book_log"),
    path("movies/<slug:slug>/status/", views.set_watch, name="watch"),
    path("movies/<slug:slug>/log/", log_views.save_movie_log, name="movie_log"),
]
