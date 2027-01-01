from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from bookshelf.logs import (
    add_custom_field,
    apply_template,
    archive_field,
    delete_field,
    log_context,
    reader_setup,
    rename_field,
    restore_field,
    save_log,
    set_field_shown,
    tracking_context,
)
from bookshelf.models import LogField, LogTemplate
from catalogue.models import Movie, Work
from catalogue.selectors import present_movie, present_work
from common.http import htmx_response, login_required
from common.languages import reading_languages


@login_required
@require_POST
def save_book_log(request, slug: str):
    work = get_object_or_404(Work, slug=slug)
    try:
        save_log(user=request.user, work=work, data=request.POST)
        messages.success(request, "Log saved.")
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    if request.htmx:
        context = {
            "book": present_work(work, languages=reading_languages(request)),
            **log_context(user=request.user, work=work),
        }
        return htmx_response(request, "includes/title_log.html", context)
    return redirect(work)


@login_required
@require_POST
def save_movie_log(request, slug: str):
    movie = get_object_or_404(Movie, slug=slug)
    try:
        save_log(user=request.user, movie=movie, data=request.POST)
        messages.success(request, "Log saved.")
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    if request.htmx:
        context = {
            "movie": present_movie(movie),
            **log_context(user=request.user, movie=movie),
        }
        return htmx_response(request, "includes/title_log.html", context)
    return redirect(movie)


@login_required
@require_http_methods(["GET", "POST"])
def tracking(request):
    reader_setup(request.user)
    scope = _tracking_scope(request.POST.get("scope") or request.GET.get("scope") or "")
    if request.method == "POST":
        try:
            _tracking_action(request)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        if request.htmx and scope:
            return htmx_response(
                request,
                "bookshelf/tracking_scope.html",
                tracking_context(user=request.user, scope=scope),
            )
        return redirect(_tracking_url(scope))
    return render(request, "bookshelf/tracking.html", tracking_context(user=request.user, scope=scope))


def _tracking_scope(raw: str) -> str:
    return raw if raw in {"book", "movie"} else ""


def _tracking_url(scope: str) -> str:
    url = reverse("accounts:tracking")
    return f"{url}?scope={scope}" if scope else url


def _tracking_action(request) -> None:
    action = request.POST.get("action", "")
    scope = request.POST.get("scope", "")
    user = request.user
    if action == "template":
        template = get_object_or_404(LogTemplate, pk=request.POST.get("template"), user=None)
        apply_template(user=user, scope=scope, template=template)
        messages.success(request, f"{template.name} is now the {scope} template. Saved values are still here.")
        return
    if action in {"show", "hide"}:
        field = _field_for(user, request.POST.get("field"))
        set_field_shown(user=user, scope=scope, field=field, shown=action == "show")
        return
    if action == "add":
        choices = [part.strip() for part in request.POST.get("choices", "").split(",") if part.strip()]
        add_custom_field(
            user=user,
            scope=scope,
            label=request.POST.get("label", ""),
            field_type=request.POST.get("field_type", ""),
            unit=request.POST.get("unit", ""),
            choices=choices,
        )
        messages.success(request, "Field added.")
        return
    if action == "rename":
        field = _field_for(user, request.POST.get("field"))
        rename_field(user=user, field=field, label=request.POST.get("label", ""))
        messages.success(request, "Field renamed. Earlier values still belong to it.")
        return
    if action == "archive":
        field = _field_for(user, request.POST.get("field"))
        archive_field(user=user, field=field)
        messages.success(request, "Field archived. Its values are kept.")
        return
    if action == "restore":
        field = _field_for(user, request.POST.get("field"))
        restore_field(user=user, field=field)
        messages.success(request, "Field restored.")
        return
    if action == "delete":
        field = _field_for(user, request.POST.get("field"))
        count = delete_field(user=user, field=field)
        messages.success(request, f"Field deleted, with {count} saved value{'s' if count != 1 else ''}.")
        return
    raise ValidationError("Choose what to change.")


def _field_for(user, raw_id) -> LogField:
    field = get_object_or_404(LogField, pk=raw_id)
    if field.user_id not in {None, user.id}:
        raise ValidationError("That field is not available.")
    return field
