from django import forms


class MultilineField(forms.CharField):
    """Text of several lines. The browser sends a line break as two characters, here it is one."""

    widget = forms.Textarea(attrs={"rows": 3})

    def to_python(self, value):
        return super().to_python(value).replace("\r\n", "\n")
