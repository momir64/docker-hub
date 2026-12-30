from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

handler403 = "apps.core.views.errors.handler403"
handler404 = "apps.core.views.errors.handler404"
handler500 = "apps.core.views.errors.handler500"

urlpatterns = [
    path("", include("apps.core.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("explore/", include("apps.explore.urls")),
    path("", include("apps.repositories.urls")),
    path("orgs/", include("apps.organizations.urls")),
    path("registry/", include("apps.registry.urls")),
    path("analytics/", include("apps.analytics.urls")),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
