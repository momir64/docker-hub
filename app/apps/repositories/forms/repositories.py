from django import forms

from apps.organizations.models import Organization
from apps.repositories.enums import Visibility

# Cannot clash with an organization, their namespaces have at least 4 characters.
OWNER_ME = "me"


def owner_choices(user):
    organizations = Organization.objects.filter(memberships__user=user).order_by("namespace")
    # The namespace is also the label, because two organizations may have the same name.
    namespaces = organizations.values_list("namespace", flat=True)
    return [(OWNER_ME, "Me"), *((namespace, namespace) for namespace in namespaces)]


class RepositorySettingsForm(forms.Form):
    # Only shown, a disabled field ignores what the browser sends.
    name = forms.CharField(required=False, disabled=True, help_text="The name cannot be changed.")
    description = forms.CharField(max_length=100, required=False)
    visibility = forms.ChoiceField(choices=Visibility.choices, initial=Visibility.PUBLIC, widget=forms.RadioSelect)


class OfficialCreateForm(RepositorySettingsForm):
    """The rules of a repository live in `services.create_repository`, the view adds its errors to this form."""

    name = forms.CharField(
        max_length=100, help_text="Lowercase letters and digits, optionally separated by a dot, underscore or hyphen."
    )


class RepositoryCreateForm(OfficialCreateForm):
    """An official repository has no owner, every other one belongs to the user or to an organization."""

    owner = forms.ChoiceField()
    field_order = ["owner", "name", "description", "visibility"]

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["owner"].choices = owner_choices(user)

    def clean_owner(self):
        owner = self.cleaned_data["owner"]
        return self.user if owner == OWNER_ME else Organization.objects.get(namespace=owner)


class OfficialFilterForm(forms.Form):
    q = forms.CharField(label="Name", required=False)

    @property
    def filters(self):
        """The filters that are set, an unknown value in the URL is ignored."""
        self.is_valid()
        return {name: value for name, value in self.cleaned_data.items() if value}


class RepositoryFilterForm(OfficialFilterForm):
    owner = forms.ChoiceField(required=False)
    visibility = forms.ChoiceField(choices=[("", "All"), *Visibility.choices], required=False)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["owner"].choices = [("", "All"), *owner_choices(user)]

    def clean_owner(self):
        owner = self.cleaned_data["owner"]
        return self.user.username if owner == OWNER_ME else owner
