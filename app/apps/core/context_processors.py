from django.conf import settings


def registry_public_host(request):
    return {"REGISTRY_PUBLIC_HOST": settings.REGISTRY_PUBLIC_HOST}
