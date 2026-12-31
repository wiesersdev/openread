"""Admin pages for monitoring readers."""

from django.contrib import admin
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import render
from django.urls import path

from accounts.admin_stats import (
    PAGE_SIZE,
    READER_FILTERS,
    reader_flags,
    reader_stats,
    readers_for_filter,
    readers_queryset,
    search_readers,
)


def _admin_context(request, **extra):
    return {**admin.site.each_context(request), **extra}


def overview(request):
    stats = reader_stats()
    rows = [{"user": user, "flags": reader_flags(user)} for user in stats["recent"]]
    return render(
        request,
        "admin/readers_overview.html",
        _admin_context(request, title="Readers", stats=stats, rows=rows),
    )


def reader_list(request):
    query = request.GET.get("q", "").strip()
    chosen = request.GET.get("filter", "").strip()
    if chosen and chosen not in READER_FILTERS:
        raise Http404("No reader list with that name.")
    queryset = readers_for_filter(chosen) if chosen else readers_queryset()
    queryset = search_readers(queryset, query)
    page = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get("page"))
    rows = [{"user": user, "flags": reader_flags(user)} for user in page.object_list]
    title = READER_FILTERS.get(chosen, "Readers")
    return render(
        request,
        "admin/readers_list.html",
        _admin_context(
            request,
            title=title,
            query=query,
            chosen=chosen,
            filters=READER_FILTERS,
            page=page,
            rows=rows,
        ),
    )


def install():
    if getattr(admin.site, "_openread_readers_installed", False):
        return
    original = admin.site.get_urls

    def get_urls():
        custom = [
            path("readers/", admin.site.admin_view(overview), name="readers-overview"),
            path("readers/list/", admin.site.admin_view(reader_list), name="readers-list"),
        ]
        return custom + original()

    admin.site.get_urls = get_urls
    admin.site._openread_readers_installed = True
