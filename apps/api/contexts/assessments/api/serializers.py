from typing import Any

from rest_framework import serializers

from contexts.assessments.rubric import WEIGHTS

SCENARIO_REQUIREMENTS = {
    "BOOKING-CANCEL-001": "booking",
    "BOOKING-CANCEL-002": "booking",
    "BOOKING-CANCEL-003": "booking",
    "BOOKING-REFUND-001": "booking",
    "BOOKING-REFUND-002": "booking",
    "BOOKING-REFUND-003": "booking",
    "ORDER-STATE-001": "orders",
    "ORDER-STATE-002": "orders",
    "ORDER-STATE-003": "orders",
    "SHOP-CART-PRICE-001": "cart",
    "SHOP-CART-QTY-002": "cart",
    "SHOP-FILTER-PRICE-004": "catalog",
    "SHOP-CHECKOUT-EMAIL-006": "checkout",
    "SHOP-ORDER-AUTH-009": "orders",
}


class ReportSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=160)
    severity = serializers.ChoiceField(choices=["low", "medium", "high", "critical"])
    preconditions = serializers.CharField(max_length=1500)
    environment = serializers.CharField(max_length=240)
    build = serializers.CharField(max_length=110)
    steps = serializers.ListField(
        child=serializers.CharField(max_length=400), min_length=1, max_length=15
    )
    expected = serializers.CharField(max_length=1500)
    actual = serializers.CharField(max_length=1500)
    evidence_refs = serializers.ListField(
        child=serializers.CharField(max_length=200), max_length=10
    )
    impact = serializers.CharField(max_length=1500)
    reproducibility = serializers.ChoiceField(choices=["always", "sometimes", "once"])
    area = serializers.ChoiceField(choices=["cart", "catalog", "checkout", "orders", "booking"])
    requirement = serializers.ChoiceField(choices=list(SCENARIO_REQUIREMENTS))

    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        if "requirement" in attrs and "area" in attrs:
            if SCENARIO_REQUIREMENTS.get(str(attrs["requirement"])) != attrs["area"]:
                raise serializers.ValidationError({"area": "Area does not match the requirement."})
        if self.partial:
            return attrs
        if attrs.get("expected") == attrs.get("actual"):
            raise serializers.ValidationError(
                {"actual": "Expected and actual results must differ."}
            )
        return attrs


class ResultSerializer(serializers.Serializer[Any]):
    band = serializers.CharField()
    total = serializers.IntegerField()
    criteria = serializers.DictField(child=serializers.IntegerField())
    notes = serializers.CharField()
    reproduced = serializers.BooleanField()


class CreatedSubmissionSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    state = serializers.CharField()
    version = serializers.IntegerField()
    report = ReportSerializer()
    rubric = serializers.CharField()


class RevisionGuidanceSerializer(serializers.Serializer[Any]):
    criterion = serializers.CharField(max_length=64)
    reviewed_version = serializers.IntegerField(min_value=1)
    notes = serializers.CharField()


class SubmissionSerializer(CreatedSubmissionSerializer):
    attempt_remaining = serializers.IntegerField()
    next_attempt_at = serializers.DateTimeField(allow_null=True)
    result = ResultSerializer(allow_null=True)
    revision_feedback = serializers.CharField(allow_null=True)
    revision_guidance = RevisionGuidanceSerializer(allow_null=True)
    can_appeal = serializers.BooleanField()


class ReportHistoryCursorSerializer(serializers.Serializer[Any]):
    before = serializers.IntegerField(required=False, min_value=1, max_value=2_147_483_647)


class ReportVersionSummarySerializer(serializers.Serializer[Any]):
    number = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    submitted_at = serializers.DateTimeField(allow_null=True)
    reviewed_at = serializers.DateTimeField(allow_null=True)
    verdict = serializers.CharField(allow_null=True)


class ReportHistorySerializer(serializers.Serializer[Any]):
    versions = ReportVersionSummarySerializer(many=True)
    next_before = serializers.IntegerField(allow_null=True)


class HistoricalReportSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(default="")
    environment = serializers.CharField(default="")
    preconditions = serializers.CharField(default="")
    steps = serializers.ListField(child=serializers.CharField(), default=list)
    expected = serializers.CharField(default="")
    actual = serializers.CharField(default="")
    impact = serializers.CharField(default="")


class ReportVersionSerializer(ReportVersionSummarySerializer):
    report = HistoricalReportSerializer(source="payload")
    notes = serializers.CharField(allow_null=True)


class SubmitSerializer(serializers.Serializer[Any]):
    version = serializers.IntegerField(min_value=1)


class AssignSerializer(serializers.Serializer[Any]):
    reviewer_id = serializers.UUIDField()


class ScoreSerializer(serializers.Serializer[Any]):
    criteria = serializers.DictField(
        child=serializers.IntegerField(min_value=0, max_value=max(WEIGHTS.values()))
    )
    notes = serializers.CharField(max_length=2000)


class FinalizeSerializer(serializers.Serializer[Any]):
    confirmed = serializers.BooleanField()
    return_for_revision = serializers.BooleanField(default=False)
    revision_criterion = serializers.CharField(max_length=64, required=False)


class AppealSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=1500)


class AssignmentSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    stage = serializers.CharField()


class ReportSimilaritySerializer(serializers.Serializer[Any]):
    report_id = serializers.UUIDField()
    score = serializers.IntegerField(min_value=1, max_value=100)


class QueueItemSerializer(AssignmentSerializer):
    report = ReportSerializer()
    rubric = serializers.CharField()
    weights = serializers.DictField(child=serializers.IntegerField())
    suggested_score = serializers.IntegerField()
    trace_supported = serializers.BooleanField()
    similarity = ReportSimilaritySerializer(allow_null=True)
    scored = serializers.BooleanField()
    appeal_reason = serializers.CharField(allow_null=True)


class StaffQueueItemSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    state = serializers.CharField()
