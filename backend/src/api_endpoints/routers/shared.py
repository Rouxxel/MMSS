"""
#############################################################################
### Shared router helpers
###
### @file shared.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Small pieces reused by the routers: OpenAPI error response descriptions and a
helper that documents binary responses (video, JPEG frames).
"""

#Native imports
from typing import Any

#Other files imports
from src.models.common import ProblemDetails

"""OPENAPI HELPERS-----------------------------------------------------------"""
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {"model": ProblemDetails, "description": "Not found"},
    422: {"model": ProblemDetails, "description": "Validation error"},
}


def binary_response(media_type: str, description: str) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses` entry for a binary 200 response of the given media type."""
    return {
        200: {
            "description": description,
            "content": {media_type: {"schema": {"type": "string", "format": "binary"}}},
        }
    }
