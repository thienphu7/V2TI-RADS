"""The kinds of field a form can have."""

from enum import StrEnum


class FieldKind(StrEnum):
    """How a field is edited in the findings panel."""

    CHOICE = "choice"
    MULTI = "multi"
    DIMS = "dims"
    NUMBER = "number"
    TEXT = "text"
    FLAG = "flag"
