from django.shortcuts import render


def handler403(request, exception):
    return render(request, "common/errors/403.html", status=403)
