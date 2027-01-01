from django import forms


class MemberSearchForm(forms.Form):
    q = forms.CharField(label="Username", min_length=2, required=False)
