from django import forms

from apps.accounts.badges import BADGE_FIELDS


class UserSearchForm(forms.Form):
    q = forms.CharField(label="Username or email", required=False)


class BadgeForm(forms.Form):
    """One switch of the component `badge_switches`. It sends the wanted state, so sending it twice changes nothing."""

    badge = forms.ChoiceField(choices=[(badge.value, badge.label) for badge in BADGE_FIELDS])
    enabled = forms.BooleanField(required=False)
