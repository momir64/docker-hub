from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import ListView, TemplateView

from apps.registry.exceptions import RegistryError
from apps.repositories.access import AccessLevel
from apps.repositories.forms.tags import TagFilterForm
from apps.repositories.models import Tag
from apps.repositories.services import delete_tag
from apps.repositories.views.repositories import RepositoryAccessMixin, RepositoryPageMixin


class RepositoryTagsView(RepositoryPageMixin, ListView):
    template_name = "repositories/detail/tags/tags.html"
    tab = "tags"
    paginate_by = 25

    def get_queryset(self):
        self.filter_form = TagFilterForm(self.request.GET)
        return self.repo.tags.filtered(q=self.filter_form.query).sorted_by(self.filter_form.order)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        can_delete = self.access >= AccessLevel.WRITE
        rows = [
            (tag, self.page_url("tag_delete", tag=tag.name) if can_delete else None) for tag in context["page_obj"]
        ]
        return context | {
            "rows": rows,
            "can_delete": can_delete,
            "filter_form": self.filter_form,
            "is_filtered": bool(self.filter_form.query),
            "tags_url": self.page_url("tags"),
        }


class TagDeleteView(LoginRequiredMixin, RepositoryAccessMixin, TemplateView):
    template_name = "repositories/detail/tags/tag_delete/tag_delete.html"
    required_access = AccessLevel.WRITE

    def get_context_data(self, **kwargs):
        tag = get_object_or_404(self.repo.tags, name=self.kwargs["tag"])
        return super().get_context_data(**kwargs) | {
            "tag": tag,
            "siblings": Tag.objects.sharing_digest_with(tag),
            "tags_url": self.page_url("tags"),
        }

    def post(self, request, *args, **kwargs):
        tag = get_object_or_404(self.repo.tags.select_related("repository"), name=kwargs["tag"])
        try:
            delete_tag(tag)
        except RegistryError:
            return self.render_to_response(self.get_context_data(registry_failed=True), status=503)
        messages.success(request, f"Tag {tag.name} has been deleted.")
        return redirect(self.page_url("tags"))
