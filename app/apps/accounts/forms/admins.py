from apps.accounts.forms.auth import RegistrationForm


class AdminCreateForm(RegistrationForm):
    """The rules of the registration, but without the names and with the reserved usernames allowed."""

    allow_reserved = True
    first_name = None
    last_name = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].label = "Initial password"
        # The account is for somebody else, so the browser should not offer the data of the super admin.
        for name in ("username", "email"):
            self.fields[name].widget.attrs["autocomplete"] = "off"
