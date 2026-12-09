import uuid
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from contexts.evidence.selectors import passport_evidence
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import (
    DigestSessionAuthentication,
    authenticated_user,
    optional_authenticated_user_id,
)
from contexts.identity.selectors import get_user_email_and_locale
from contexts.profiles.policies import can_view_profile
from contexts.profiles.selectors import find_profile_by_public_id
from contexts.skills.api.serializers import (
    ClaimCreateSerializer,
    ClaimSerializer,
    OwnerPassportSerializer,
    PassportSerializer,
    TaxonomySerializer,
)
from contexts.skills.models import Skill, SkillClaim
from contexts.skills.selectors import list_active_claims, list_localized_skills
from contexts.skills.services import revoke_claim, set_claim
from platform_api.problems import problem
from platform_api.responses import privacy_headers
from platform_api.skill_levels import level_rank


def locale_for_request(request: Request, user_id: uuid.UUID | None = None) -> str:
    if user_id is not None:
        return get_user_email_and_locale(user_id)[1]
    return request.query_params.get("locale", "uz-Latn-UZ")


def claim_payloads(user_id: uuid.UUID, locale: str) -> list[dict[str, object]]:
    _, localized = list_localized_skills(locale)
    names = {skill.id: skill for skill in localized}
    return [
        {
            "id": claim.id,
            "skill_id": claim.skill_id,
            "slug": names[claim.skill_id].slug,
            "name": names[claim.skill_id].name,
            "level": claim.level,
            "source": claim.source,
        }
        for claim in list_active_claims(user_id)
        if claim.skill_id in names
    ]


def passport_payload(
    user_id: uuid.UUID, locale: str, *, owner: bool, include_booking_source: bool = False
) -> dict[str, object]:
    entries = passport_evidence(user_id, owner=owner, include_booking_source=include_booking_source)
    _, localized = list_localized_skills(locale)
    names = {skill.slug: skill for skill in localized}
    active: dict[str, dict[str, object]] = {}
    for entry in entries:
        if entry["status"] != "active":
            continue
        levels = active.setdefault(
            str(entry["skill_slug"]), {"platform_level": None, "employer_level": None}
        )
        key = f"{entry['issuer_type']}_level"
        if level_rank(entry["confirmed_level"]) > level_rank(levels.get(key)):
            levels[key] = entry["confirmed_level"]
    return {
        "claimed": claim_payloads(user_id, locale),
        "course": [],
        "verified": [
            {
                "id": skill.id,
                "slug": skill.slug,
                "name": skill.name,
                "aliases": skill.aliases,
                "prerequisite_ids": skill.prerequisite_ids,
                **active[skill.slug],
            }
            for skill in localized
            if skill.slug in active
        ],
        "evidence": [
            {
                **entry,
                "skill": names[slug].name if (slug := str(entry["skill_slug"])) in names else slug,
            }
            for entry in entries
        ],
    }


class SkillsView(APIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(responses={200: TaxonomySerializer})
    def get(self, request: Request) -> Response:
        taxonomy, skills = list_localized_skills(locale_for_request(request))
        return Response(
            {
                "version": taxonomy.version,
                "skills": [
                    {
                        "id": skill.id,
                        "slug": skill.slug,
                        "name": skill.name,
                        "aliases": skill.aliases,
                        "prerequisite_ids": skill.prerequisite_ids,
                    }
                    for skill in skills
                ],
            }
        )


class MyClaimsView(AuthenticatedView):
    @extend_schema(responses={200: ClaimSerializer(many=True)})
    def get(self, request: Request) -> Response:
        user = authenticated_user(request)
        return privacy_headers(Response(claim_payloads(user.id, user.locale)))

    @extend_schema(request=ClaimCreateSerializer, responses={201: ClaimSerializer})
    def post(self, request: Request) -> Response:
        serializer = ClaimCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            claim = set_claim(user_id=authenticated_user(request).id, **serializer.validated_data)
        except ValueError, Skill.DoesNotExist:
            return problem(
                request, code="validation_failed", status_code=422, detail="Claim is invalid."
            )
        payload = claim_payloads(claim.user_id, authenticated_user(request).locale)
        item = next(value for value in payload if value["id"] == claim.id)
        return privacy_headers(Response(item, status=201))


class MyClaimRevokeView(AuthenticatedView):
    @extend_schema(responses={204: None})
    def delete(self, request: Request, claim_id: uuid.UUID) -> Response:
        try:
            revoke_claim(user_id=authenticated_user(request).id, claim_id=claim_id)
        except SkillClaim.DoesNotExist:
            return problem(request, code="not_found", status_code=404, detail="Not found.")
        return privacy_headers(Response(status=204))


class MyPassportView(AuthenticatedView):
    @extend_schema(responses={200: OwnerPassportSerializer})
    def get(self, request: Request) -> Response:
        user = authenticated_user(request)
        return privacy_headers(
            Response(
                passport_payload(user.id, user.locale, owner=True, include_booking_source=True)
            )
        )


class CandidatePassportView(APIView):
    authentication_classes = [DigestSessionAuthentication]
    permission_classes: list[type[Any]] = []

    @extend_schema(responses={200: PassportSerializer})
    def get(self, request: Request, public_id: uuid.UUID) -> Response:
        profile = find_profile_by_public_id(public_id)
        viewer_user_id = optional_authenticated_user_id(request)
        if profile is None or not can_view_profile(profile, viewer_user_id):
            return privacy_headers(
                problem(request, code="not_found", status_code=404, detail="Not found.")
            )
        return privacy_headers(
            Response(
                passport_payload(
                    profile.user_id,
                    locale_for_request(request, viewer_user_id),
                    owner=viewer_user_id == profile.user_id,
                )
            )
        )
