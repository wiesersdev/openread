def navigation(request):
    """Unread messages, suggestions waiting for review, and the shell search."""
    user = getattr(request, "user", None)
    unread = 0
    pending = 0
    if user is not None and user.is_authenticated:
        from messaging.models import Message
        from suggestions.models import Suggestion

        unread = Message.objects.filter(recipient=user, read_at__isnull=True).count()
        if user.role == user.Role.ADMIN:
            pending = Suggestion.objects.filter(status=Suggestion.Status.PENDING).count()

    path = request.path
    from common.http import partial_htmx

    scope = search_scope(request) if not partial_htmx(request) else _scope_from_request(request)
    return {
        "unread_messages": unread,
        "pending_suggestions": pending,
        "nav_query": request.GET.get("q", "").strip(),
        "nav_tracks": scope.get("nav_tracks", []),
        "nav_books": scope.get("nav_books", []),
        "nav_movies": scope.get("nav_movies", []),
        "nav_selected_topics": scope.get("nav_selected_topics", scope.get("nav_tag_list", [])),
        "on_discover": path == "/discover/" or path == "/discover",
        "on_shelf": path.startswith("/bookshelf"),
        "azure_media_origin": azure_media_origin(),
        **scope,
    }


def azure_media_origin() -> str:
    """Blob origin for cover preconnect. Empty when media is served by the app."""
    from django.conf import settings

    connection = settings.AZURE_STORAGE_CONNECTION_STRING
    if not connection:
        return ""
    for part in connection.split(";"):
        if part.startswith("AccountName="):
            account = part.split("=", 1)[1].strip()
            if account:
                return f"https://{account}.blob.core.windows.net"
    return ""


def selected_tags(request) -> list[str]:
    """Tags the reader stacked, from ?tags=cycling,france and the older ?tag=."""
    found = []
    for part in request.GET.get("tags", "").split(","):
        part = part.strip()
        if part and part not in found:
            found.append(part)
    single = request.GET.get("tag", "").strip()
    if single and single not in found:
        found.append(single)
    return found


def _scope_from_request(request):
    selected = selected_tags(request)
    return {
        "nav_tags": ",".join(selected),
        "nav_scope": ", ".join(selected),
        "nav_tag_list": [],
        "nav_topics": [],
        "nav_selected_topics": [],
        "nav_tracks": [],
        "nav_books": [],
        "nav_movies": [],
    }


def search_scope(request):
    """Selected topic pills, matching topics, and catalogue suggestions for the query."""
    from catalogue.selectors import present_movie, present_works, search_movies, search_works
    from common.languages import reading_languages
    from tracks.selectors import matching_tracks, public_tag_counts

    selected = selected_tags(request)
    query = request.GET.get("q", "").strip()
    picked = []
    for tag in selected:
        rest = [item for item in selected if item != tag]
        picked.append({"name": tag, "tags": ",".join(rest), "selected": True})
    topics = []
    needle = query.casefold()
    for name, count in public_tag_counts(selected):
        if needle and needle not in name.casefold():
            continue
        topics.append({"name": name, "count": count, "tags": ",".join([*selected, name]), "selected": False})
    tracks = []
    books = []
    movies = []
    if query:
        found_tracks = matching_tracks(tags=selected, words=query.split())
        tracks = list(found_tracks[:5])
        languages = reading_languages(request)
        found_books = search_works(query=query, limit=12, languages=languages, covers=True, cards=True)
        found_movies = search_movies(query=query, limit=12)
        if selected:
            on_tracks = matching_tracks(tags=selected, words=[])
            work_ids = set(on_tracks.values_list("stops__work_id", flat=True))
            movie_ids = set(on_tracks.values_list("stops__movie_id", flat=True))
            found_books = [work for work in found_books if work.id in work_ids]
            found_movies = [movie for movie in found_movies if movie.id in movie_ids]
        books = present_works(works=found_books[:5], languages=languages)
        movies = [present_movie(movie) for movie in found_movies[:5]]
    return {
        "nav_tags": ",".join(selected),
        "nav_scope": ", ".join(selected),
        "nav_tag_list": picked,
        "nav_topics": topics,
        "nav_selected_topics": picked,
        "nav_tracks": tracks,
        "nav_books": books,
        "nav_movies": movies,
        "nav_query": query,
    }
