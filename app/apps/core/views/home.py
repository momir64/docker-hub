from django.shortcuts import redirect

from apps.core.placeholders import PlaceholderView


class HomeView(PlaceholderView):
    template_name = "core/home/home.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("repositories:official_list" if request.user.is_admin else "repositories:mine")
        return super().dispatch(request, *args, **kwargs)
