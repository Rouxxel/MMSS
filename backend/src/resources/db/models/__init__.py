"""
#############################################################################
### ORM models package
###
### @file __init__.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Importing this package registers every ORM model on ``Base.metadata`` so Alembic
can see them.
"""

#Other files imports
from src.resources.db.models.session_record import SessionRecord

__all__ = ["SessionRecord"]
