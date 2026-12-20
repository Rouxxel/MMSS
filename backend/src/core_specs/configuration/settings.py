"""
#############################################################################
### Environment settings
###
### @file settings.py
### @author Sebastian Russo
### @date 2026
#############################################################################

This module reads environment variables (and an optional local ``.env`` file)
into one typed settings object. Static pipeline defaults and endpoint routing
stay in ``config_file.json``; anything that differs per machine or holds a
secret lives here. Secrets are ``SecretStr`` so they never show up in logs.
"""

#Native imports
from functools import lru_cache
from pathlib import Path
from typing import Optional

#Third-party imports
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

#Other files imports
from src.core_specs.configuration.config_loader import config_loader

"""SETTINGS-----------------------------------------------------------"""
class Settings(BaseSettings):
    """
    Typed view of the process environment.

    Names match the variables listed in ``documentation/technical/TECH_STACK.md``
    section 5.2. Unknown variables in ``.env`` are ignored on purpose, because the same file is
    also read by Docker Compose and by tools that add their own keys (for example POSTGRES_PASSWORD).
    """

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    # --- server ---
    host: str = Field(default=config_loader["network"]["host"])
    server_port: int = Field(default=config_loader["network"]["server_port"])
    reload: bool = Field(default=config_loader["network"]["reload"])
    workers: int = Field(default=config_loader["network"]["workers"])


    rate_limit_enabled: bool = True

    # --- storage and database ---
    database_url: str = "postgresql+psycopg://mmss:mmss@127.0.0.1:5432/mmss"
    data_dir: Path = Path("./data")
    #Scenario presets (JSON files). Compose mounts the repo's scenarios/ folder here.
    scenarios_dir: Path = Path("../scenarios")
    #Model weights (Docker sets MODELS_DIR=/models) and the detector bank definition
    models_dir: Path = Path("models")
    detector_bank: str = "config/detector_bank.json"

    # --- limits and defaults ---
    max_upload_mb: int = 500
    max_video_seconds: int = 600
    default_sampling_fps: float = 5.0
    default_confidence_threshold: float = 0.40

    # --- detection ---
    detector_model: str = "rfdetr-nano"
    inference_max_width: int = 640
    face_model_path: str = "models/yunet.onnx"  #Docker sets /models/yunet.onnx
    plate_model: str = ""
    plate_fallback: str = "vehicle_lower_band"
    #Width the face detector sees. Small faces vanish when a 1080p frame is shrunk to 640 (measured in Phase 8: 3 faces
    #found at 640 against 98 at 1920 on 8 frames of the crowd clip). 1280 matches the largest stored or served frame
    #(MAX_WIDTH in frame_store) and, with the score below, left no face detectable in the stored output of that clip
    #outside the blurred areas, at about 47 ms per 1080p frame against 83 ms at 1920.
    redaction_inference_width: int = Field(default=1280, ge=320, le=3840)
    #Lowest face score that is blurred. 0.3 blurs about 0.1% more of the frame than 0.5 and covers most of the tiny
    #faces that 0.5 missed (Phase 8 measurement). Wrongly blurring a spot is cheap; missing a face is not.
    redaction_face_score: float = Field(default=0.3, ge=0.05, le=0.9)
    redaction_padding: float = 0.25
    redaction_hold_frames: int = 3

    # --- text LLM ---
    llm_enabled: bool = False
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_timeout_seconds: float = 20.0

    # --- vision-language model (off by default) ---
    vlm_enabled: bool = False
    #Candidate confirmation (k of m sampled frames) and verification second opinion
    confirm_k: int = 3
    confirm_m: int = 5
    verify_crop_redetect: bool = True
    verify_model: str = "rfdetr-small"  #Second-opinion detector; falls back to the nano weights
    vlm_base_url: str = ""
    vlm_api_key: SecretStr = SecretStr("")
    vlm_model: str = ""
    vlm_timeout_seconds: float = 30.0
    vlm_max_calls_per_minute: int = 6

    # --- alerts ---
    alert_webhook_url: str = ""

    # --- live mode ---
    live_enabled: bool = False
    mmss_access_token: SecretStr = SecretStr("")
    mmss_secret_key: SecretStr = SecretStr("")
    max_live_sources: int = 1
    live_preroll_seconds: int = 10
    live_max_frame_age_seconds: float = 2.0
    live_offline_after_seconds: float = 15.0
    live_max_run_hours: float = 12.0
    auth_cookie_hours: int = 12
    retention_days: int = 7

    # --- misc ---
    #Comma-separated browser origins allowed to call the API directly. Empty (default) adds no CORS
    #middleware, because the Next.js proxy serves the API from the same origin as the frontend.
    cors_origins: str = ""
    log_level: str = "INFO"

    @property
    def is_loopback_host(self) -> bool:
        """True when the API listens only on the local machine."""
        return self.host in {"127.0.0.1", "localhost", "::1"}

    @property
    def live_ready(self) -> bool:
        """Live mode needs the flag, an access token, and a secret key (all set)."""
        return bool(
            self.live_enabled
            and self.mmss_access_token.get_secret_value()
            and self.mmss_secret_key.get_secret_value()
        )

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS_ORIGINS split on commas, trimmed, with empty entries dropped."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def webhook_configured(self) -> bool:
        """Only a flag is ever exposed to the API, never the URL."""
        return bool(self.alert_webhook_url.strip())

    @property
    def llm_model_or_none(self) -> Optional[str]:
        return self.llm_model or None

    @property
    def vlm_model_or_none(self) -> Optional[str]:
        return self.vlm_model or None


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings object. Tests call ``get_settings.cache_clear()``."""
    return Settings()


"""STATIC DEFAULTS-----------------------------------------------------------"""
#Fixed pipeline constants and limits from config_file.json ("mmss" section)
mmss_config: dict = config_loader["mmss"]
