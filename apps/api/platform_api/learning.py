from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.platform.learning import complete_lesson, progress_for
from contexts.platform.models import LessonCompletion


class LessonCompletionSerializer(serializers.Serializer[Any]):
    lesson = serializers.ChoiceField(choices=LessonCompletion.Lesson.values)


class LearningProgressSerializer(serializers.Serializer[Any]):
    lessons = serializers.ListField(
        child=serializers.ChoiceField(choices=LessonCompletion.Lesson.values)
    )
    labs = serializers.IntegerField()
    level = serializers.IntegerField()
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
