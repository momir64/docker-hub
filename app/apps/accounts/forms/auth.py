from django import forms
from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError

from apps.accounts.models import User
from apps.accounts.services import validate_new_email, validate_new_username


class RegistrationForm(forms.Form):
    """After validation `cleaned_data` holds exactly the arguments of `services.register_user`."""

    allow_reserved = False

    username = forms.CharField(
        help_text="4 to 30 letters and digits. It cannot be changed later.",
        widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none", "autofocus": True}),
    )
    email = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    first_name = forms.CharField(
        max_length=150, required=False, widget=forms.TextInput(attrs={"autocomplete": "given-name"})
    )
    last_name = forms.CharField(
        max_length=150, required=False, widget=forms.TextInput(attrs={"autocomplete": "family-name"})
    )
    password = forms.CharField(
        strip=False,
        help_text=password_validation.password_validators_help_text_html(),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password_confirmation = forms.CharField(
        strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"})
    )

    def clean_username(self):
        username = self.cleaned_data["username"].lower()
        validate_new_username(username, allow_reserved=self.allow_reserved)
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        validate_new_email(email)
        return email

    def clean(self):
        cleaned_data = super().clean()
        confirmation = cleaned_data.pop("password_confirmation", None)
        password = cleaned_data.get("password")
        if password and confirmation and password != confirmation:
            self.add_error("password_confirmation", ValidationError("The passwords do not match.", "password_mismatch"))
        if password:
            self._validate_password(password)
        return cleaned_data

    def _validate_password(self, password):
        # The validators refuse a password that looks like the username, the email or the name.
        values = {name: self.cleaned_data.get(name, "") for name in ("username", "email", "first_name", "last_name")}
        try:
            password_validation.validate_password(password, User(**values))
        except ValidationError as error:
            self.add_error("password", error)


class LoginForm(forms.Form):
    """Follows the interface of Django's AuthenticationForm that LoginView needs: `request` and `get_user`."""

    identifier = forms.CharField(
        label="Username or email",
        max_length=254,
        widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none", "autofocus": True}),
    )
    password = forms.CharField(
        strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"})
    )

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.user = None

    def clean(self):
        cleaned_data = super().clean()
        identifier, password = cleaned_data.get("identifier"), cleaned_data.get("password")
        if identifier and password:
            self.user = authenticate(self.request, username=identifier, password=password)
            if self.user is None:
                # The same answer for a wrong password and an unknown user, so nobody can find out who has an account.
                raise ValidationError("Wrong username, email or password.", code="invalid_login")
        return cleaned_data

    def get_user(self):
        return self.user
