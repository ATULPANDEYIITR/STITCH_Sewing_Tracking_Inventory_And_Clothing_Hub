"""STITCH sewing, alterations, work-order, and inventory management core."""

from .database import Database
from .errors import ConflictError, NotFoundError, StitchError, ValidationError
from .service import ProjectService

__all__ = [
    "ConflictError",
    "Database",
    "NotFoundError",
    "ProjectService",
    "StitchError",
    "ValidationError",
]
__version__ = "0.2.0"
