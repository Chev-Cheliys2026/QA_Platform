from django.utils.cache import patch_vary_headers
from rest_framework.response import Response


def privacy_headers(response: Response) -> Response:
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    patch_vary_headers(response, ("Cookie",))
    return response
