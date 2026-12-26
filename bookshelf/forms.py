from django import forms

from bookshelf.models import Reading, Watch


class StatusForm(forms.Form):
    status = forms.CharField(required=False)

    def clean_status(self) -> str | None:
        value = self.cleaned_data["status"].strip()
        if not value:
            return None
        if value not in Reading.Status.values:
            raise forms.ValidationError("Choose a status.")
        return value


class WatchForm(forms.Form):
    status = forms.CharField(required=False)

    def clean_status(self) -> str | None:
        value = self.cleaned_data["status"].strip()
        if not value:
            return None
        if value not in Watch.Status.values:
            raise forms.ValidationError("Choose a status.")
        return value


class OwnedForm(forms.Form):
    owned = forms.CharField(required=False)

    def clean_owned(self) -> bool:
        return self.cleaned_data["owned"] == "1"
