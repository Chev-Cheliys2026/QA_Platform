from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.platform.learning import complete_lesson, progress_for
from contexts.platform.models import LearningPoint, LessonCompletion
from contexts.platform.points import point_history
from platform_api.responses import privacy_headers


class LessonCompletionSerializer(serializers.Serializer[Any]):
    lesson = serializers.ChoiceField(choices=LessonCompletion.Lesson.values)


class LearningProgressSerializer(serializers.Serializer[Any]):
    lessons = serializers.ListField(
        child=serializers.ChoiceField(choices=LessonCompletion.Lesson.values)
    )
    labs = serializers.IntegerField()
    level = serializers.IntegerField()
    points = serializers.IntegerField()
    next_level_at = serializers.IntegerField(allow_null=True)
    achievements = serializers.ListField(child=serializers.CharField())


class MyLearningProgressView(AuthenticatedView):
    @extend_schema(responses=LearningProgressSerializer)
    def get(self, request: Request) -> Response:
        return self._response(request)

    @extend_schema(request=LessonCompletionSerializer, responses=LearningProgressSerializer)
    def post(self, request: Request) -> Response:
        serializer = LessonCompletionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        complete_lesson(authenticated_user(request).id, serializer.validated_data["lesson"])
        return self._response(request)

    @staticmethod
    def _response(request: Request) -> Response:
        return Response(
            progress_for(authenticated_user(request).id),
            headers={"Cache-Control": "private, no-store", "Vary": "Cookie"},
        )


class LearningPointQuery(serializers.Serializer[Any]):
    page = serializers.IntegerField(default=1, min_value=1, max_value=1000000)


class LearningPointSerializer(serializers.Serializer[Any]):
    event = serializers.ChoiceField(choices=LearningPoint.Event.choices)
    source_label = serializers.CharField()
    points = serializers.IntegerField()
    earned_at = serializers.DateTimeField()


class LearningPointHistorySerializer(serializers.Serializer[Any]):
    entries = LearningPointSerializer(many=True)
    has_next = serializers.BooleanField()
    page = serializers.IntegerField()


class MyLearningPointsView(AuthenticatedView):
    @extend_schema(parameters=[LearningPointQuery], responses=LearningPointHistorySerializer)
    def get(self, request: Request) -> Response:
        query = LearningPointQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = point_history(authenticated_user(request).id, query.validated_data["page"])
        return privacy_headers(Response(LearningPointHistorySerializer(result).data))
