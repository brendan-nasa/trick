"""Common fields of a source declaration and its catalog annotations."""

from typing import NotRequired, TypedDict


class Symbol(TypedDict):
    name: str
    kind: str
    interface: str
    status: NotRequired[str]
    aliases: NotRequired[list[str]]


class Record(Symbol):
    """A symbol linked to its definition in the checkout."""

    source: str
    line: int
    signature: NotRequired[str]
    summary: NotRequired[str]
    requires: NotRequired[str]
    other_sources: NotRequired[list[str]]
    native_name: NotRequired[str]
    declaration_id: NotRequired[tuple[str, int]]
    parameters: NotRequired[list[tuple[str, str]]]
    optional: NotRequired[int]
    enum: NotRequired[str]
    value: NotRequired[int]
    default_order: NotRequired[int]
    overloads: NotRequired[list["Record"]]
    scope: NotRequired[str]
    evidence: NotRequired[str]
    operation: NotRequired[str]
    page: NotRequired[str]
    anchor: NotRequired[str]
