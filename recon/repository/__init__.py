"""Storage back ends. Both expose the same small, MongoDB-shaped API.

* MemoryRepository  - in-process emulation used for the offline demo and the tests.
* DocumentDBRepository - Azure DocumentDB (or DocumentDB Local) through pymongo.
"""

from .base import COLLECTIONS, Repository
from .memory import MemoryRepository

__all__ = ["COLLECTIONS", "Repository", "MemoryRepository", "make_repository"]


def make_repository(settings, dimensions: int) -> Repository:
    if settings.data_backend == "documentdb":
        from .documentdb import DocumentDBRepository

        return DocumentDBRepository(settings, dimensions)
    return MemoryRepository(dimensions)
