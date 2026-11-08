"""
#############################################################################
### Limiter element file
###
### @file limiter.py
### @Sebastian Russo
### @date: 2025
#############################################################################

This module contains the element to limit the number of requests per minute to
the endpoints in the server. Limits per route come from config_file.json. The
limiter can be switched off with RATE_LIMIT_ENABLED=false (used by tests).
"""

#Third party libraries
from slowapi import Limiter
from slowapi.util import get_remote_address

#Other files imports
from src.core_specs.configuration.settings import get_settings

#Shared rate limiter instance
limiter = Limiter(key_func=get_remote_address, enabled=get_settings().rate_limit_enabled)
