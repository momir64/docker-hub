# Frontend plan

Companion of [SPECIFICATION.md](SPECIFICATION.md) (section 9) and [STRUCTURE.md](STRUCTURE.md). It lists every page, dialog and component of the application, where its files live and which task builds it. The folder is `app/frontend/` (inside the Django service), template names and static URLs are relative to it. The placeholders already exist, each one a hello-world page that names itself, so a task replaces the content and keeps the path.

## 1. Principles

- **App shell:** a fixed vertical sidebar on the left and the page content next to it. There is no top header and no footer. The sidebar holds the logo, the navigation of the role and, at the bottom, the account block (profile, change password, logout).
- **Grouped by feature, shared parts in `common/`:** the top-level folders of `frontend/` are the features (named like the Django app that serves them: `core`, `accounts`, `explore`, `repositories`, `organizations`, `analytics`) and `common/`. Everything that two features use is in `common/`.
- **A subpage or a dialog lives inside the page it belongs to.** The folder tree mirrors the URL tree: the tags page of a repository is `repositories/detail/tags/`, the dialog that deletes a tag is `repositories/detail/tags/tag_delete/`. Deleting or moving a page takes its subpages and dialogs with it.
- **One folder per page, dialog and component.** The folder holds `<name>.html` and, only when needed, `<name>.css` and `<name>.js` with the same name. The folder name is the URL name.
- **Server-rendered Django templates, Bootstrap 5 and plain CSS and JavaScript.** No Node, no npm, no TypeScript, no Sass, no bundler, no build step. A build chain would add a Node stage to the Dockerfile and to CI for about ten small scripts. If the team wants them later, the layout stays and `.ts` or `.scss` files sit next to the `.html`.
- **Every page works without JavaScript.** JavaScript only improves it (copy button, modal dialogs, the query builder, the sidebar drawer). HTMX is optional and, if used, vendored in `common/assets/vendor/htmx/`.
- **`app/frontend/` is both the template directory and the static directory** (`TEMPLATES['DIRS']` and `STATICFILES_DIRS` point at it). A template name is the path under `frontend/` (`repositories/detail/detail.html`), the URL of a file is `/static/` plus the same path (`/static/repositories/detail/tags/tags.css`). `collectstatic` leaves the `.html` files out. Apps have no `templates/` and no `static/` folders.

Why features and not roles: Explore, the repository pages and the style of every list are shared by anonymous visitors, users and admins, and a role folder would either duplicate them or push them into `common/`. The role decides what the sidebar shows and what a view allows, the access column of the page tables says who may open a page.

## 2. Layout of `app/frontend/`

```
app/frontend/
  core/
    home/
    style_guide/
      sample_actions/
      sample_dialog/
  accounts/
    admin_list/
      admin_create/
    login/
    password_change/
    profile/
      profile_edit/
    register/
    user_search/
      user_list/
  explore/
    search/
  repositories/
    detail/
      detail_badges/
      settings/
        delete/  (dialog)
      tags/
        tag_delete/  (dialog)
        tags_list/
    mine/
      create/
      mine_list/
    official_list/
      official_cards/
      official_create/
    user/
      user_badges/
  organizations/
    admin_list/
      organization_list/
    detail/
      members/
        member_remove/  (dialog)
      settings/
        deactivate/  (dialog)
      teams/
        team_create/
        team_detail/
          team_delete/  (dialog)
          team_edit/
    list/
      create/
  analytics/
    search/
      query_builder/  (component)
  common/
    layout/       base.html  dialog_page.html  dialog_fragment.html
    errors/       403.html  404.html  500.html  503.html
    components/   sidebar  messages  page_title  card  form  pagination  empty_state  badge  repo_card  confirm_delete  copy_command  table_toolbar  badge_switches
    assets/       css/(tokens.css base.css buttons.css tables.css messages.css)  js/(app.js dialogs.js)  vendor/  img/
```

## 3. The app shell

`common/layout/base.html` renders `<div class="app-shell">` with the component `sidebar` on the left (fixed width, full height) and `<main class="app-content">` on the right (scrolls on its own). The blocks `page_title` and `content` are inside `<div class="app-column">`, a centred column of at most 75rem, so a page does not limit its own width unless it has to be narrower. The sidebar is visible for everybody, anonymous visitors included (they need Explore, Login and Register). Items a role cannot use are not rendered, never greyed out.

| Sidebar item                                     | Shown to                                    | URL name                                                      |
| ------------------------------------------------ | ------------------------------------------- | ------------------------------------------------------------- |
| Explore                                          | all roles                                   | `explore:search`                                              |
| Login, Register                                  | anonymous                                   | `accounts:login, accounts:register`                           |
| Repositories                                     | regular user                                | `repositories:mine`                                           |
| Organizations                                    | regular user                                | `organizations:list`                                          |
| Official repositories                            | admin, super admin                          | `repositories:official_list`                                  |
| Users                                            | admin, super admin                          | `accounts:user_search`                                        |
| Organizations (admin)                            | admin, super admin                          | `organizations:admin_list`                                    |
| Analytics                                        | admin, super admin                          | `analytics:search`                                            |
| Administrators                                   | super admin                                 | `accounts:admin_list`                                         |
| Profile (name and role), Change password, Logout | every signed-in role, bottom of the sidebar | `accounts:profile, accounts:password_change, accounts:logout` |

- The active item is highlighted. The logo at the top links to `core:home`. Icons are Material Symbols (spec 9).
- Logout is a small POST form (spec 2, state changes only by POST), styled like a link.
- Below 768 px the sidebar becomes a drawer that a menu button in the top left corner of the content opens (the Bootstrap offcanvas, no script of ours). Without JavaScript the sidebar simply stays on top of the content.
- List pages have no title, the sidebar says where you are. The page of one object (a repository, an organization, a team) starts with the component `page_title` inside the content, it is not a site header. The button that creates something is fixed in the bottom right corner.
- Login, registration and password change have no sidebar: UI-01 wraps the sidebar of `base.html` in a `sidebar` block, those pages override it with only the logo in the top left corner and centre their form.
- The look is dark and Material-like, built from Bootstrap dark mode, its floating labels, switches and pagination (spec 9).

## 4. How a page is built

```django
{% extends "common/layout/base.html" %}
{% load static %}
{% block title %}Analytics{% endblock %}
{% block page_css %}<link rel="stylesheet" href="{% static 'analytics/search/search.css' %}">{% endblock %}
{% block page_js %}<script type="module" src="{% static 'analytics/search/search.js' %}"></script>{% endblock %}
{% block content %}
<section class="page page-analytics-search">...</section>
{% endblock %}
```

- Blocks of `base.html`: `title`, `page_title`, `content`, `page_css`, `page_js`.
- The root element of a page carries `page page-<feature>-<page>`. Every selector of the page CSS starts with that class, so page files cannot leak into each other. Colors only from `tokens.css`, spacing with Bootstrap utilities, no inline styles.
- **Subpages extend their parent page.** `repositories/detail/detail.html` is the shell of a repository (header with `owner/name`, badges, tabs Overview, Tags, Settings) and defines the block `repository_tab`. The tags and settings pages are inside its folder and start with `{% extends "repositories/detail/detail.html" %}`. The organization works the same way (`organizations/detail/detail.html`, block `organization_tab`, children members, teams, team pages and settings). The content of the parent page itself (repository overview, organization repositories) is the default content of that block, anything outside the block shows on every subpage. A child that adds its own CSS or JS starts its `page_css` or `page_js` block with `{{ block.super }}`.
- CSS that a second page needs moves to the matching file in `common/assets/css/` (`base`, `buttons`, `tables`, `messages`). JavaScript that a second page needs becomes a component with its own `.js`.
- JavaScript files are ES modules loaded with `<script type="module">`: no globals, no jQuery, no inline scripts. A file looks for its root element by the scope class and does nothing when it is absent.
- Views pass data, templates only show it. Template names are never built from user input.

## 5. Dialogs

A dialog is a confirmation step: the user is asked before something irreversible happens. A dialog is also a real URL, so it works without JavaScript. Its folder is inside the page that opens it.

- Without JavaScript the link opens the dialog as a page: the dialog template extends `common/layout/dialog_page.html`.
- With JavaScript `common/assets/js/dialogs.js` intercepts links marked `data-dialog`, fetches the same URL with the header `X-Requested-With: XMLHttpRequest` and shows the answer in a Bootstrap modal. The view mixin `DialogMixin` (`app/apps/core/dialogs.py`) sets the context variable `dialog_layout` to `common/layout/dialog_fragment.html` for that request, and every dialog template starts with `{% extends dialog_layout|default:"common/layout/dialog_page.html" %}`.
- The form inside the dialog posts normally, the server answers with a redirect (success) or with the dialog again (an error, for example a wrong typed name).
- The typed-name field and the warning text come from the component `confirm_delete`, a dialog adds only what is specific to it.
- A fragment loaded into a modal cannot bring its own `<script>`, so `dialogs.js` imports the module scripts that the fragment links and calls their exported `setUp(container)`. A script of a dialog therefore puts its work in `setUp` and calls `setUp(document)` itself for the page path.
- A typed name is checked on the server with `confirm_name_error(request, name)` of `app/apps/core/dialogs.py`. A Cancel link marked `data-dialog-cancel` closes the modal.
- Anything that is not a confirmation is a page, including forms such as create team or edit team.

## 6. `common/`

| Folder                               | Contents                                                                                               | Task        |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------ | ----------- |
| `common/layout/base.html`            | Page shell: left sidebar, content area, blocks `title`, `page_title`, `content`, `page_css`, `page_js` | UI-01 (S1)  |
| `common/layout/dialog_page.html`     | Full-page wrapper of a dialog (no JavaScript path)                                                     | UI-01 (S1)  |
| `common/layout/dialog_fragment.html` | Modal body wrapper of a dialog (JavaScript path)                                                       | UI-01 (S1)  |
| `common/errors/403.html`             | error handlers of `app/config/urls.py`                                                                 | UI-01 (S1)  |
| `common/errors/404.html`             | error handlers of `app/config/urls.py`                                                                 | UI-01 (S1)  |
| `common/errors/500.html`             | error handlers of `app/config/urls.py`                                                                 | UI-01 (S1)  |
| `common/errors/503.html`             | shown by the registry-unavailable middleware                                                           | REG-05 (S2) |

### Components

Used through `{% include "common/components/<name>/<name>.html" with ... %}` with the parameters documented in `/ui/` (the style guide page). A component that has a `.js` or `.css` links it itself at the top of its own template (a `<link>` or `<script type="module">` in the body is valid, and a module script runs once even if the component is included twice), so a page can never forget it. The sidebar is linked by `base.html`, and scripts of dialogs are loaded by `dialogs.js`.

| Component        | Extra files         | Purpose                                                                                                                    | Task        |
| ---------------- | ------------------- | -------------------------------------------------------------------------------------------------------------------------- | ----------- |
| `sidebar`        | `sidebar.css`       | Left vertical navigation built from the role (FR-CORE-2), account block and logout at the bottom, drawer on narrow screens | UI-01 (S1)  |
| `messages`       | `messages.js`       | Django messages as alerts, shown in the top right corner. The errors of a form are shown only in the form                  | UI-01 (S1)  |
| `page_title`     | -                   | Heading of an object page: title, subtitle, actions                                                                        | UI-01 (S1)  |
| `card`           | -                   | Bordered content block                                                                                                     | UI-01 (S1)  |
| `form`           | -                   | Crispy form with submit and cancel                                                                                         | UI-01 (S1)  |
| `pagination`     | -                   | Pager that keeps the query string                                                                                          | UI-01 (S1)  |
| `empty_state`    | -                   | Icon, text and action for empty lists                                                                                      | UI-01 (S1)  |
| `badge`          | -                   | Official, verified, sponsored, private, public                                                                             | UI-01 (S1)  |
| `org_avatar`     | -                   | Image of an organization or the first letter of its name                                                                   | ORG-01 (S1) |
| `repo_card`      | -                   | Repository summary used by Explore, Repositories and the organization page                                                 | UI-01 (S1)  |
| `confirm_delete` | `confirm_delete.js` | Typed-name or plain confirmation used by the five dialogs                                                                  | UI-01 (S1)  |
| `copy_command`   | `copy_command.js`   | Read-only command with a copy button                                                                                       | UI-01 (S1)  |
| `table_toolbar`  | -                   | Search above a list, filters in a card on the right                                                                        | UI-01 (S1)  |
| `badge_switches` | -                   | Two badge switches as POST forms (users and organizations)                                                                 | ACC-04 (S1) |

A part that only one page uses lives inside that page: `analytics/search/query_builder/` (`query_builder.css`, `query_builder.js`), click-based builder that writes the query text, ANA-04 (S3).

### Global styles

Split by topic, as small files in `common/assets/css/`, all linked by `base.html`.

| File           | Contents                                                                     |
| -------------- | ---------------------------------------------------------------------------- |
| `tokens.css`   | Design tokens (colors, radius, font) as CSS variables, mapped onto Bootstrap |
| `base.css`     | Page shell: sidebar plus content layout, typography, spacing helpers         |
| `buttons.css`  | Button variants (primary, destructive outline)                               |
| `tables.css`   | Table and list styles                                                        |
| `messages.css` | Alert and message styles                                                     |

## 7. Pages

29 pages. The path is the folder under `app/frontend/`, each folder holds `<name>.html`. Pages that serve two URL names (the official variants) are one template, the view decides.

### core

| Page          | Folder                            | URL name and path                       | Extra files                                | Access                                      | Task       |
| ------------- | --------------------------------- | --------------------------------------- | ------------------------------------------ | ------------------------------------------- | ---------- |
| Home          | `core/home/`                      | `core:home` `/`                         | `home.css`                                 | all, signed-in users are redirected by role | UI-01 (S1) |
| Style guide   | `core/style_guide/`               | `core:style_guide` `/ui/`               | `style_guide.css`, parts `sample_actions/` | DEBUG only                                  | UI-01 (S1) |
| Sample dialog | `core/style_guide/sample_dialog/` | `core:style_guide_dialog` `/ui/dialog/` | -                                          | DEBUG only                                  | UI-01 (S1) |

### accounts

| Page              | Folder                              | URL name and path                                 | Extra files       | Access                             | Task        |
| ----------------- | ----------------------------------- | ------------------------------------------------- | ----------------- | ---------------------------------- | ----------- |
| Login             | `accounts/login/`                   | `accounts:login` `/accounts/login/`               | -                 | anonymous                          | ACC-02 (S1) |
| Register          | `accounts/register/`                | `accounts:register` `/accounts/register/`         | -                 | anonymous                          | ACC-02 (S1) |
| Change password   | `accounts/password_change/`         | `accounts:password_change` `/accounts/password/`  | -                 | signed in, forced for new accounts | ACC-01 (S1) |
| Profile           | `accounts/profile/`                 | `accounts:profile` `/accounts/profile/`           | -                 | signed in                          | ACC-03 (S1) |
| Edit profile      | `accounts/profile/profile_edit/`    | `accounts:profile_edit` `/accounts/profile/edit/` | -                 | signed in                          | ACC-03 (S1) |
| Administrators    | `accounts/admin_list/`              | `accounts:admin_list` `/accounts/admins/`         | -                 | super admin                        | ACC-03 (S1) |
| New administrator | `accounts/admin_list/admin_create/` | `accounts:admin_create` `/accounts/admins/new/`   | -                 | super admin                        | ACC-03 (S1) |
| Users             | `accounts/user_search/`             | `accounts:user_search` `/accounts/users/`         | part `user_list/` | admins                             | ACC-04 (S1) |

### explore

| Page    | Folder            | URL name and path            | Extra files  | Access | Task        |
| ------- | ----------------- | ---------------------------- | ------------ | ------ | ----------- |
| Explore | `explore/search/` | `explore:search` `/explore/` | `search.css` | all    | EXP-01 (S1) |

### repositories

| Page                    | Folder                                        | URL name and path                                                                                                           | Extra files                   | Access                                  | Task        |
| ----------------------- | --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- | ----------------------------- | --------------------------------------- | ----------- |
| Repositories            | `repositories/mine/`                          | `repositories:mine` `/repositories/`                                                                                        | part `mine_list/`             | regular users, admins are redirected    | REP-02 (S2) |
| New repository          | `repositories/mine/create/`                   | `repositories:create` `/repositories/new/`                                                                                  | -                             | regular users                           | REP-02 (S2) |
| Official repositories   | `repositories/official_list/`                 | `repositories:official_list` `/repositories/official/`                                                                      | part `official_cards/`        | admins                                  | REP-06 (S2) |
| New official repository | `repositories/official_list/official_create/` | `repositories:official_create` `/repositories/official/new/`                                                                | -                             | admins                                  | REP-06 (S2) |
| User                    | `repositories/user/`                          | `repositories:user` `/u/<str:username>/`                                                                                    | part `user_badges/`           | all, only accounts with the role `USER` | REP-07 (S2) |
| Repository              | `repositories/detail/`                        | `repositories:detail` `/r/<str:owner>/<str:name>/`<br>`repositories:official_detail` `/_/<str:name>/`                       | part `detail_badges/`         | by access level                         | REP-03 (S2) |
| Tags                    | `repositories/detail/tags/`                   | `repositories:tags` `/r/<str:owner>/<str:name>/tags/`<br>`repositories:official_tags` `/_/<str:name>/tags/`                 | `tags.css`, part `tags_list/` | READ                                    | REP-04 (S2) |
| Repository settings     | `repositories/detail/settings/`               | `repositories:settings` `/r/<str:owner>/<str:name>/settings/`<br>`repositories:official_settings` `/_/<str:name>/settings/` | -                             | ADMIN                                   | REP-03 (S2) |

### organizations

| Page                  | Folder                                              | URL name and path                                                           | Extra files                                           | Access                               | Task        |
| --------------------- | --------------------------------------------------- | --------------------------------------------------------------------------- | ----------------------------------------------------- | ------------------------------------ | ----------- |
| Organizations         | `organizations/list/`                               | `organizations:list` `/orgs/`                                               | -                                                     | regular users, admins are redirected | ORG-01 (S1) |
| New organization      | `organizations/list/create/`                        | `organizations:create` `/orgs/new/`                                         | -                                                     | regular users                        | ORG-01 (S1) |
| Organizations (admin) | `organizations/admin_list/`                         | `organizations:admin_list` `/orgs/admin/`                                   | part `organization_list/`                             | admins                               | ACC-04 (S1) |
| Organization          | `organizations/detail/`                             | `organizations:detail` `/orgs/<str:namespace>/`                             | parts `detail_badges/`                                | all                                  | ORG-01 (S1) |
| Organization settings | `organizations/detail/settings/`                    | `organizations:settings` `/orgs/<str:namespace>/settings/`                  | `settings.css`, `settings.js`, parts `settings_form/` | owner                                | ORG-01 (S1) |
| Members               | `organizations/detail/members/`                     | `organizations:members` `/orgs/<str:namespace>/members/`                    | parts `members_list/`, `add_member/`                  | members, owner changes               | ORG-02 (S1) |
| Teams                 | `organizations/detail/teams/`                       | `organizations:teams` `/orgs/<str:namespace>/teams/`                        | -                                                     | members                              | ORG-03 (S1) |
| New team              | `organizations/detail/teams/team_create/`           | `organizations:team_create` `/orgs/<str:namespace>/teams/new/`              | -                                                     | owner                                | ORG-03 (S1) |
| Team                  | `organizations/detail/teams/team_detail/`           | `organizations:team_detail` `/orgs/<str:namespace>/teams/<int:team_id>/`    | -                                                     | members, owner changes               | ORG-03 (S1) |
| Edit team             | `organizations/detail/teams/team_detail/team_edit/` | `organizations:team_edit` `/orgs/<str:namespace>/teams/<int:team_id>/edit/` | -                                                     | owner                                | ORG-03 (S1) |

### analytics

| Page      | Folder              | URL name and path                | Extra files               | Access | Task        |
| --------- | ------------------- | -------------------------------- | ------------------------- | ------ | ----------- |
| Analytics | `analytics/search/` | `analytics:search` `/analytics/` | `search.css`, `search.js` | admins | ANA-03 (S3) |

## 8. Dialogs

5 dialogs, all of them confirmations. Everything else that changes data is a button that posts (member add, team member add and remove, badge switches, star, permission select) or an ordinary page.

| Dialog                  | Folder (inside the page that opens it)                | URL name and path                                                                                                                                         | Access | Asks                                                              | Task        |
| ----------------------- | ----------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ | ----------------------------------------------------------------- | ----------- |
| Delete tag              | `repositories/detail/tags/tag_delete/`                | `repositories:tag_delete` `/r/<str:owner>/<str:name>/tags/<str:tag>/delete/`<br>`repositories:official_tag_delete` `/_/<str:name>/tags/<str:tag>/delete/` | WRITE  | plain confirmation                                                | REP-04 (S2) |
| Delete repository       | `repositories/detail/settings/delete/`                | `repositories:delete` `/r/<str:owner>/<str:name>/delete/`<br>`repositories:official_delete` `/_/<str:name>/delete/`                                       | ADMIN  | typed repository name                                             | REP-05 (S2) |
| Deactivate organization | `organizations/detail/settings/deactivate/`           | `organizations:deactivate` `/orgs/<str:namespace>/deactivate/`                                                                                            | owner  | typed namespace                                                   | ORG-05 (S1) |
| Remove member           | `organizations/detail/members/member_remove/`         | `organizations:member_remove` `/orgs/<str:namespace>/members/<str:username>/remove/`                                                                      | owner  | plain confirmation, states that the user also leaves the teams    | ORG-02 (S1) |
| Delete team             | `organizations/detail/teams/team_detail/team_delete/` | `organizations:team_delete` `/orgs/<str:namespace>/teams/<int:team_id>/delete/`                                                                           | owner  | plain confirmation, states how many members and grants go with it | ORG-03 (S1) |

## 9. Routes without a template

| URL name                            | Answer                                                                              |
| ----------------------------------- | ----------------------------------------------------------------------------------- |
| `accounts:logout`                   | POST, redirects                                                                     |
| `accounts:user_badges`              | POST, redirects to the same page and search of the list                             |
| `organizations:badges`              | POST, redirects to the same page and search of the list                             |
| `organizations:member_add`          | POST, redirects to the members page (GET too, for a login after an expired session) |
| `organizations:team_member_add`     | POST, redirects to the team page                                                    |
| `organizations:team_member_remove`  | POST, redirects to the team page                                                    |
| `organizations:team_permission_set` | POST, redirects to the team page                                                    |
| `repositories:star`                 | POST, redirects back                                                                |
| `repositories:official_star`        | POST, redirects back                                                                |
| `registry:token`                    | JSON for the Docker CLI                                                             |
| `registry:events`                   | JSON webhook of the registry                                                        |
| `core:health`                       | plain text for the healthchecks                                                     |

## 10. Checklist for a page or dialog

- [ ] The template is the one named in this document, same folder, same file name.
- [ ] It extends the right parent (the base layout, or its parent page) and fills the blocks of section 4, the root element has the scope class.
- [ ] Shared parts come from components, there is no copied markup and no inline style.
- [ ] It works without JavaScript, JavaScript only enhances.
- [ ] Empty list, validation error and 403 or 404 state are designed, not only the happy path.
- [ ] A screenshot is in the pull request (spec 11.2).
