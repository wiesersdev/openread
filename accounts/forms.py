from allauth.account.forms import (
    ChangePasswordForm,
    LoginForm,
    ResetPasswordForm,
    ResetPasswordKeyForm,
    SignupForm,
)
from django import forms
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string

from common.languages import READING_LANGUAGES, clean_language_list, language_name


class ReadingLanguagesWidget(forms.Widget):
    """An ordered list of languages, with a dropdown of every language still available."""

    def render(self, name, value, attrs=None, renderer=None):
        if isinstance(value, list):
            codes = [str(code) for code in value]
        else:
            codes = [part.strip().lower() for part in str(value or "").split(",") if part.strip()]
        codes = [code for code in codes if code in READING_LANGUAGES]
        chosen = [(code, language_name(code)) for code in codes]
        remaining = [(code, language_name(code)) for code in READING_LANGUAGES if code not in codes]
        return render_to_string(
            "accounts/reading_languages.html",
            {
                "name": name,
                "field_id": (attrs or {}).get("id"),
                "codes": codes,
                "chosen": chosen,
                "remaining": remaining,
            },
        )


def style_fields(form) -> None:
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, forms.FileInput):
            widget.attrs.pop("class", None)
            widget.attrs.pop("placeholder", None)
            continue
        css = "check" if isinstance(widget, forms.CheckboxInput) else "form-control"
        widget.attrs["class"] = css
        if not isinstance(widget, forms.CheckboxInput):
            widget.attrs["placeholder"] = " "


class OpenReadSignupForm(SignupForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        email = self.fields["email"]
        email.label = "Email address"
        email.widget.attrs["placeholder"] = "name@example.com"
        email.widget.attrs["autofocus"] = True
        self.fields["password1"].help_text = ""
        self.fields["password1"].widget.attrs["placeholder"] = "Password"
        self.fields["password2"].label = "Repeat password"
        self.fields["password2"].widget.attrs["placeholder"] = "Repeat password"
        style_fields(self)


class OpenReadLoginForm(LoginForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        login = self.fields["login"]
        login.label = "Email address"
        login.widget.attrs["placeholder"] = "name@example.com"
        self.fields["password"].help_text = ""
        self.fields["password"].widget.attrs["placeholder"] = "Password"
        if "remember" in self.fields:
            self.fields["remember"].label = "Remember me"
        style_fields(self)


class OpenReadResetPasswordForm(ResetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        email = self.fields.get("email")
        if email:
            email.label = "Email address"
            email.widget.attrs["placeholder"] = "name@example.com"
        style_fields(self)


class OpenReadResetPasswordKeyForm(ResetPasswordKeyForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)


class OpenReadChangePasswordForm(ChangePasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)


STUDY_FIELDS = [
    "Literature",
    "Classics",
    "Fiction",
    "Poetry",
    "History",
    "Philosophy",
    "Ethics",
    "Politics",
    "Science",
    "Biology",
    "Mathematics",
    "Evolution",
    "Nature",
    "Psychology",
    "Relationships",
    "Romance",
    "Mythology",
    "Biography",
    "Memoir",
    "Art",
    "Sport",
    "Self-help",
]
STUDY_FIELD_LIMIT = 8


def study_field_label(value: str) -> str:
    if value in STUDY_FIELDS:
        return value
    return value[:1].upper() + value[1:] if value else value


def study_field_choices(*, saved=None) -> list[tuple[str, str]]:
    fields = list(STUDY_FIELDS)
    for field in saved or []:
        if field and field not in fields:
            fields.append(field)
    return [(field, study_field_label(field)) for field in fields]


class ProfileForm(forms.Form):
    name = forms.CharField(max_length=100)
    tagline = forms.CharField(max_length=100, required=False, label="One line about you")
    location = forms.CharField(max_length=100, required=False, label="Where you are")
    bio = forms.CharField(max_length=600, required=False, widget=forms.Textarea(attrs={"rows": 4}))
    study_fields = forms.MultipleChoiceField(
        required=False,
        label="You know most about",
        help_text="Pick up to 8. They show on your profile.",
        choices=study_field_choices(),
        widget=forms.CheckboxSelectMultiple,
    )
    site_language = forms.CharField(
        required=False,
        label="Site language",
        help_text="The interface is English for now. This is saved for later.",
    )
    reading_languages = forms.CharField(
        required=False,
        label="Reading languages",
        help_text="A book is listed only when it has a title in one of these, the most wanted first.",
        widget=ReadingLanguagesWidget,
    )
    photo = forms.ImageField(required=False, help_text="JPEG, PNG or WebP, up to 2 MB.")
    clear_photo = forms.BooleanField(required=False, label="Remove photo")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        saved = list(user.study_fields) if user is not None else []
        if self.is_bound:
            saved.extend(self.data.getlist("study_fields") if hasattr(self.data, "getlist") else [])
        elif self.initial.get("study_fields"):
            saved.extend(self.initial["study_fields"])
        self.fields["study_fields"].choices = study_field_choices(saved=saved)
        style_fields(self)
        self.fields["study_fields"].widget.attrs.pop("class", None)
        self.fields["study_fields"].widget.attrs.pop("placeholder", None)
        self.fields.pop("site_language", None)
        if "photo" in self.fields:
            self.fields["photo"].widget.attrs["accept"] = "image/jpeg,image/png,image/webp"
            self.order_fields(
                [
                    "photo",
                    "clear_photo",
                    "name",
                    "tagline",
                    "location",
                    "bio",
                    "study_fields",
                    "reading_languages",
                ]
            )
        if user is not None and not user.photo and "clear_photo" in self.fields:
            self.fields.pop("clear_photo")

    def clean_bio(self) -> str:
        return self.cleaned_data["bio"].strip()

    def clean_reading_languages(self) -> list[str]:
        codes = clean_language_list(self.cleaned_data["reading_languages"])
        unknown = [code for code in codes if code not in READING_LANGUAGES]
        if unknown:
            raise ValidationError("Choose a language from the list.")
        return codes

    def clean_study_fields(self) -> list[str]:
        allowed = {value for value, _label in self.fields["study_fields"].choices}
        chosen = []
        for field in self.cleaned_data["study_fields"]:
            if field in allowed and field not in chosen:
                chosen.append(field)
        if len(chosen) > STUDY_FIELD_LIMIT:
            raise ValidationError(f"Choose at most {STUDY_FIELD_LIMIT}.")
        return chosen

    def clean_photo(self):
        upload = self.cleaned_data.get("photo")
        if not upload:
            return upload
        from django.core.exceptions import ValidationError
        from PIL import Image, UnidentifiedImageError

        if upload.size > 2_000_000:
            raise ValidationError("Choose a picture smaller than 2 MB.")
        try:
            image = Image.open(upload)
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValidationError("Upload a JPEG, PNG or WebP picture.")
            image.verify()
        except ValidationError:
            raise
        except (UnidentifiedImageError, OSError) as exc:
            raise ValidationError("Upload a JPEG, PNG or WebP picture.") from exc
        upload.seek(0)
        return upload


class WelcomeForm(ProfileForm):
    """The profile step after signup. Reading languages stay as they are."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("reading_languages", "clear_photo"):
            self.fields.pop(name, None)
