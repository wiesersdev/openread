from django.contrib import messages
from django.contrib.auth import logout
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.forms import ProfileForm, WelcomeForm
from accounts.models import User
from accounts.selectors import known_tracks, profile_for, public_shelves, public_tracks
from accounts.services import profile_update
from common.http import htmx_response, login_required
from common.languages import language_name, reading_languages
from tracks.models import Track
from tracks.selectors import tracks_for_cards


def profile(request, handle: str):
    reader = profile_for(handle=handle)
    if reader is None:
        raise Http404("No reader with that name.")
    languages = reading_languages(request)
    shelves = public_shelves(user=reader, languages=languages)
    tracks = public_tracks(user=reader)
    known, tracks_finished = known_tracks(user=reader, viewer=request.user)
    spoken = [language_name(code) for code in reader.languages]
    return render(
        request,
        "accounts/profile.html",
        {
            "reader": reader,
            "first_name": reader.name.split()[0] if reader.name.split() else reader.name,
            "about": " · ".join(part for part in (reader.tagline, reader.location) if part),
            "spoken": spoken,
            "books_read": len(shelves["finished"]),
            "tracks_finished": tracks_finished,
            "reading": shelves["reading"],
            "finished": shelves["finished"],
            "known": known,
            "tracks": {key: _track_cards(rows) for key, rows in tracks.items()},
            "mine": request.user.is_authenticated and request.user.id == reader.id,
        },
    )


def _track_cards(rows):
    if not rows:
        return []
    prepared = {track.id: track for track in tracks_for_cards(Track.objects.filter(id__in=[row.id for row in rows]))}
    return [prepared[row.id] for row in rows if row.id in prepared]


@login_required
@require_http_methods(["GET", "POST"])
def settings(request):
    user = request.user
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, user=user)
        if form.is_valid():
            profile_update(user=user, data=form.cleaned_data)
            messages.success(request, "Settings saved.")
            if request.htmx:
                user.refresh_from_db()
                form = ProfileForm(
                    initial={
                        "name": user.name,
                        "tagline": user.tagline,
                        "location": user.location,
                        "bio": user.bio,
                        "study_fields": user.study_fields,
                        "site_language": user.site_language,
                        "reading_languages": ", ".join(user.reading_languages),
                    },
                    user=user,
                )
                return htmx_response(request, "accounts/settings_form.html", {"form": form})
            return redirect("accounts:settings")
        if request.htmx:
            return htmx_response(request, "accounts/settings_form.html", {"form": form})
    else:
        form = ProfileForm(
            initial={
                "name": user.name,
                "tagline": user.tagline,
                "location": user.location,
                "bio": user.bio,
                "study_fields": user.study_fields,
                "site_language": user.site_language,
                "reading_languages": ", ".join(user.reading_languages),
            },
            user=user,
        )
    return render(request, "accounts/settings.html", {"form": form})


def _advance(user: User, step: str):
    user.welcome = step
    user.save(update_fields=["welcome", "updated_at"])


@login_required
@require_http_methods(["GET", "POST"])
def welcome(request):
    user = request.user
    if user.welcome == User.Welcome.DONE:
        return redirect("discover")
    if user.welcome == User.Welcome.IMPORT and request.method == "GET" and not request.GET.get("edit"):
        return redirect("accounts:welcome_import")
    if request.method == "POST" and request.POST.get("skip"):
        _advance(user, User.Welcome.IMPORT)
        return redirect("accounts:welcome_import")
    if request.method == "POST":
        form = WelcomeForm(request.POST, request.FILES, user=user)
        if form.is_valid():
            profile_update(user=user, data=form.cleaned_data)
            _advance(user, User.Welcome.IMPORT)
            messages.success(request, "Your profile is saved. Other readers can see it now.")
            return redirect("accounts:welcome_import")
    else:
        form = WelcomeForm(
            initial={
                "name": user.name,
                "tagline": user.tagline,
                "location": user.location,
                "bio": user.bio,
                "study_fields": user.study_fields,
            },
            user=user,
        )
    return render(request, "accounts/welcome.html", {"form": form})


@login_required
@require_http_methods(["GET", "POST"])
def welcome_import(request):
    from bookshelf.views import render_import

    user = request.user
    if user.welcome == User.Welcome.DONE:
        return redirect("discover")
    if user.welcome == User.Welcome.PROFILE:
        return redirect("accounts:welcome")
    if request.method == "POST" and request.POST.get("skip"):
        _advance(user, User.Welcome.DONE)
        return redirect("discover")
    response = render_import(request, welcome=True)
    if getattr(request, "import_applied", False):
        _advance(request.user, User.Welcome.DONE)
    return response


PROVIDERS = {"google": "Google", "facebook": "Facebook"}


@require_POST
def provider_unavailable(request, provider: str):
    name = PROVIDERS.get(provider)
    if name is None:
        raise Http404("No such sign-in method.")
    messages.info(request, f"Signing in with {name} is not configured.")
    allowed = {reverse("account_login"), reverse("account_signup")}
    next_url = request.POST.get("next", "")
    return redirect(next_url if next_url in allowed else reverse("account_login"))


@login_required
@require_POST
def delete_account(request):
    if request.POST.get("confirm", "").strip().lower() != request.user.email.lower():
        messages.error(request, "Type your email address to confirm.")
        return redirect("accounts:settings")
    user = request.user
    logout(request)
    user.delete()
    messages.info(request, "Your account has been deleted.")
    return redirect("home")
