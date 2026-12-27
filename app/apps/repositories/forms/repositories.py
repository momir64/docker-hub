from django import forms

from apps.organizations.models import Organization
from apps.repositories.enums import Visibility

# Cannot clash with an organization, their names have at least 4 characters.
OWNER_ME = "me"


def owner_choices(user):
    organizations = Organization.objects.filter(memberships__user=user).order_by("name")
    return [(OWNER_ME, "Me"), *((name, name) for name in organizations.values_list("name", flat=True))]


class RepositorySettingsForm(forms.Form):
    description = forms.CharField(max_length=100, required=False)
    visibility = forms.ChoiceField(choices=Visibility.choices, initial=Visibility.PUBLIC, widget=forms.RadioSelect)


class RepositoryCreateForm(RepositorySettingsForm):
    """The rules of a repository live in `services.create_repository`, the view adds its errors to this form."""

    owner = forms.ChoiceField()
    name = forms.CharField(
        max_length=100, help_text="Lowercase letters and digits, optionally separated by a dot, underscore or hyphen."
    )
    field_order = ["owner", "name", "description", "visibility"]

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["owner"].choices = owner_choices(user)

    def clean_owner(self):
        owner = self.cleaned_data["owner"]
        return self.user if owner == OWNER_ME else Organization.objects.get(name=owner)


class RepositoryDeleteForm(forms.Form):
    name = forms.CharField(label="Repository name", widget=forms.TextInput(attrs={"autocomplete": "off"}))

    def __init__(self, *args, repo, **kwargs):
        super().__init__(*args, **kwargs)
        self.repo = repo

    def clean_name(self):
        name = self.cleaned_data["name"]
        if name != self.repo.name:
            raise forms.ValidationError("This is not the name of the repository.", code="wrong_name")
        return name


class RepositoryFilterForm(forms.Form):
    q = forms.CharField(label="Name", required=False)
    owner = forms.ChoiceField(required=False)
    visibility = forms.ChoiceField(choices=[("", "All"), *Visibility.choices], required=False)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["owner"].choices = [("", "All"), *owner_choices(user)]

    def clean_owner(self):
        owner = self.cleaned_data["owner"]
        return self.user.username if owner == OWNER_ME else owner

    @property
    def filters(self):
        """The filters that are set, an unknown owner or visibility in the URL is ignored."""
        self.is_valid()
        return {name: value for name, value in self.cleaned_data.items() if value}
