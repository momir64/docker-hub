from django.contrib.auth.backends import ModelBackend

from apps.accounts.models import User


class UsernameOrEmailBackend(ModelBackend):
    """Accepts the email in place of the username, an `@` tells them apart because usernames cannot contain it."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and "@" in username:
            # An unknown email is passed on, so ModelBackend still hashes the password and takes the same time.
            username = self._username_of(username) or username
        return super().authenticate(request, username=username, password=password, **kwargs)

    @staticmethod
    def _username_of(email):
        return User.objects.filter(email=email.lower()).values_list("username", flat=True).first()
