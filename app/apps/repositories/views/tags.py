from apps.core.placeholders import PlaceholderView


class RepositoryTagsView(PlaceholderView):
    template_name = "repositories/detail/tags/tags.html"


class TagDeleteView(PlaceholderView):
    template_name = "repositories/detail/tags/tag_delete/tag_delete.html"
