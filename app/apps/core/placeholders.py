from django.http import HttpResponse
from django.shortcuts import render
from django.views import View


class PlaceholderView(View):
    template_name = None

    def dispatch(self, request, *args, **kwargs):
        if self.template_name is None:
            return HttpResponse("Not implemented", status=501, content_type="text/plain")
        return render(request, self.template_name, status=501)
