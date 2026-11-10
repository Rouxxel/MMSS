"""
#############################################################################
### Auth router
###
### @file auth_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The optional access gate: one shared token, exchanged for a signed HTTP-only cookie. This
protects one person on one machine. It does not make internet exposure safe.
"""

#Third-party imports
from fastapi import APIRouter, Request, Response

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.auth import gate
from src.models.system import AuthMe, LoginRequest
from src.utils.limiter import limiter as SlowLimiter
from src.utils.problem_details import MmssError
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("auth")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("auth", "login"), status_code=204)
@SlowLimiter.limit(limit_for("auth", "login"))
def login(request: Request, response: Response, body: LoginRequest) -> None:
    """Sign in with the access token. A wrong token gives no hint."""
    if not gate.token_required() or not gate.token_matches(body.token.get_secret_value()):
        raise MmssError("auth-required", 401, "Sign in to continue.")
    value, max_age = gate.make_cookie()
    response.set_cookie(gate.COOKIE_NAME, value, max_age=max_age, httponly=True, samesite="lax", path="/")


@router.post(route_path("auth", "logout"), status_code=204)
@SlowLimiter.limit(limit_for("auth", "logout"))
def logout(request: Request, response: Response) -> None:
    """Sign out."""
    response.delete_cookie(gate.COOKIE_NAME, path="/")


@router.get(route_path("auth", "me"), response_model=AuthMe)
@SlowLimiter.limit(limit_for("auth", "me"))
def get_me(request: Request) -> AuthMe:
    """Whether a token is required and whether the caller is signed in."""
    required = gate.token_required()
    return AuthMe(required=required, signed_in=(not required) or gate.is_signed_in(request))
