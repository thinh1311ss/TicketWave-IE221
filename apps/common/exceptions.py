from django.db import OperationalError
from django.db.models.deletion import ProtectedError
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler


class BusinessError(APIException):
    status_code = 400
    default_code = 'business_error'
    default_detail = 'Invalid request'


class OutOfStock(BusinessError):
    default_code = 'out_of_stock'
    default_detail = 'The requested quantity exceeds available stock.'


class OrderUnauthorized(BusinessError):
    status_code = 403
    default_code = 'permission_denied'
    default_detail = 'You do not have permission to perform this action.'


def is_database_locked(error):
    message = str(error).lower()
    return 'database is locked' in message or 'database table is locked' in message


def api_exception_handler(exc, context):
    """Map protected deletes and database locks to HTTP errors."""
    if isinstance(exc, ProtectedError):
        return Response(
            {'detail': 'This record is in use and cannot be deleted.'},
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, OperationalError) and is_database_locked(exc):
        return Response(
            {'detail': 'The database is busy. Try again shortly.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
            headers={'Retry-After': '1'},
        )

    return exception_handler(exc, context)
