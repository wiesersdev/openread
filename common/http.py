from functools import wraps
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string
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


def current_url(request) -> str:
    return request.headers.get("HX-Current-URL") or ""


def current_path(request) -> str:
    return urlparse(current_url(request)).path


def current_query(request, name: str) -> str:
    values = parse_qs(urlparse(current_url(request)).query).get(name) or [""]
    return values[0]


def on_path(request, path: str) -> bool:
    return current_path(request).rstrip("/") == path.rstrip("/")


def htmx_response(
    request,
    template: str,
    context: dict,
    extras: list[tuple[str, dict]] | None = None,
    html_extras: list[str] | None = None,
) -> HttpResponse:
    """Primary HTMX fragment, optional out-of-band pieces, then any flash messages."""
    parts = [render_to_string(template, context, request=request)]
    for extra_template, extra_context in extras or []:
        parts.append(render_to_string(extra_template, extra_context, request=request))
    parts.extend(html_extras or [])
    parts.append(render_to_string("includes/flash_oob.html", {}, request=request))
    return HttpResponse("".join(parts))
