from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from common.http import login_required
from suggestions.forms import DecisionForm, SuggestionForm
from suggestions.models import Suggestion
from suggestions.services import duplicate_of, suggestion_decide, suggestion_open


@login_required
@require_http_methods(["GET", "POST"])
def suggest(request):
    initial = {
        "kind": request.GET.get("kind") if request.GET.get("kind") in Suggestion.Kind.values else Suggestion.Kind.BOOK,
        "title": request.GET.get("title", "").strip(),
        "author": request.GET.get("author", "").strip(),
    }
    form = SuggestionForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        suggestion_open(user=request.user, data=form.cleaned_data)
        messages.success(request, "Thanks. An admin will review that suggestion.")
        return redirect("discover")
    return render(request, "suggestions/suggest.html", {"form": form})


@login_required
def review(request):
    if not request.user.is_admin:
        raise Http404("That page isn't available.")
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
    return render(request, "suggestions/review.html", {"waiting": waiting, "decided": decided})


@login_required
@require_POST
def decide(request, pk: int):
    if not request.user.is_admin:
        raise Http404("That page isn't available.")
    suggestion = get_object_or_404(Suggestion, pk=pk)
    form = DecisionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Check the decision and try again.")
        return redirect("suggestions:review")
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
        return redirect("suggestions:review")
    messages.success(request, f"{suggestion.title} marked {suggestion.get_status_display().lower()}.")
    return redirect("suggestions:review")
