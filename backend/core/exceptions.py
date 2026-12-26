"""
Custom exception handlers for the API
"""

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response


class OptimisticConcurrencyException(APIException):
    """Raised when optimistic concurrency control fails (ETag mismatch)"""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Resource has been modified. Please refresh and try again."
    default_code = "conflict"


class SoftDeletedResourceException(APIException):
    """Raised when accessing soft-deleted resources"""

    status_code = status.HTTP_404_NOT_FOUND
    default_detail = "Resource has been deleted."
    default_code = "not_found"


def custom_exception_handler(exc, context):
    """
    API exception handler.

    Keeps DRF's standard error body, which the frontend reads: "detail"
    for general errors and one list of messages per field for validation
    errors (for example {"title": ["This field is required."]}).
    """
    from rest_framework.views import exception_handler

    return exception_handler(exc, context)
