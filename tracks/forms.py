from django import forms

from accounts.forms import style_fields
from tracks.backdrops import PHOTO, choices_for
from tracks.models import TrackFollow, TrackSkip

PICTURE_LIMIT = 5 * 1024 * 1024


class TrackForm(forms.Form):
    title = forms.CharField(max_length=120)
    description = forms.CharField(
        max_length=600,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    backdrop = forms.ChoiceField(widget=forms.RadioSelect)
    image = forms.ImageField(required=False)
    slugs = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, track=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.track = track
        self.fields["backdrop"].choices = choices_for(track)
        style_fields(self)
        self.fields["backdrop"].widget.attrs.pop("class", None)
        self.fields["backdrop"].widget.attrs.pop("placeholder", None)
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
            self.add_error("backdrop", "Choose a picture to upload, or pick a colour.")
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
