from django.utils.cache import patch_vary_headers

DIALOG_FRAGMENT = "common/layout/dialog_fragment.html"


class DialogMixin:
    """A page that `dialogs.js` can also open in a modal: for its requests only the dialog is rendered."""

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        # The same address has two answers, the browser must not show the cached fragment as a page
        patch_vary_headers(response, ["X-Requested-With"])
        return response

    def get_context_data(self, **kwargs):
        if self.request.headers.get("X-Requested-With") == "XMLHttpRequest":
            kwargs.setdefault("dialog_layout", DIALOG_FRAGMENT)
        return super().get_context_data(**kwargs)


def confirm_name_error(request, name):
    """Server check of the component `confirm_delete`: the error to show, or an empty string when the name matches."""
    return "" if request.POST.get("confirm_name") == name else "The name does not match."
