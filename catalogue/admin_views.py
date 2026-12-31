"""Admin pages for the catalogue overview, quality lists, and suggestion review."""

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path
from django.views.decorators.http import require_POST

from catalogue.quality import (
    BOOK_ISSUES,
    MOVIE_ISSUES,
    PAGE_SIZE,
    book_authors,
    book_flags,
    book_title,
    books_for_issue,
    books_queryset,
    catalogue_stats,
    movie_flags,
    movies_for_issue,
    movies_queryset,
    search_books,
    search_movies,
)
from suggestions.forms import DecisionForm
from suggestions.models import Suggestion
from suggestions.services import duplicate_of, suggestion_decide


def _page(request, queryset):
    paginator = Paginator(queryset, PAGE_SIZE)
    return paginator.get_page(request.GET.get("page"))


def _admin_context(request, **extra):
    return {**admin.site.each_context(request), **extra}


def overview(request):
    from tracks.models import Track

    stats = catalogue_stats()
    stats["tracks"] = Track.objects.filter(owner__isnull=True, retired_at__isnull=True).count()
    stats["pending_suggestions"] = Suggestion.objects.filter(status=Suggestion.Status.PENDING).count()
    return render(
        request,
        "admin/catalogue_overview.html",
        _admin_context(request, title="Catalogue overview", stats=stats),
    )


def book_list(request):
    query = request.GET.get("q", "").strip()
    issue = request.GET.get("issue", "").strip()
    if issue and issue not in BOOK_ISSUES:
        raise Http404("No catalogue list with that name.")
    queryset = books_for_issue(issue) if issue else books_queryset()
    queryset = search_books(queryset, query)
    page = _page(request, queryset)
    rows = [
        {
            "work": work,
            "title": book_title(work),
            "authors": book_authors(work),
            "flags": book_flags(work),
        }
        for work in page.object_list
    ]
    title = BOOK_ISSUES.get(issue, "Books")
    return render(
        request,
        "admin/catalogue_books.html",
        _admin_context(
            request,
            title=title,
            query=query,
            issue=issue,
            issues=BOOK_ISSUES,
            page=page,
            rows=rows,
        ),
    )


def movie_list(request):
    query = request.GET.get("q", "").strip()
    issue = request.GET.get("issue", "").strip()
    if issue and issue not in MOVIE_ISSUES:
        raise Http404("No catalogue list with that name.")
    queryset = movies_for_issue(issue) if issue else movies_queryset()
    queryset = search_movies(queryset, query)
    page = _page(request, queryset)
    rows = [{"movie": movie, "flags": movie_flags(movie)} for movie in page.object_list]
    title = MOVIE_ISSUES.get(issue, "Movies")
    return render(
        request,
        "admin/catalogue_movies.html",
        _admin_context(
            request,
            title=title,
            query=query,
            issue=issue,
            issues=MOVIE_ISSUES,
            page=page,
            rows=rows,
        ),
    )


def suggestion_review(request):
    waiting = []
    for suggestion in Suggestion.objects.filter(status=Suggestion.Status.PENDING).select_related("user"):
        waiting.append(
            {
                "suggestion": suggestion,
                "duplicate": duplicate_of(suggestion),
                "form": DecisionForm(
                    initial={"difficulty": suggestion.difficulty, "status": Suggestion.Status.APPROVED}
                ),
            }
        )
    decided = Suggestion.objects.exclude(status=Suggestion.Status.PENDING).select_related("user", "work", "movie")[:50]
    return render(
        request,
        "admin/suggestion_review.html",
        _admin_context(request, title="Review suggestions", waiting=waiting, decided=decided),
    )


@require_POST
def suggestion_decide_view(request, pk: int):
    suggestion = get_object_or_404(Suggestion, pk=pk)
    form = DecisionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Check the decision and try again.")
        return redirect("admin:suggestion-review")
    try:
        suggestion_decide(
            admin=request.user,
            suggestion=suggestion,
            status=form.cleaned_data["status"],
            reason=form.cleaned_data["reason"],
            difficulty=form.cleaned_data["difficulty"],
        )
    except (PermissionDenied, ValidationError) as exc:
        message = exc.messages[0] if isinstance(exc, ValidationError) else "You can't review that."
        messages.error(request, message)
        return redirect("admin:suggestion-review")
    messages.success(request, f"{suggestion.title} marked {suggestion.get_status_display().lower()}.")
    return redirect("admin:suggestion-review")


def install():
    if getattr(admin.site, "_openread_admin_installed", False):
        return
    original = admin.site.get_urls

    def get_urls():
        custom = [
            path("catalogue/", admin.site.admin_view(overview), name="catalogue-overview"),
            path("catalogue/books/", admin.site.admin_view(book_list), name="catalogue-books"),
            path("catalogue/movies/", admin.site.admin_view(movie_list), name="catalogue-movies"),
            path("suggestions/review/", admin.site.admin_view(suggestion_review), name="suggestion-review"),
            path(
                "suggestions/review/<int:pk>/",
                admin.site.admin_view(suggestion_decide_view),
                name="suggestion-decide",
            ),
        ]
        return custom + original()

    admin.site.get_urls = get_urls
    admin.site.index_template = "admin/openread_index.html"
    original_index = admin.site.index

    def index(request, extra_context=None):
        extra_context = extra_context or {}
        extra_context.setdefault("catalogue", catalogue_stats())
        extra_context["catalogue"]["pending_suggestions"] = Suggestion.objects.filter(
            status=Suggestion.Status.PENDING
        ).count()
        from accounts.admin_stats import reader_stats

        extra_context.setdefault("readers", reader_stats())
        return original_index(request, extra_context)

    admin.site.index = index
    admin.site._openread_admin_installed = True
