from django.views.generic import TemplateView

from apps.core.placeholders import PlaceholderView
from apps.repositories.views.repositories import RepositoryPageMixin


class RepositoryTagsView(RepositoryPageMixin, TemplateView):
    template_name = "repositories/detail/tags/tags.html"
    tab = "tags"


class TagDeleteView(PlaceholderView):
    template_name = "repositories/detail/tags/tag_delete/tag_delete.html"
