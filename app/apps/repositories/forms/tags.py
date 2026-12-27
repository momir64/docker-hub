from django import forms

SORT_CHOICES = [("newest", "Newest"), ("oldest", "Oldest"), ("name", "Name"), ("size", "Largest")]


class TagFilterForm(forms.Form):
    q = forms.CharField(label="Name", required=False)
    sort = forms.ChoiceField(label="Sort by", choices=SORT_CHOICES, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_valid()

    @property
    def query(self):
        return self.cleaned_data.get("q", "")

    @property
    def order(self):
        """An unknown order in the URL is ignored."""
        return self.cleaned_data.get("sort") or "newest"
