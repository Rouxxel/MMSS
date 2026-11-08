"""
#############################################################################
### Auth router
###
### @file auth_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Optional access gate for live use. Stub behavior until B7: login always succeeds
and no gate is required.
"""

#Third-party imports
from fastapi import APIRouter, Request

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.system import AuthMe, LoginRequest
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("auth")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("auth", "login"), status_code=204)
@SlowLimiter.limit(limit_for("auth", "login"))
def login(request: Request, body: LoginRequest) -> None:
    """Sign in with the access token."""
    return None


@router.post(route_path("auth", "logout"), status_code=204)
@SlowLimiter.limit(limit_for("auth", "logout"))
def logout(request: Request) -> None:
    """Sign out."""
    return None


@router.get(route_path("auth", "me"), response_model=AuthMe)
@SlowLimiter.limit(limit_for("auth", "me"))
def get_me(request: Request) -> AuthMe:
    """Whether a token is required and whether the caller is signed in."""
    return AuthMe(required=False, signed_in=True)
