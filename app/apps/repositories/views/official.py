from apps.core.placeholders import PlaceholderView


class OfficialListView(PlaceholderView):
    template_name = "repositories/official_list/official_list.html"


class OfficialCreateView(PlaceholderView):
    template_name = "repositories/official_list/official_create/official_create.html"
