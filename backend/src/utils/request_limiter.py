"""
#############################################################################
### Request limiter handler file
###
### @file request_limiter.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The 429 handler for rate limit hits. It now renders RFC 9457 problem details like
every other error. The implementation lives in ``problem_details`` so all handlers
are registered together; this module keeps the template's import path working.
"""

#Other files imports
from src.utils.problem_details import rate_limit_exceeded_handler as rate_limit_handler

__all__ = ["rate_limit_handler"]
