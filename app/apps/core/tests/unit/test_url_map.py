from django.test import SimpleTestCase
from django.urls import resolve, reverse

URL_MAP = {
    "core:home": ("/", {}),
    "core:style_guide": ("/ui/", {}),
    "core:style_guide_dialog": ("/ui/dialog/", {}),
    "accounts:register": ("/accounts/register/", {}),
    "accounts:login": ("/accounts/login/", {}),
    "accounts:logout": ("/accounts/logout/", {}),
    "accounts:password_change": ("/accounts/password/", {}),
    "accounts:profile": ("/accounts/profile/", {}),
    "accounts:profile_edit": ("/accounts/profile/edit/", {}),
    "accounts:admin_list": ("/accounts/admins/", {}),
    "accounts:admin_create": ("/accounts/admins/new/", {}),
    "accounts:user_search": ("/accounts/users/", {}),
    "accounts:user_badges": ("/accounts/users/alice/badges/", {"username": "alice"}),
    "explore:search": ("/explore/", {}),
    "repositories:mine": ("/repositories/", {}),
    "repositories:create": ("/repositories/new/", {}),
    "repositories:official_list": ("/repositories/official/", {}),
    "repositories:official_create": ("/repositories/official/new/", {}),
    "repositories:detail": ("/r/alice/app/", {"owner": "alice", "name": "app"}),
    "repositories:tags": ("/r/alice/app/tags/", {"owner": "alice", "name": "app"}),
    "repositories:tag_delete": ("/r/alice/app/tags/v1/delete/", {"owner": "alice", "name": "app", "tag": "v1"}),
    "repositories:settings": ("/r/alice/app/settings/", {"owner": "alice", "name": "app"}),
    "repositories:delete": ("/r/alice/app/delete/", {"owner": "alice", "name": "app"}),
    "repositories:star": ("/r/alice/app/star/", {"owner": "alice", "name": "app"}),
    "repositories:official_detail": ("/_/app/", {"name": "app"}),
    "repositories:official_tags": ("/_/app/tags/", {"name": "app"}),
    "repositories:official_tag_delete": ("/_/app/tags/v1/delete/", {"name": "app", "tag": "v1"}),
    "repositories:official_settings": ("/_/app/settings/", {"name": "app"}),
    "repositories:official_delete": ("/_/app/delete/", {"name": "app"}),
    "repositories:official_star": ("/_/app/star/", {"name": "app"}),
    "organizations:list": ("/orgs/", {}),
    "organizations:create": ("/orgs/new/", {}),
    "organizations:admin_list": ("/orgs/admin/", {}),
    "organizations:detail": ("/orgs/app/", {"namespace": "app"}),
    "organizations:image": ("/orgs/app/image/", {"namespace": "app"}),
    "organizations:settings": ("/orgs/app/settings/", {"namespace": "app"}),
    "organizations:deactivate": ("/orgs/app/deactivate/", {"namespace": "app"}),
    "organizations:badges": ("/orgs/app/badges/", {"namespace": "app"}),
    "organizations:members": ("/orgs/app/members/", {"namespace": "app"}),
    "organizations:member_add": ("/orgs/app/members/add/", {"namespace": "app"}),
    "organizations:member_remove": ("/orgs/app/members/alice/remove/", {"namespace": "app", "username": "alice"}),
    "organizations:teams": ("/orgs/app/teams/", {"namespace": "app"}),
    "organizations:team_create": ("/orgs/app/teams/new/", {"namespace": "app"}),
    "organizations:team_detail": ("/orgs/app/teams/1/", {"namespace": "app", "team_id": 1}),
    "organizations:team_edit": ("/orgs/app/teams/1/edit/", {"namespace": "app", "team_id": 1}),
    "organizations:team_delete": ("/orgs/app/teams/1/delete/", {"namespace": "app", "team_id": 1}),
    "organizations:team_member_add": ("/orgs/app/teams/1/members/add/", {"namespace": "app", "team_id": 1}),
    "organizations:team_member_remove": (
        "/orgs/app/teams/1/members/alice/remove/",
        {"namespace": "app", "team_id": 1, "username": "alice"},
    ),
    "organizations:team_permission_set": ("/orgs/app/teams/1/permissions/", {"namespace": "app", "team_id": 1}),
    "registry:token": ("/registry/token/", {}),
    "registry:events": ("/registry/events/", {}),
    "analytics:search": ("/analytics/", {}),
    "core:health": ("/health/", {}),
}


class UrlMapTests(SimpleTestCase):
    def test_every_route_of_the_url_map_reverses_and_resolves_to_its_name(self):
        for name, (path, kwargs) in URL_MAP.items():
            with self.subTest(name=name):
                self.assertEqual(reverse(name, kwargs=kwargs), path)
                self.assertEqual(resolve(path).view_name, name)
