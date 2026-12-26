from django.contrib.auth import forms as auth_forms
from django.core.exceptions import ValidationError


class PasswordChangeForm(auth_forms.PasswordChangeForm):
    error_messages = {
        **auth_forms.PasswordChangeForm.error_messages,
        "password_unchanged": "The new password must be different from the old one.",
    }

    def clean(self):
        cleaned_data = super().clean()
        new_password = cleaned_data.get("new_password1")
        if new_password and new_password == cleaned_data.get("old_password"):
            error = ValidationError(self.error_messages["password_unchanged"], code="password_unchanged")
            self.add_error("new_password1", error)
        return cleaned_data

    def save(self, commit=True):
        self.user.must_change_password = False
        return super().save(commit=commit)
