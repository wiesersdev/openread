from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from accounts.models import User
from common.http import htmx_response, login_required
from messaging.forms import MessageForm
from messaging.services import OPENREAD, inbox_for, mark_read, message_send, thread_for


@login_required
def inbox(request):
    return render(request, "messaging/inbox.html", {"conversations": inbox_for(user=request.user)})


@login_required
@require_http_methods(["GET", "POST"])
def thread(request, handle: str):
    other = _other(request, handle)
    form = MessageForm()
    if request.method == "POST":
        if other is None:
            raise Http404("That note can't be answered.")
        form = MessageForm(request.POST)
        if form.is_valid():
            try:
                message_send(sender=request.user, recipient=other, body=form.cleaned_data["body"])
            except ValidationError as exc:
                form.add_error("body", exc.messages[0])
            else:
                messages.success(request, "Message sent.")
                form = MessageForm()
    mark_read(user=request.user, other=other)
    context = {
        "conversation": thread_for(user=request.user, other=other),
        "other": other,
        "handle": handle,
        "form": form,
        "from_openread": other is None,
    }
    if request.method == "POST" and request.htmx:
        return htmx_response(request, "messaging/thread_body.html", context)
    return render(request, "messaging/thread.html", context)


def _other(request, handle: str) -> User | None:
    if handle == OPENREAD:
        return None
    reader = User.objects.filter(handle=handle, is_active=True).first()
    if reader is None or reader.id == request.user.id:
        raise Http404("No reader with that name.")
    return reader
