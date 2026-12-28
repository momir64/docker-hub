from urllib.parse import urlencode

from django import forms

SORT_CHOICES = [("newest", "Newest"), ("oldest", "Oldest"), ("name", "Name"), ("size", "Largest")]
DEFAULT_SORT = "newest"


class TagFilterForm(forms.Form):
    q = forms.CharField(label="Name", required=False)
    # Not a ChoiceField, an unknown order in the URL is ignored without an error.
    sort = forms.Field(label="Sort by", widget=forms.Select(choices=SORT_CHOICES), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_valid()

    def clean_sort(self):
        sort = self.cleaned_data["sort"]
        return sort if sort in dict(SORT_CHOICES) else DEFAULT_SORT

    @property
    def query(self):
        return self.cleaned_data.get("q", "")

    @property
    def order(self):
        return self.cleaned_data["sort"]

    def query_string(self, page=1):
        """Query string of a page of the list with this filter and order, empty for the default list."""
        params = {"q": self.query, "sort": self.order, "page": page}
        defaults = {"q": "", "sort": DEFAULT_SORT, "page": 1}
        changed = {key: value for key, value in params.items() if value != defaults[key]}
        return f"?{urlencode(changed)}" if changed else ""
