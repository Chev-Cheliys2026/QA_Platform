from django.urls import path

from contexts.skills.api.views import (
    CandidatePassportView,
    MyClaimRevokeView,
    MyClaimsView,
    MyPassportView,
    SkillsView,
)

urlpatterns = [
    path("skills", SkillsView.as_view(), name="skills-list"),
    path("me/claims", MyClaimsView.as_view(), name="my-claims"),
    path("me/claims/<uuid:claim_id>", MyClaimRevokeView.as_view(), name="my-claim-revoke"),
    path("me/passport", MyPassportView.as_view(), name="my-passport"),
    path(
        "candidates/<uuid:public_id>/passport",
        CandidatePassportView.as_view(),
        name="candidate-passport",
    ),
]
