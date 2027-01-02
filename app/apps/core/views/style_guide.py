import re
from datetime import UTC, datetime
from types import SimpleNamespace

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.messages.storage.base import Message
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect
from django.template import engines
from django.template.loader import get_template
from django.views.generic import TemplateView

from apps.core.dialogs import DialogMixin, confirm_name_error

DOCUMENTATION = re.compile(r"{% comment %}\s*(.*?)\s*{% endcomment %}", re.DOTALL)
SAMPLE_NAME = "alice/web"

# Parameters of the include tag, one entry for each example. The page shows the code and renders it.
EXAMPLES = {
    "badge": [f'kind="{kind}"' for kind in ("official", "verified", "sponsored", "private", "public")],
    "badge_switches": ['target=publisher action_url="/ui/"'],
    "card": [
        'title="Pull" template="common/components/copy_command/copy_command.html" command="docker pull nginx"',
        'title="Tags" template="common/components/empty_state/empty_state.html" text="No tags yet"',
        'title="List" template="common/components/table_toolbar/table_toolbar.html" filter_form=filter_form',
    ],
    "confirm_delete": [
        'text="Delete the tag latest?" cancel_url="/ui/"',
        "confirm_name=repo.registry_path error=confirm_error",
    ],
    "copy_command": ['command="docker pull nginx"'],
    "empty_state": [
        'icon="sell" title="No tags yet" text="Push an image." action_url="/ui/" action_label="How to push"'
    ],
    "form": ['form=form submit_label="Create" cancel_url="/ui/"'],
    "messages": ["messages=sample_messages"],
    "org_avatar": ["organization=organization", 'organization=organization size="lg"'],
    "page_title": [
        'title=repo subtitle="Small web server" actions="core/style_guide/sample_actions/sample_actions.html"'
    ],
    "pagination": ["page_obj=page_obj"],
    "repo_card": ["repo=repo"],
    "table_toolbar": [
        "filter_form=filter_form is_filtered=is_filtered clear_url=request.path"
        ' template="common/components/repo_card/repo_card.html"'
    ],
}


class SampleForm(forms.Form):
    name = forms.CharField(help_text="Lowercase letters and digits.")
    visibility = forms.ChoiceField(choices=[("PUBLIC", "Public"), ("PRIVATE", "Private")], widget=forms.RadioSelect)


def sample_form(data):
    form = SampleForm(data)
    for name in list(form.errors)[:1]:
        # The page is long, this scrolls it back to the form
        form.fields[name].widget.attrs["autofocus"] = True
    return form


class SampleFilterForm(forms.Form):
    q = forms.CharField(label="Name", required=False)
    visibility = forms.ChoiceField(choices=[("", "All"), ("PRIVATE", "Private")], required=False)


class SampleRepository(SimpleNamespace):
    def __str__(self):
        return self.registry_path


class SampleUser(SimpleNamespace):
    def __str__(self):
        return self.username


def sample_repository():
    return SampleRepository(
        registry_path=SAMPLE_NAME,
        get_absolute_url="/ui/",
        description="Small web server",
        visibility="PUBLIC",
        is_official=False,
        owner_user=SimpleNamespace(verified_publisher=True, sponsored_oss=True),
        star_count=3,
        updated_at=datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
    )


def documentation(path):
    match = DOCUMENTATION.search(get_template(path).template.source)
    return match.group(1) if match else ""


class DebugOnlyMixin:
    def dispatch(self, request, *args, **kwargs):
        if not settings.DEBUG:
            raise Http404
        return super().dispatch(request, *args, **kwargs)


class StyleGuideView(DebugOnlyMixin, TemplateView):
    """Every shared component with sample objects, without the database."""

    template_name = "core/style_guide/style_guide.html"

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sample = self.sample_context()
        context["components"] = [
            {
                "name": name,
                "documentation": documentation(f"common/components/{name}/{name}.html"),
                "examples": [self.example(name, parameters, sample) for parameters in examples],
            }
            for name, examples in EXAMPLES.items()
        ]
        return context

    def sample_context(self):
        request = self.request
        typed_name = "confirm_name" in request.POST
        return {
            "confirm_error": confirm_name_error(request, SAMPLE_NAME) if typed_name else "",
            "filter_form": SampleFilterForm(request.GET),
            "form": sample_form(request.POST if "name" in request.POST else None),
            "is_filtered": any(request.GET.get(name) for name in SampleFilterForm.base_fields),
            "organization": SimpleNamespace(name="Acme Corporation", image=None),
            "page_obj": Paginator(range(100), 25).get_page(request.GET.get("page")),
            "publisher": SampleUser(username="alice", verified_publisher=True, sponsored_oss=False),
            "repo": sample_repository(),
            "sample_messages": [
                Message(messages.SUCCESS, "The repository was created."),
                Message(messages.INFO, "The registry is being synchronized."),
                Message(messages.WARNING, "The tag was already deleted."),
                Message(messages.ERROR, "The registry is not available."),
            ],
        }

    def example(self, name, parameters, sample):
        path = f"common/components/{name}/{name}.html"
        code = f'{{% include "{path}" with {parameters} %}}' if parameters else f'{{% include "{path}" %}}'
        return {"code": code, "html": engines["django"].from_string(code).render(sample, self.request)}


class SampleDialogView(DebugOnlyMixin, DialogMixin, TemplateView):
    template_name = "core/style_guide/sample_dialog/sample_dialog.html"
    extra_context = {"confirm_name": SAMPLE_NAME}

    def post(self, request, *args, **kwargs):
        error = confirm_name_error(request, SAMPLE_NAME)
        if error:
            return self.render_to_response(self.get_context_data(error=error))
        messages.success(request, "The name was right. This is only an example, nothing was deleted.")
        return redirect("core:style_guide")
