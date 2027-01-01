from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from tracks.community import note_create, suggestion_decide
from tracks.models import TrackFollow, TrackPost, TrackRating
from tracks.services import follow_set, track_create

pytestmark = pytest.mark.django_db


def _public_track(book, another_book=None):
    works = [book] if another_book is None else [book, another_book]
    return track_create(owner=None, title="The Tour", description="A race.", works=works)


def test_track_page_shows_one_notes_section(client, book):
    track = _public_track(book)
    page = client.get(reverse("tracks:detail", args=[track.slug]))
    body = page.content.decode()
    assert page.status_code == 200
    assert "Notes" in body
    assert "Findings" not in body
    assert "Discussion" not in body
    assert "Composition" not in body
    assert "No one on this track yet." in body
    assert "Sign in" in body


def test_following_and_finished_readers_show_on_the_track(client, reader, other, book):
    track = _public_track(book)
    follow_set(user=reader, track=track, state=TrackFollow.State.FOLLOWING)
    TrackFollow.objects.create(user=other, track=track, state=TrackFollow.State.COMPLETED)
    body = client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "Ada Lovelace" in body
    assert "Grace Hopper" in body
    assert "1 reading · 1 finished" in body


def test_a_reader_can_post_a_note(reader_client, reader, book):
    track = _public_track(book)
    response = reader_client.post(
        reverse("tracks:note_save", args=[track.slug]),
        {"body": "The order is the argument."},
    )
    assert response.status_code == 302
    assert TrackPost.objects.filter(track=track, user=reader, body="The order is the argument.").exists()
    page = reader_client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "The order is the argument." in page


def test_a_long_note_has_its_own_page(reader_client, reader, book):
    track = _public_track(book)
    body = "The thesis is the marriage plot. " * 20
    note_create(user=reader, track=track, title="On the marriage plot", body=body)
    post = TrackPost.objects.get()
    page = reader_client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "On the marriage plot" in page
    assert "Read more" in page
    detail = reader_client.get(reverse("tracks:note", args=[track.slug, post.id]))
    assert detail.status_code == 200
    assert body.strip()[:40] in detail.content.decode()
    old = reader_client.get(reverse("tracks:finding", args=[track.slug, post.id]))
    assert old.status_code == 200


def test_a_suggestion_can_be_accepted_and_changes_the_track(client, reader, admin_reader, book, another_book):
    track = _public_track(book)
    post = note_create(
        user=reader,
        track=track,
        action=TrackPost.Action.ADD,
        body="Jane Eyre belongs after Austen.",
        work=another_book,
    )
    client.force_login(reader)
    refused = client.post(reverse("tracks:suggestion_accept", args=[track.slug, post.id]))
    assert refused.status_code == 302
    assert track.stops.count() == 1

    client.force_login(admin_reader)
    accepted = client.post(reverse("tracks:suggestion_accept", args=[track.slug, post.id]))
    assert accepted.status_code == 302
    post.refresh_from_db()
    assert post.status == TrackPost.Status.ACCEPTED
    assert list(track.stops.order_by("position").values_list("work__slug", flat=True)) == [
        book.slug,
        another_book.slug,
    ]


def test_a_personal_track_owner_can_accept_a_suggestion(reader, other, book, another_book):
    track = track_create(owner=reader, title="Ada's list", description="", works=[book])
    post = note_create(
        user=other,
        track=track,
        action=TrackPost.Action.REPLACE,
        body="Swap the opening.",
        target_work=book,
        work=another_book,
    )
    suggestion_decide(user=reader, post=post, accept=True)
    assert list(track.stops.values_list("work__slug", flat=True)) == [another_book.slug]


def test_note_requires_sign_in(client, book):
    track = _public_track(book)
    response = client.post(reverse("tracks:note_save", args=[track.slug]), {"body": "Hello"})
    assert response.status_code == 302
    assert reverse("account_login") in response["Location"]
    assert not TrackPost.objects.exists()


def test_note_create_rejects_empty_body(reader, book):
    track = _public_track(book)
    with pytest.raises(ValidationError):
        note_create(user=reader, track=track, body="  ")


def test_a_reader_can_reply_to_a_note(client, reader, other, book):
    track = _public_track(book)
    note = note_create(user=reader, track=track, body="The order is the argument.")
    client.force_login(other)
    response = client.post(
        reverse("tracks:reply", args=[track.slug, note.id]),
        {"body": "Then Austen belongs after Sterne."},
    )
    assert response.status_code == 302
    reply = TrackPost.objects.get(parent=note)
    assert reply.user == other
    assert reply.body == "Then Austen belongs after Sterne."
    page = client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "Then Austen belongs after Sterne." in page
    assert page.index("The order is the argument.") < page.index("Then Austen belongs after Sterne.")


def test_a_reader_can_reply_to_a_reply(client, reader, other, book):
    track = _public_track(book)
    note = note_create(user=reader, track=track, body="The order is the argument.")
    first = note_create(user=other, track=track, body="Then Austen belongs after Sterne.", parent=note)
    client.force_login(reader)
    response = client.post(
        reverse("tracks:reply", args=[track.slug, first.id]),
        {"body": "Yes, that is the hinge."},
    )
    assert response.status_code == 302
    second = TrackPost.objects.get(parent=first)
    assert second.body == "Yes, that is the hinge."
    page = client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "Yes, that is the hinge." in page
    assert "Grace Hopper" in page
    assert page.count("The order is the argument.") == 1


def test_reply_requires_sign_in(client, reader, book):
    track = _public_track(book)
    note = note_create(user=reader, track=track, body="The order is the argument.")
    response = client.post(reverse("tracks:reply", args=[track.slug, note.id]), {"body": "Hello"})
    assert response.status_code == 302
    assert reverse("account_login") in response["Location"]
    assert TrackPost.objects.filter(parent=note).count() == 0


def test_a_long_note_page_shows_replies(reader_client, reader, other, book):
    track = _public_track(book)
    note = note_create(
        user=reader,
        track=track,
        title="On the marriage plot",
        body="The thesis is the marriage plot. " * 20,
    )
    note_create(user=other, track=track, body="The ending still earns it.", parent=note)
    page = reader_client.get(reverse("tracks:note", args=[track.slug, note.id])).content.decode()
    assert "The ending still earns it." in page
    assert "Reply" in page


def test_a_reader_can_rate_a_track_and_change_the_score(reader_client, reader, other, book):
    track = _public_track(book)
    refused = reader_client.post(reverse("tracks:rate", args=[track.slug]), {"score": "9"})
    assert refused.status_code == 422
    partial = reader_client.post(reverse("tracks:rate", args=[track.slug]), {"score": "3.1"})
    assert partial.status_code == 422
    assert TrackRating.objects.count() == 0

    saved = reader_client.post(reverse("tracks:rate", args=[track.slug]), {"score": "4"})
    assert saved.status_code == 302
    assert TrackRating.objects.get(user=reader, track=track).score == Decimal("4")

    quiet = reader_client.post(
        reverse("tracks:rate", args=[track.slug]),
        {"score": "4.25"},
        headers={"Accept": "application/json"},
    )
    assert quiet.status_code == 200
    payload = quiet.json()
    assert payload["score"] == "4.25"
    assert payload["label"] == "4.25"
    assert payload["summary"] == "4.25 · 1 rating"
    assert TrackRating.objects.get(user=reader, track=track).score == Decimal("4.25")

    reader_client.post(reverse("tracks:rate", args=[track.slug]), {"score": "3.75"})
    assert TrackRating.objects.get(user=reader, track=track).score == Decimal("3.75")

    other_client = reader_client
    other_client.force_login(other)
    other_client.post(reverse("tracks:rate", args=[track.slug]), {"score": "3.25"})
    page = other_client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "3.5 · 2 ratings" in page
    assert "Your rating · 3.25" in page
    assert 'value="3.75"' in page
    assert 'value="0.25"' in page


def test_signed_out_readers_see_the_community_rating(client, reader, book):
    track = _public_track(book)
    TrackRating.objects.create(user=reader, track=track, score=Decimal("4.25"))
    page = client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "4.25 · 1 rating" in page
    assert "rating-stars" in page
    assert "Sign in" in page
    assert reverse("tracks:rate", args=[track.slug]) not in page

    listing = client.get(reverse("discover")).content.decode()
    assert "★ 4.25" in listing


def test_a_community_track_shows_its_rating(client, reader, book):
    track = track_create(owner=reader, title="Ada list", description="A pair.", works=[book])
    track.is_public = True
    track.save(update_fields=["is_public"])
    TrackRating.objects.create(user=reader, track=track, score=Decimal("4.5"))
    page = client.get(reverse("tracks:detail", args=[track.slug])).content.decode()
    assert "Ada list" in page
    assert "4.5 · 1 rating" in page


def test_discover_shows_progress_on_a_followed_track(reader_client, reader, book, another_book):
    track = track_create(owner=None, title="The Tour", description="A race.", works=[book, another_book])
    follow_set(user=reader, track=track, state=TrackFollow.State.FOLLOWING)
    reader_client.post(reverse("bookshelf:status", args=[book.slug]), {"status": "finished"})
    page = reader_client.get(reverse("discover")).content.decode()
    assert "Following" in page
    assert "1 of 2" in page
    assert "track-card-meter" in page

    follow_set(user=reader, track=track, state=TrackFollow.State.COMPLETED)
    finished = reader_client.get(reverse("discover")).content.decode()
    assert "Finished" in finished


def test_rating_requires_sign_in(client, book):
    track = _public_track(book)
    response = client.post(reverse("tracks:rate", args=[track.slug]), {"score": "5"})
    assert response.status_code == 302
    assert reverse("account_login") in response["Location"]
    assert TrackRating.objects.count() == 0
