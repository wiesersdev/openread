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
    path("<slug:slug>/rate/", views.rate, name="rate"),
    path("<slug:slug>/skip/<slug:work_slug>/", views.skip, name="skip"),
    path("<slug:slug>/skip-movie/<slug:movie_slug>/", views.skip_movie, name="skip_movie"),
    path("<slug:slug>/notes/", views.note, name="note_save"),
    path("<slug:slug>/notes/<int:post_id>/", views.note_detail, name="note"),
    path("<slug:slug>/notes/<int:post_id>/replies/", views.reply, name="reply"),
    path("<slug:slug>/findings/<int:post_id>/", views.note_detail, name="finding"),
    path("<slug:slug>/posts/<int:post_id>/delete/", views.post_delete, name="post_delete"),
    path("<slug:slug>/posts/<int:post_id>/accept/", views.suggestion_accept, name="suggestion_accept"),
    path("<slug:slug>/posts/<int:post_id>/decline/", views.suggestion_decline, name="suggestion_decline"),
]
