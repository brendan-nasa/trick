"""Variable Server setup, per-connection commands, and external client."""

import operations

SERVICE = operations.Service(
    slug="variable-server",
    class_name="VariableServer",
    instance="trick_vs.vs",
    prototypes={
        "include/trick/VariableServer.hh",
        "include/trick/variable_server_proto.h",
    },
    topics=(
        "Access and startup",
        "Ports and connections",
        "Variable lists",
        "Sampling and delivery",
        "Data formats",
        "Diagnostics",
        "Server internals",
    ),
    files=("methods.json",),
    shortcuts={
        "get_var_server_enabled": "get_enabled",
        "set_var_server_enabled": "set_enabled",
        "set_var_server_info_msg_on": "set_var_server_info_msg_on",
        "set_var_server_info_msg_off": "set_var_server_info_msg_off",
        "set_var_server_log_on": "set_var_server_log_on",
        "set_var_server_log_off": "set_var_server_log_off",
    },
)

CLIENT = "share/trick/pymods/trick/variable_server.py"
INTERNAL_HEADERS = {
    "include/trick/VariableServerListenThread.hh",
    "include/trick/VariableServerSessionThread.hh",
    "include/trick/VariableServerSession.hh",
    "include/trick/VariableReference.hh",
}


def _client(entries, page):
    # The client runs in a separate interpreter. Its VariableServer class
    # must not join the similarly named SWIG class in the simulation.
    docs = SERVICE.read("client.json")
    rows = [row for row in entries if row["source"] == CLIENT]
    names = {row["name"] for row in rows}
    if names != docs.keys():
        raise ValueError(f"Python client out of sync: {sorted(names ^ docs.keys())}")
    for row in rows:
        row["page"] = "variable-server-client"
        row["anchor"] = row["name"].removeprefix("trick.variable_server.")
        row["summary"] = docs[row["name"]]
        if row["kind"] == "method":
            method = row["anchor"].rsplit(".", 1)[-1]
            row["aliases"] = [row["anchor"], f"client.{method}", f"vs.{method}"]
    page["declarations"] = sorted(rows, key=lambda r: r["line"])


def _internals(entries, page):
    declarations = {}
    headers = INTERNAL_HEADERS | SERVICE.prototypes
    for row in entries:
        if row["source"] not in INTERNAL_HEADERS or row.get("page"):
            continue
        # Do not absorb unrelated overloads if another class adds an operator.
        if any(v["source"] not in headers for v in row.get("overloads", [])):
            continue
        row["page"] = "variable-server-internals"
        if row["interface"] != "C++" or row["kind"] not in {"method", "function"}:
            continue
        owner = row["name"]
        if row["kind"] == "method":
            owner = owner.rsplit("::", 1)[0]
        declarations.setdefault(owner, []).extend(
            v["signature"] for v in row.get("overloads", [row])
        )
    page["declarations"] = declarations


def add_pages(entries, pages):
    operations.add_pages(
        SERVICE, entries, pages, extra_functions=SERVICE.read("commands.json")
    )
    # These headers describe some getters as setters or as unrelated flags.
    # Use the reviewed operation for each binding, not a shared guide's lead.
    for row in entries:
        page = pages.get(row.get("page"))
        if page and (
            page.get("service") == SERVICE.slug
            or (row["kind"] == "class" and row["page"] == SERVICE.slug)
        ):
            for variant in row.get("overloads", [row]):
                variant["summary"] = page["summary"]
    operations.constants(
        entries,
        pages,
        "include/trick/variable_server_sync_types.h",
        "variable-server-modes",
    )
    operations.constants(
        entries,
        pages,
        "include/trick/variable_server_message_types.h",
        "variable-server-messages",
    )
    _client(entries, pages["variable-server-client"])
    _internals(entries, pages["variable-server-internals"])
    guides = {
        "Access and startup": "global-var_allow_connections",
        "Ports and connections": "global-var_server_get_port",
        "Variable lists": "variable-server-client",
        "Sampling and delivery": "variable-server-modes",
        "Data formats": "variable-server-messages",
        "Diagnostics": "variable-server-messages",
        "Server internals": "variable-server-internals",
    }
    for slug, page in pages.items():
        if page.get("service") != SERVICE.slug:
            continue
        guide = guides[page["topic"]]
        if guide != slug and guide not in page["related"]:
            page["related"].append(guide)
        if page.get("example_context") == "Python · client command":
            page["related"].append(SERVICE.slug)
    pages["input-names"]["related"].append(SERVICE.instance)
    pages["recording"]["related"].append(SERVICE.slug)
    pages["global-var_exists"]["related"].append("memory-var_exists")
    pages["memory-var_exists"]["related"].append("global-var_exists")
