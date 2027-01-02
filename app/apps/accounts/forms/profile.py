from django import forms

from apps.accounts.services import validate_new_email
from apps.core.fields import MultilineField


class ProfileForm(forms.Form):
    """The username is not a field, so a posted one is ignored."""

    first_name = forms.CharField(
        max_length=150, required=False, widget=forms.TextInput(attrs={"autocomplete": "given-name"})
    )
    last_name = forms.CharField(
        max_length=150, required=False, widget=forms.TextInput(attrs={"autocomplete": "family-name"})
    )
    email = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    bio = MultilineField(max_length=200, required=False, help_text="Up to 200 characters.")

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        validate_new_email(email, user=self.user)
        return email
