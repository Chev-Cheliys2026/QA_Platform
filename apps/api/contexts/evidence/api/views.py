import uuid

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from contexts.evidence.api.serializers import (
    EvidenceVisibilitySerializer,
    OrganizationRevocationSerializer,
    PrivateEvidenceSourceSerializer,
    RevocationSerializer,
    VerifySerializer,
)
from contexts.evidence.models import Evidence
from contexts.evidence.selectors import (
    issuer_details,
    private_booking_evidence_source,
    records,
    status,
)
from contexts.evidence.services import revoke, revoke_organization_evidence, set_visibility
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.labs.selectors import published_training_slugs
from contexts.skills.selectors import list_localized_skills
from platform_api.problems import problem
from platform_api.responses import privacy_headers


def concealed(request: Request) -> Response:
    return privacy_headers(problem(request, code="not_found", status_code=404, detail="Not found."))


class VerifyView(APIView):
    @extend_schema(responses=VerifySerializer)
    def get(self, request: Request, evidence_id: uuid.UUID) -> Response:
        evidence = records(published_only=True).filter(id=evidence_id).first()
        if evidence is None:
            return concealed(request)
        _, skills = list_localized_skills(request.query_params.get("locale", "uz-Latn-UZ"))
        name = next(
            (skill.name for skill in skills if skill.slug == evidence.skill_slug),
            evidence.skill_slug,
        )
        version_id = evidence.template_version_id
        training_lab = (
            published_training_slugs({version_id}).get(version_id) if version_id else None
        )
        response = privacy_headers(
            Response(
                VerifySerializer(
                    {
                        "skill": name,
                        "training_lab": training_lab,
                        "issuer": evidence.issuer,
                        **issuer_details(evidence),
                        "issued_at": evidence.issued_at,
                        "valid_until": evidence.valid_until,
                        "status": status(evidence),
                    }
                ).data
            )
        )
        response["Referrer-Policy"] = "no-referrer"
        return response


class EvidenceSourceView(AuthenticatedView):
    @extend_schema(responses=PrivateEvidenceSourceSerializer)
    def get(self, request: Request, evidence_id: uuid.UUID) -> Response:
        source = private_booking_evidence_source(
            owner_id=authenticated_user(request).id, evidence_id=evidence_id
        )
        if source is None:
            return concealed(request)
        return privacy_headers(Response(PrivateEvidenceSourceSerializer(source).data))


class VisibilityView(AuthenticatedView):
    @extend_schema(request=EvidenceVisibilitySerializer, responses={204: None})
    def put(self, request: Request, evidence_id: uuid.UUID) -> Response:
        data = EvidenceVisibilitySerializer(data=request.data)
        if not data.is_valid():
            return privacy_headers(
                problem(
                    request, code="validation_failed", status_code=422, detail="Invalid visibility."
                )
            )
        try:
            set_visibility(
                authenticated_user(request).id, evidence_id, data.validated_data["published"]
            )
        except Evidence.DoesNotExist:
            return concealed(request)
        return privacy_headers(Response(status=204))


class RevokeView(AuthenticatedView):
    @extend_schema(request=RevocationSerializer, responses={204: None})
    def post(self, request: Request, evidence_id: uuid.UUID) -> Response:
        data = RevocationSerializer(data=request.data)
        if not data.is_valid():
            return privacy_headers(
                problem(
                    request,
                    code="validation_failed",
                    status_code=422,
                    detail="Invalid revocation reason.",
                )
            )
        try:
            revoke(authenticated_user(request).id, evidence_id, data.validated_data["reason"])
        except PermissionError:
            return privacy_headers(
                problem(request, code="forbidden", status_code=403, detail="Forbidden.")
            )
        except Evidence.DoesNotExist:
            return concealed(request)
        return privacy_headers(Response(status=204))


class RevokeOrganizationEvidenceView(AuthenticatedView):
    @extend_schema(request=RevocationSerializer, responses={200: OrganizationRevocationSerializer})
    def post(self, request: Request, organization_id: uuid.UUID) -> Response:
        data = RevocationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            count = revoke_organization_evidence(
                authenticated_user(request).id, organization_id, data.validated_data["reason"]
            )
        except PermissionError:
            return privacy_headers(
                problem(request, code="forbidden", status_code=403, detail="Forbidden.")
            )
        except Evidence.DoesNotExist:
            return concealed(request)
        return privacy_headers(Response({"revoked": count}))
