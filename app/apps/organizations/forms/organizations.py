from django import forms

from apps.core.fields import MultilineField
from apps.organizations.services import IMAGE_EXTENSIONS, validate_image, validate_new_namespace


class OrganizationForm(forms.Form):
    name = forms.CharField(
        label="Organization name",
        min_length=2,
        max_length=50,
        help_text="The name people see, for example Acme Corporation.",
        widget=forms.TextInput(attrs={"autocomplete": "organization"}),
    )
    description = MultilineField(max_length=200, required=False)
    # Called a logo on the pages, an image is a Docker image there.
    # Not an ImageField, it would open the file with Pillow before the size is checked.
    image = forms.FileField(
        label="Logo",
        required=False,
        help_text="PNG, JPG or WebP, at most 2 MB.",
        widget=forms.FileInput(attrs={"accept": ",".join(f"image/{name.lower()}" for name in IMAGE_EXTENSIONS)}),
    )

    def clean_image(self):
        image = self.cleaned_data["image"]
        if image:
            validate_image(image)
        return image


class OrganizationCreateForm(OrganizationForm):
    """After validation `cleaned_data` holds the arguments of `services.create_organization` without the owner."""

    namespace = forms.CharField(
        label="Organization namespace",
        max_length=30,
        help_text=(
            "The official, unique ID of your organization, 4 to 30 letters and digits. "
            "All images you push will appear within this namespace. This cannot be changed later."
        ),
        widget=forms.TextInput(attrs={"autocapitalize": "none", "autocomplete": "off", "autofocus": True}),
    )
    field_order = ["namespace", "name", "description", "image"]

    def clean_namespace(self):
        namespace = self.cleaned_data["namespace"].lower()
        validate_new_namespace(namespace)
        return namespace


class OrganizationSettingsForm(OrganizationForm):
    """After validation `cleaned_data` holds the arguments of `services.update_organization`."""

    remove_image = forms.BooleanField(
        label="Remove logo",
        required=False,
        # The label next to it is shown as a button, see settings_form.html.
        widget=forms.CheckboxInput(attrs={"class": "btn-check", "autocomplete": "off"}),
    )

    def __init__(self, *args, has_image, **kwargs):
        super().__init__(*args, **kwargs)
        if not has_image:
            del self.fields["remove_image"]

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("image") and cleaned_data.get("remove_image"):
            self.add_error(
                "remove_image", forms.ValidationError("Upload a new logo or remove the current one, not both.", "both")
            )
        return cleaned_data


class OrganizationSearchForm(forms.Form):
    q = forms.CharField(label="Name or namespace", required=False)
