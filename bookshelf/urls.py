from django.urls import path

from bookshelf import views

app_name = "bookshelf"

urlpatterns = [
    path("", views.index, name="index"),
    path("import/", views.import_books, name="import"),
    path("books/<slug:slug>/status/", views.set_status, name="status"),
    path("books/<slug:slug>/owned/", views.set_owned, name="owned"),
    path("movies/<slug:slug>/status/", views.set_watch, name="watch"),
]
