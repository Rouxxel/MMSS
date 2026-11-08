"""
#############################################################################
### System router
###
### @file system_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

``GET /api/system``: read-only settings for the Settings page. Flags and names only.
It never returns keys, tokens, webhook URLs, or camera URLs.
"""

#Third-party imports
from fastapi import APIRouter, Request

#Other files imports
from src.core_specs.configuration.settings import get_settings, mmss_config
from src.models.system import (
    SystemDefaults, SystemInfo, SystemLimits, SystemRedaction,
)
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("system")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]])


@router.get(route_path("system", "get"), response_model=SystemInfo)
@SlowLimiter.limit(limit_for("system", "get"))
def get_system(request: Request) -> SystemInfo:
    """Return non-secret system information."""
    settings = get_settings()
    return SystemInfo(
        version=mmss_config["api_version"],
        tracker="bytetrack",
        detectors=contract_stubs.detectors(),  #Placeholder until the detector bank exists (Phase 3)
        llm_enabled=settings.llm_enabled,
        llm_model=settings.llm_model_or_none,
        vlm_enabled=settings.vlm_enabled,
        vlm_model=settings.vlm_model_or_none,
        live_enabled=settings.live_ready,
        redaction=SystemRedaction(
            face_model="yunet", plate_mode="model" if settings.plate_model else "fallback"
        ),
        webhook_configured=settings.webhook_configured,
        retention_days=settings.retention_days,
        policy_version=mmss_config["policy_version"],
        defaults=SystemDefaults(
            sampling_fps=settings.default_sampling_fps,
            confidence_threshold=settings.default_confidence_threshold,
        ),
        limits=SystemLimits(
            max_upload_mb=settings.max_upload_mb, max_video_seconds=settings.max_video_seconds
        ),
    )
