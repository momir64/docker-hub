from django.urls import path

from .views import admins, auth, password, profile, users

app_name = "accounts"

urlpatterns = [
    path("register/", auth.RegisterView.as_view(), name="register"),
    path("login/", auth.LoginView.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),

    path("password/", password.PasswordChangeView.as_view(), name="password_change"),

    path("profile/", profile.ProfileView.as_view(), name="profile"),
    path("profile/edit/", profile.ProfileEditView.as_view(), name="profile_edit"),
    path("admins/", admins.AdminListView.as_view(), name="admin_list"),
    path("admins/new/", admins.AdminCreateView.as_view(), name="admin_create"),

    path("users/", users.UserSearchView.as_view(), name="user_search"),
    path("users/<str:username>/badges/", users.UserBadgesView.as_view(), name="user_badges"),
]
