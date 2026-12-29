from django import forms

from apps.organizations.services import IMAGE_EXTENSIONS, validate_image, validate_new_namespace


class OrganizationCreateForm(forms.Form):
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
    name = forms.CharField(
        label="Organization name",
        min_length=2,
        max_length=50,
        help_text="The name people see, for example Acme Corporation.",
        widget=forms.TextInput(attrs={"autocomplete": "organization"}),
    )
    description = forms.CharField(max_length=200, required=False, widget=forms.Textarea(attrs={"rows": 3}))
    # Not an ImageField, it would open the file with Pillow before the size is checked.
    image = forms.FileField(
        required=False,
        help_text="PNG, JPG or WebP, at most 2 MB.",
        widget=forms.FileInput(attrs={"accept": ",".join(f".{extension}" for extension in IMAGE_EXTENSIONS.values())}),
    )

    def clean_namespace(self):
        namespace = self.cleaned_data["namespace"].lower()
        validate_new_namespace(namespace)
        return namespace

    def clean_image(self):
        image = self.cleaned_data["image"]
        if image:
            validate_image(image)
        return image
