"""Custom DRF exception handler returning consistent {error, detail} JSON."""

import logging
from typing import Any

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from trucking.services.geocoding import GeocodingError
from trucking.services.routing import RoutingError

logger = logging.getLogger(__name__)


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Handle DRF, upstream provider, and unexpected exceptions as clean JSON."""
    if isinstance(exc, RoutingError):
        return Response(
            {"error": "routing_error", "detail": str(exc)},
            status=exc.status_code,
        )
    if isinstance(exc, GeocodingError):
        return Response(
            {"error": "geocoding_error", "detail": str(exc)},
            status=exc.status_code,
        )

    response = exception_handler(exc, context)
    if response is not None:
        return Response(
            {"error": "validation_error", "detail": response.data},
            status=response.status_code,
        )

    logger.error("Unhandled internal error: %s", type(exc).__name__)
    return Response(
        {"error": "internal_error", "detail": "Something went wrong"},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
