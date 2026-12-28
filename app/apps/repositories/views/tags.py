from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import ListView, TemplateView

from apps.core.dialogs import DialogMixin
from apps.registry.exceptions import RegistryError
from apps.repositories.access import AccessLevel
from apps.repositories.forms.tags import TagFilterForm
from apps.repositories.services import delete_tag
from apps.repositories.views.repositories import RepositoryAccessMixin, RepositoryPageMixin

TAGS_PER_PAGE = 25
REGISTRY_ERROR = "The registry is not available right now, so nothing was deleted. Try again in a few minutes."


class RepositoryTagsView(RepositoryPageMixin, ListView):
    template_name = "repositories/detail/tags/tags.html"
    tab = "tags"
    paginate_by = TAGS_PER_PAGE

    def get_queryset(self):
        self.filter_form = TagFilterForm(self.request.GET)
        return self.repo.tags.filtered(q=self.filter_form.query).sorted_by(self.filter_form.order)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        can_delete = self.access >= AccessLevel.WRITE
        # The delete page returns to the same place in the list.
        query_string = self.filter_form.query_string(context["page_obj"].number)
        rows = [
            (tag, self.page_url("tag_delete", tag=tag.name) + query_string if can_delete else None)
            for tag in context["page_obj"]
        ]
        return context | {
            "rows": rows,
            "can_delete": can_delete,
            "filter_form": self.filter_form,
            "is_filtered": bool(self.filter_form.query),
            "tags_url": self.page_url("tags"),
        }


class TagDeleteView(DialogMixin, LoginRequiredMixin, RepositoryAccessMixin, TemplateView):
    template_name = "repositories/detail/tags/tag_delete/tag_delete.html"
    required_access = AccessLevel.WRITE

    def get_context_data(self, **kwargs):
        tag = get_object_or_404(self.repo.tags, name=self.kwargs["tag"])
        return super().get_context_data(**kwargs) | {
            "warning": f"Delete the tag {tag.name} of {self.repo}? This cannot be undone.",
            "tags_url": self.list_url(),
        }

    def list_url(self):
        """The list as it was before, or its last page when the deleted tag was alone on its page."""
        form = TagFilterForm(self.request.GET)
        tags = self.repo.tags.filtered(q=form.query).sorted_by(form.order)
        page = Paginator(tags, TAGS_PER_PAGE).get_page(self.request.GET.get("page"))
        return self.page_url("tags") + form.query_string(page.number)

    def post(self, request, *args, **kwargs):
        tag = get_object_or_404(self.repo.tags.select_related("repository"), name=kwargs["tag"])
        try:
            delete_tag(tag)
        except RegistryError:
            return self.render_to_response(self.get_context_data(error=REGISTRY_ERROR), status=503)
        messages.success(request, f"Tag {tag.name} has been deleted.")
        return redirect(self.list_url())
