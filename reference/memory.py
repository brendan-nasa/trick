"""Memory Manager, allocation records, and variable references."""

import operations

SERVICE = operations.Service(
    slug="memory",
    class_name="MemoryManager",
    instance="trick_mm.mm",
    prototypes={"include/trick/memorymanager_c_intf.h"},
    topics=(
        "Allocation and lifetime",
        "References and types",
        "Checkpoint and restore",
        "Diagnostics",
        "Framework services",
    ),
    files=("allocation.json", "services.json"),
    shortcuts={
        "mm_declare_ext_var": "declare_extern_var",
        "read_checkpoint_from_string": "read_checkpoint_from_string",
    },
)


def _fields(entries, slug, name):
    fields = []
    for row in entries:
        if row["kind"] != "member":
            continue
        if row["name"].startswith(name + "::"):
            fields.append(row)
        elif not row["name"].startswith(f"trick.{name}."):
            continue
        row["page"] = slug
    return sorted(fields, key=lambda row: row["line"])


def _reference_types(entries, pages):
    operations.constants(
        entries,
        pages,
        "include/trick/reference.h",
        "memory-reference",
        by_enum={"ADDRESS_OPERATOR": "memory-internals"},
    )
    pages["memory-reference"]["fields"] = _fields(entries, "memory-reference", "REF2")
    pages["memory-internals"]["records"] = {
        name: _fields(entries, "memory-internals", name)
        for name in ("ADDRESS_OPERAND", "ADDRESS_NODE")
    }


def add_pages(entries, pages):
    operations.add_pages(SERVICE, entries, pages)
    for slug, header in (
        ("memory-types", "parameter_types.h"),
        ("memory-errors", "mm_error.h"),
        ("memory-allocation", "io_alloc.h"),
    ):
        operations.constants(entries, pages, f"include/trick/{header}", slug)
    pages["memory-allocation"]["fields"] = _fields(
        entries, "memory-allocation", "ALLOC_INFO"
    )
    _reference_types(entries, pages)
    for slug, page in pages.items():
        if page.get("service") != "memory":
            continue
        if page["topic"] == "Allocation and lifetime":
            page["related"].append("memory-allocation")
        if any("REF2" in block for block in page["syntax"].values()):
            page["related"].extend(["memory-reference", "memory-errors"])
        if "type" in page["parameters"] or "declaration" in page["parameters"]:
            page["related"].append("memory-types")
        if slug in {"memory-declare_var", "memory-resize_array", "memory-delete_var"}:
            page["related"].append("memory-macros")
