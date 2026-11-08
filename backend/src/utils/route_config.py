"""
#############################################################################
### Route configuration helpers
###
### @file route_config.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Small helpers that read router prefix, tag, route path, and rate limits from
``config_file.json`` so routers never hard-code them. One resource (router file)
can own several routes, each with its own limit.
"""

#Other files imports
from src.core_specs.configuration.config_loader import config_loader


def resource_cfg(resource: str) -> dict:
    """Return the config block of one resource (prefix, tag, routes)."""
    return config_loader["endpoints"][resource]


def route_cfg(resource: str, route: str) -> dict:
    """Return the config block of one route of a resource."""
    return config_loader["endpoints"][resource]["routes"][route]


def route_path(resource: str, route: str) -> str:
    """Return the path of a route relative to the resource prefix."""
    return route_cfg(resource, route)["endpoint_route"]


def limit_for(resource: str, route: str) -> str:
    """Return the SlowAPI limit string, for example ``600/m``."""
    cfg = route_cfg(resource, route)
    return f"{cfg['request_limit']}/{cfg['unit_of_time_for_limit']}"
