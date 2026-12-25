from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse


def login_required(view):
    """Like Django's decorator, and HTMX requests get a full-page redirect."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated:
            return view(request, *args, **kwargs)
        login_url = reverse("account_login")
        if getattr(request, "htmx", False):
            response = HttpResponse(status=401)
            response["HX-Redirect"] = login_url
            return response
        return redirect_to_login(request.get_full_path(), login_url=login_url)

    return wrapper


def partial_htmx(request) -> bool:
    """True for an HTMX swap. History restore asks for the whole page."""
    if not getattr(request, "htmx", False):
        return False
    return request.headers.get("HX-History-Restore-Request") != "true"


def render_partial(request, template: str, partial: str, context: dict):
    """Render a Django 6 template partial for HTMX, or the whole page."""
    if partial_htmx(request):
        return render(request, f"{template}#{partial}", context)
    return render(request, template, context)
