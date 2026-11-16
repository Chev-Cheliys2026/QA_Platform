from django.urls import path

from contexts.profiles.api.views import (
    MyGrantListCreateView,
    MyGrantRevokeView,
    MyProfileView,
    MyVisibilityView,
    PublicProfileView,
)

urlpatterns = [
    path("me/profile", MyProfileView.as_view(), name="my-profile"),
    path("me/visibility", MyVisibilityView.as_view(), name="my-visibility"),
    path("me/visibility-grants", MyGrantListCreateView.as_view(), name="my-grants"),
    path(
        "me/visibility-grants/<uuid:grant_id>/revoke",
        MyGrantRevokeView.as_view(),
        name="my-grant-revoke",
    ),
    path("candidates/<uuid:public_id>", PublicProfileView.as_view(), name="public-profile"),
]
