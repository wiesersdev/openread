from django import forms

from accounts.forms import style_fields
from tracks.backdrops import PHOTO, choices_for
from tracks.community import NOTE_LIMIT, item_title
from tracks.models import TrackFollow, TrackPost, TrackSkip

PICTURE_LIMIT = 5 * 1024 * 1024


class TrackForm(forms.Form):
    title = forms.CharField(max_length=120)
    description = forms.CharField(
        max_length=600,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    backdrop = forms.ChoiceField(widget=forms.RadioSelect)
    visibility = forms.ChoiceField(
        label="Who can see this",
        choices=[("private", "Private"), ("public", "Public")],
        widget=forms.RadioSelect,
    )
    image = forms.ImageField(required=False)
    slugs = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, track=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.track = track
        self.fields["backdrop"].choices = choices_for(track)
        style_fields(self)
        self.fields["backdrop"].widget.attrs.pop("class", None)
        self.fields["backdrop"].widget.attrs.pop("placeholder", None)
        self.fields["visibility"].widget.attrs.pop("class", None)
        self.fields["visibility"].widget.attrs.pop("placeholder", None)
        self.fields["image"].widget.attrs.pop("class", None)
        self.fields["image"].widget.attrs.pop("placeholder", None)

    def clean_title(self) -> str:
        title = self.cleaned_data["title"].strip()
        if not title:
            raise forms.ValidationError("Give the track a title.")
        return title

    def clean_description(self) -> str:
        return self.cleaned_data["description"].strip()

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and image.size > PICTURE_LIMIT:
            raise forms.ValidationError("Use a picture smaller than 5 MB.")
        return image

    def clean(self):
        cleaned = super().clean()
        image = cleaned.get("image")
        backdrop = cleaned.get("backdrop")
        if image:
            cleaned["backdrop"] = PHOTO
        elif backdrop == PHOTO and not getattr(self.track, "image", None):
            self.add_error("backdrop", "Choose a picture to upload, or pick another background.")
        return cleaned

    def clean_slugs(self) -> list[str]:
        slugs = []
        for part in self.cleaned_data["slugs"].split(","):
            slug = part.strip()
            if slug and slug not in slugs:
                slugs.append(slug)
        if len(slugs) > 100:
            raise forms.ValidationError("A track can hold at most 100 items.")
        return slugs


class FollowForm(forms.Form):
    state = forms.CharField(required=False)

    def clean_state(self) -> str | None:
        value = self.cleaned_data["state"].strip()
        if not value:
            return None
        if value not in TrackFollow.State.values:
            raise forms.ValidationError("Choose what to do with this track.")
        return value


class SkipForm(forms.Form):
    reason = forms.CharField(required=False)

    def clean_reason(self) -> str | None:
        value = self.cleaned_data["reason"].strip()
        if not value:
            return None
        if value not in TrackSkip.Reason.values:
            raise forms.ValidationError("Choose a reason.")
        return value


class NoteForm(forms.Form):
    title = forms.CharField(label="Title", max_length=200, required=False)
    body = forms.CharField(
        label="Note",
        max_length=NOTE_LIMIT,
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "A note on this track"}),
    )
    action = forms.ChoiceField(required=False, choices=[("", "Just a note"), *TrackPost.Action.choices])
    target = forms.CharField(required=False)
    item = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, stops=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.stops = list(stops or [])
        choices = [("", "Choose a stop")]
        for stop in self.stops:
            item = stop.movie if stop.movie_id else stop.work
            token = f"movie:{stop.movie.slug}" if stop.movie_id else f"book:{stop.work.slug}"
            choices.append((token, item_title(item)))
        self.fields["target"].widget = forms.Select(choices=choices)
        style_fields(self)
        self.fields["title"].widget.attrs["placeholder"] = "Title, if this is a longer piece"
        self.fields["body"].widget.attrs["placeholder"] = "A note on this track"

    def clean_title(self) -> str:
        return self.cleaned_data["title"].strip()

    def clean_body(self) -> str:
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write a note.")
        return body

    def clean_action(self) -> str:
        value = (self.cleaned_data.get("action") or "").strip()
        if value and value not in TrackPost.Action.values:
            raise forms.ValidationError("Choose whether to add, replace, or remove.")
        return value

    def clean(self):
        cleaned = super().clean()
        action = cleaned.get("action") or ""
        target = (cleaned.get("target") or "").strip()
        item = (cleaned.get("item") or "").strip()
        if action in {TrackPost.Action.REPLACE, TrackPost.Action.REMOVE} and not target:
            self.add_error("target", "Choose the stop this is about.")
        if action in {TrackPost.Action.ADD, TrackPost.Action.REPLACE} and not item:
            self.add_error("item", "Choose a book or a movie.")
        cleaned["action"] = action
        cleaned["target"] = target
        cleaned["item"] = item
        return cleaned


class ReplyForm(forms.Form):
    body = forms.CharField(
        label="Reply",
        max_length=NOTE_LIMIT,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Reply"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)
        self.fields["body"].widget.attrs["placeholder"] = "Reply"

    def clean_body(self) -> str:
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write a reply.")
        return body
