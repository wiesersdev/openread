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
        "on_discover": path == "/discover/" or path == "/discover",
        "on_shelf": path.startswith("/bookshelf"),
        **scope,
    }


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
    }


def search_scope(request):
    """Selected topic pills, and the topics still available to add."""
    from tracks.selectors import public_tag_counts

    selected = selected_tags(request)
    picked = []
    for tag in selected:
        rest = [item for item in selected if item != tag]
        picked.append({"name": tag, "tags": ",".join(rest)})
    topics = []
    for name, count in public_tag_counts(selected):
        topics.append({"name": name, "count": count, "tags": ",".join([*selected, name])})
    return {
        "nav_tags": ",".join(selected),
        "nav_scope": ", ".join(selected),
        "nav_tag_list": picked,
        "nav_topics": topics,
    }
