from django import forms

from accounts.forms import style_fields
from catalogue.models import Work
from suggestions.models import Suggestion


class SuggestionForm(forms.Form):
    kind = forms.ChoiceField(
        choices=Suggestion.Kind.choices,
        initial=Suggestion.Kind.BOOK,
        required=False,
        label="This is a",
    )
    title = forms.CharField(max_length=300)
    author = forms.CharField(max_length=200, required=False, label="Author or director")
    year = forms.IntegerField(required=False, min_value=-3000, max_value=2100)
    url = forms.URLField(required=False, label="Link")
    note = forms.CharField(max_length=1000, required=False, widget=forms.Textarea(attrs={"rows": 3}))
    difficulty = forms.ChoiceField(choices=Work.Difficulty.choices, initial=Work.Difficulty.CHALLENGING, required=False)
    ol_work = forms.CharField(max_length=20, required=False, label="Open Library work id")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)

    def clean_title(self) -> str:
        return self.cleaned_data["title"].strip()

    def clean_author(self) -> str:
        return self.cleaned_data["author"].strip()

    def clean_ol_work(self) -> str:
        value = self.cleaned_data["ol_work"].strip().upper()
        if value and not (value.startswith("OL") and value.endswith("W") and value[2:-1].isdigit()):
            raise forms.ValidationError("An Open Library work id looks like OL450063W.")
        return value

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind") or Suggestion.Kind.BOOK
        cleaned["kind"] = kind
        if kind == Suggestion.Kind.BOOK and not cleaned.get("author"):
            self.add_error("author", "Add the author.")
        if kind == Suggestion.Kind.MOVIE:
            cleaned["ol_work"] = ""
            cleaned["difficulty"] = cleaned.get("difficulty") or Work.Difficulty.CHALLENGING
        elif not cleaned.get("difficulty"):
            cleaned["difficulty"] = Work.Difficulty.CHALLENGING
        return cleaned


class DecisionForm(forms.Form):
    status = forms.ChoiceField(choices=Suggestion.Status.choices)
    reason = forms.CharField(max_length=500, required=False, widget=forms.Textarea(attrs={"rows": 2}))
    difficulty = forms.ChoiceField(choices=Work.Difficulty.choices, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("status") == Suggestion.Status.REJECTED and not (cleaned.get("reason") or "").strip():
            self.add_error("reason", "Say why it was turned down.")
        return cleaned
