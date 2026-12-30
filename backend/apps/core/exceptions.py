from rest_framework.views import exception_handler
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework import status
import logging

logger = logging.getLogger(__name__)

def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if isinstance(exc, ValidationError):
        custom_data = {
            "error": "Validation Error",
            "status_code": 422,
            "details": exc.detail
        }
        return Response(custom_data, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

    if response is not None:
        response.data = {
            "error": exc.__class__.__name__,
            "status_code": response.status_code,
            "details": response.data
        }
        return response

    logger.exception(f"Unhandled Exception in context: {context}", exc_info=exc)
    return Response(
        {
            "error": "InternalServerError",
            "status_code": 500,
            "details": "Une erreur inattendue est survenue sur le serveur."
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR
    )