from django.shortcuts import redirect
from django.views.generic import TemplateView


class HomeView(TemplateView):
    template_name = "core/home/home.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("repositories:official_list" if request.user.is_admin else "repositories:mine")
        return super().dispatch(request, *args, **kwargs)
