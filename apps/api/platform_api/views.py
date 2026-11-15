from typing import Any

import redis
from django.conf import settings
from django.db import connection
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

StatusSerializer = inline_serializer(
    name="PlatformStatus",
    fields={"status": serializers.CharField()},
)


class HealthView(APIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(responses={200: StatusSerializer})
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


class ReadinessView(APIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(responses={200: StatusSerializer, 503: StatusSerializer})
    def get(self, request: Request) -> Response:
        try:
            connection.ensure_connection()
            redis.Redis.from_url(settings.REDIS_URL, socket_timeout=1).ping()
        except Exception:  # noqa: BLE001 - readiness intentionally collapses dependency failures.
            return Response({"status": "unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"status": "ready"})
