"""Join a simulation service's declarations, bindings, and reviewed behavior."""

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Service:
    slug: str
    class_name: str
    instance: str | None
    prototypes: set[str]
    topics: tuple[str, ...]
    files: tuple[str, ...]
    shortcuts: dict[str, str]
    method_prefix: str = ""
    parameter_file: str = "parameters.json"
    example_object: str | None = None

    def read(self, name):
        path = Path(__file__).parent / self.slug / name
        return json.loads(path.read_text(encoding="utf-8"))

    def method_slug(self, name):
        if self.slug == "executive" and name == "set_software_frame":
            return "exec_set_software_frame"  # Keep the published prototype URL.
        return f"{self.slug}-{self.method_prefix}{name}"


# A few legacy headers omit argument names. These are positional labels,
# not Python keyword arguments.
UNNAMED = {
    "exec_set_software_frame": ["in_frame"],
    "exec_set_freeze_frame": ["in_frame"],
    "exec_add_sim_object": ["in_object", "in_name"],
    "exec_remove_sim_object": ["in_object"],
    "exec_terminate": ["file_name", "error"],
    "exec_terminate_with_return": ["ret_code", "file_name", "line", "error"],
    "Trick::VariableServer::set_copy_data_job": ["in_job"],
    "Trick::VariableServer::set_copy_and_write_freeze_job": ["in_job"],
}


def _python_forms(row, group, service):
    name = row["name"]
    if row["kind"] == "method":
        if service.instance:
            name = next(
                (
                    a
                    for a in row.get("aliases", [])
                    if a.startswith(service.instance + ".")
                ),
                name,
            )
        else:
            _, cls, method = name.split(".")
            name = f"{service.example_object or cls.lower()}.{method}"
    shortcut = name.removeprefix("trick.") in service.shortcuts
    if (
        shortcut
        or row.get("signature", "").endswith("(*args)")
        or (row["kind"] == "method" and group[0]["name"] in UNNAMED)
    ):
        # A SWIG helper can have different arguments from its target method.
        # A default-object shortcut shadows that helper with the bound method.
        primary = group[0]
        if row["kind"] == "function" and not shortcut:
            primary = next(
                (r for r in group if r["name"] == name.removeprefix("trick.")),
                primary,
            )
        forms = []
        for variant in primary.get("overloads", [primary]):
            args = [
                arg or UNNAMED[variant["name"]][i]
                for i, (arg, _) in enumerate(variant["parameters"])
            ]
            required = len(args) - variant.get("optional", 0)
            for count in range(required, len(args) + 1):
                forms.append(f"{name}({', '.join(args[:count])})")
        # Several native overloads can expose the same Python arguments.
        return list(dict.fromkeys(forms))
    args = row["signature"].removesuffix(")").split("(", 1)[1]
    for i, label in enumerate(UNNAMED.get(name.removeprefix("trick."), []), 1):
        args = args.replace(f"arg{i}", label)
    return [f"{name}({args})"]


def _cpp_names(entries):
    """Only names declared directly in Trick are candidates for a Trick:: prefix."""
    return {
        row["name"].removeprefix("Trick::"): row["name"]
        for row in entries
        if row["kind"] in {"class", "struct", "union", "enum", "enumerator", "typedef"}
        and row["name"].startswith("Trick::")
        and row["name"].count("::") == 1
    }


def _qualify(text, names):
    # Consume explicit qualifiers (including ::Global and Other::Type) whole.
    return re.sub(
        r"(?:::|~)\s*\w+|\b\w+",
        lambda match: names.get(match[0], match[0]),
        text,
    )


def _signature(variant, names):
    sig = variant["signature"].removeprefix("virtual ").removesuffix(" = 0")
    name = variant["name"]
    if variant["kind"] == "method" or name.startswith("Trick::"):
        # Match the declarator, not a suffix or a call in a default argument.
        head, _, args = sig.partition("(")
        short = name.rsplit("::", 1)[-1]
        head = re.sub(rf"(?<![\w:]){re.escape(short)}$", name, head.rstrip())
        sig = f"{head}({args}"

    # Leave quoted defaults alone, even if they contain type names or commas.
    parts = re.split(r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')""", sig)
    for i in range(0, len(parts), 2):
        text = re.sub(r"\s*\(\s*", "(", parts[i])
        text = re.sub(r"\s+\)", ")", text)
        text = re.sub(r"\s*,\s*", ", ", text)
        parts[i] = _qualify(text, names)
    return "".join(parts) + ";"


def _syntax(group, service, cpp_names):
    """Use native declarations for types and the proxy for Python defaults."""
    lines = defaultdict(list)
    parameters = defaultdict(list)
    for row in group:
        block = lines[row["interface"]]
        if row["interface"] == "Python":
            block.extend(_python_forms(row, group, service))
            continue
        header = f'#include "{row["source"].removeprefix("include/")}"'
        if header not in block:
            if row["interface"] == "C" and row["source"].endswith(
                "/data_record_proto.h"
            ):
                block.append("#include <stdint.h>")
            block.append(header)
        in_trick = row["interface"] == "C++" and row["name"].startswith("Trick::")
        names = cpp_names if in_trick else {}
        for v in row.get("overloads", [row]):
            block.append(_signature(v, names))
            if row is not group[0]:
                continue
            for i, (name, kind) in enumerate(v["parameters"]):
                if not name:
                    name = UNNAMED[v["name"]][i]
                kind = _qualify(kind, names)
                if kind not in parameters[name]:
                    parameters[name].append(kind)
    return (
        {lang: "\n".join(code) for lang, code in lines.items()},
        {name: " or ".join(types) for name, types in parameters.items()},
    )


def class_page(entries, name, slug, doc, kind, category, related):
    """Collect a class with its own header, including its overloads and proxies."""
    short = name.removeprefix("Trick::")
    header = next(
        row["source"]
        for row in entries
        if row["kind"] == "class" and row["name"] == name
    )
    declarations = {}
    deprecated = []
    for row in entries:
        if row["source"] != header or row["name"] == "trick_curr_integ":
            continue
        row["page"] = slug
        if row["interface"] != "C++" or row["kind"] not in {"method", "member"}:
            continue
        member = row["name"].removeprefix(name + "::")
        variants = row.get("overloads", [row])
        declarations[member] = [v["signature"] for v in variants]
        deprecated.extend(
            v["signature"] for v in variants if v.get("status") == "deprecated"
        )
    described = doc.get("methods", {}).keys() | doc.get("members", {}).keys()
    if kind != "Algorithm" and declarations.keys() != described:
        raise ValueError(f"{kind} documentation out of sync: {name}")
    return {
        **doc,
        "name": name,
        "kind": kind,
        "category": category,
        "aliases": [short, *doc.get("aliases", [])],
        "declarations": declarations,
        "deprecated": deprecated,
        "sources": {
            "Declaration": header + "#L1",
            "Implementation": doc["source"],
            **doc.get("sources", {}),
        },
        "related": related,
    }


def constants(entries, pages, source, slug, *, by_enum=None):
    """Route enum types, typedefs, and Python constants with their native values."""
    rows = [row for row in entries if row["source"] == source]
    targets = {}
    for row in sorted(rows, key=lambda e: e["line"]):
        if row["kind"] != "enumerator":
            continue
        enum = row["enum"]
        target = (by_enum or {}).get(enum, slug)
        name = row["name"].removeprefix("Trick::")
        constants = pages[target].setdefault("constants", {})
        constants.setdefault(enum, {})[name] = row["value"]
        targets[enum] = targets[name] = target
    for row in rows:
        name = row["name"].removeprefix("Trick::").removeprefix("trick.")
        if name in targets:
            row["page"] = targets[name]


def add_pages(service, entries, pages, *, extra_functions=None):
    """Keep lookalike names distinct unless the source confirms a relationship."""
    prefix = f"Trick::{service.class_name}::"
    docs = {}
    for file in service.files:
        for name, doc in service.read(file).items():
            docs[prefix + name] = doc
    wrappers = service.read("wrappers.json") if service.prototypes else {}
    if extra_functions:
        wrappers.update(extra_functions)
    meanings = service.read(service.parameter_file)
    methods = {
        row["name"]
        for row in entries
        if row["kind"] == "method" and row["name"].startswith(prefix)
    }
    functions = {
        row["name"]
        for row in entries
        if row["kind"] == "function"
        and row["interface"] != "Python"
        and row["source"] in service.prototypes
    }
    if docs.keys() != methods or wrappers.keys() != functions:
        raise ValueError(
            f"{service.class_name} documentation out of sync: {sorted(docs.keys() ^ methods)}, "
            f"wrappers: {sorted(wrappers.keys() ^ functions)}"
        )
    names = {}
    for target in docs:
        name = target.removeprefix(prefix)
        names[target] = target
        names[f"trick.{service.class_name}.{name}"] = target
    for shortcut, method in service.shortcuts.items():
        names[f"trick.{shortcut}"] = prefix + method
    for name, wrapper in wrappers.items():
        if "target" in wrapper:
            target = prefix + wrapper["target"]
            if target not in methods:
                raise ValueError(f"{name} targets unknown method {target}")
        else:
            target = name
            docs[name] = wrapper
        names[name] = names["trick." + name.removeprefix("Trick::")] = target

    groups = defaultdict(list)
    for row in entries:
        if row["kind"] not in {"function", "method"} or row["name"] not in names:
            continue
        target = names[row["name"]]
        if target.startswith(prefix):
            row["page"] = service.method_slug(target.removeprefix(prefix))
            if row.get("operation", target) != target:
                raise ValueError(f"Wrapper target disagrees with source: {row['name']}")
            row["operation"] = target
        else:
            row["page"] = "global-" + target.removeprefix("Trick::")
        groups[target].append(row)

    cpp_names = _cpp_names(entries)
    for target, group in groups.items():
        doc = docs[target]
        # C++ method, C++ helper, C, Python method, shortcut, free function.
        group.sort(
            key=lambda r: (
                ("C++", "C", "Python").index(r["interface"]),
                r["kind"] != "method",
                not r["source"].endswith("/shortcuts.py"),
            )
        )
        syntax, params = _syntax(group, service, cpp_names)
        labels = meanings | doc.get("meanings", {})
        sources = {"Implementation": doc["source"]}
        notes = {}
        index_name = target.removeprefix(prefix)
        # Keep the class when a separate free function has its own page.
        if index_name != target and index_name in groups:
            index_name = target.removeprefix("Trick::")
        index_wrapper = None
        for row in group:
            name = row["name"]
            if row["interface"] == "Python":
                if row["source"].endswith("/shortcuts.py"):
                    sources["Shortcut"] = f"{row['source']}#L{row['line']}"
                for path in row.get("other_sources", []):
                    if "/shortcuts.py#" in path:
                        sources["Shortcut"] = path
                continue
            sources[f"{row['interface']} · {name.split('::')[-1]}"] = (
                f"{row['source']}#L{row['line']}"
            )
            if name in wrappers:
                wrapper = wrappers[name]
                if wrapper.get("note"):
                    notes[name] = wrapper["note"]
                if name != target:
                    sources[name] = wrapper["source"]
                    if index_wrapper is None and name != index_name:
                        index_wrapper = name
        related = [service.method_slug(n) for n in doc.get("related", [])]
        # Prefer the module shortcut over the longer instance path, but show
        # the instance when it is the only supported Python spelling.
        call_names = {}
        if "Python" in syntax:
            calls = syntax["Python"].splitlines()
            primary = next((s for s in calls if s.startswith("trick.")), calls[0])
            call_names["Python"] = primary.partition("(")[0]
        for row in group:
            if row["interface"] == "C" and row["name"] != target:
                call_names["C"] = row["name"]
                break
        pages[group[0]["page"]] = {
            **doc,
            "kind": "Function",
            "name": target,
            "index_name": index_name,
            "index_wrapper": index_wrapper,
            "category": pages[service.slug]["category"],
            "service": service.slug,
            "aliases": [r["name"] for r in group if r["name"] != target],
            "syntax": syntax,
            "call_names": call_names,
            "parameters": params,
            "meanings": {name: labels[name] for name in params},
            "notes": notes,
            "sources": sources | doc.get("sources", {}),
            "related": [*related, service.instance or service.slug],
        }
