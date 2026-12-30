"""Bounds for every whole number the API takes, so an odd value gets a
plain 422 and never reaches the database: SQLite stores whole numbers in
64 bits, and a bigger one would crash the request with a 500.

Every integer path, query or body value uses one of these. tests/test_bounds.py
walks the whole API description and fails on any integer without both bounds.
"""

from typing import Annotated

from fastapi import Path, Query
from pydantic import Field

# The biggest whole number SQLite can store.
DB_MAX = 2**63 - 1
# How far into a list a page may start: far more than any list here holds.
OFFSET_MAX = 1_000_000

IdPath = Annotated[int, Path(ge=1, le=DB_MAX)]
# The API description gets whole-number bounds from main._whole_number_bounds.
IdField = Annotated[int, Field(ge=1, le=DB_MAX)]
Offset = Annotated[int, Query(ge=0, le=OFFSET_MAX)]
