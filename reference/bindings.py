"""Inventory Trick's input-file Python API without importing a simulation.

Requires Python 3.11+ and SWIG 4 on PATH. The generated proxy is evidence of
exposure, not of a working runtime or of availability in every build.
"""

import ast
import re
import subprocess
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from records import Record, Symbol

SWIG = Path("trick_source/trick_swig")
DEFAULTS = Path("share/trick/sim_objects/default_trick_sys.sm")
# swig_make.pm imports these modules *after* `from sim_services import *`.
# Each replaces any same-named proxy, including the wider swig_double class.
SWIG_HELPERS = ("swig_double", "swig_int", "swig_ref")
# Package initialization and installed hooks, not input-file commands.
# exception.py also exports set_default_excepthook for callers to opt out.
INTERNAL = {"new_cvar_list", "combine_cvars", "VarWriteStdio", "noswig_excepthook"}


def _proxy(root: Path, module: str) -> ast.Module:
    # Mirror trick_source/trick_swig/Makefile. Include the optional HDF5 type
    # (no HDF5 installation needed); use the native, not ER7, integrators.
    with TemporaryDirectory() as out:
        subprocess.run(
            [
                "swig",
                "-I..",
                "-I../../include",
                "-I../..",
                "-c++",
                "-python",
                "-includeall",
                "-ignoremissing",
                "-w201,362,389,451",
                "-DHDF5",
                "-o",
                f"{out}/{module}.cpp",
                "-outdir",
                out,
                f"{module}.i",
            ],
            cwd=root / SWIG,
            check=True,
        )
        return ast.parse(Path(out, f"{module}.py").read_bytes())


def _code(path: Path) -> str:
    # Preserve line numbers when removing C/C++ comments.
    return re.sub(
        r"//[^\n]*|/\*.*?\*/",
        lambda m: "\n" * m[0].count("\n"),
        path.read_text(encoding="utf-8"),
        flags=re.DOTALL,
    )


def _locations(root: Path, helper: str | None = None):
    """Best-effort source links only. Never enumerate API from this index."""
    headers = root / "include/trick"
    locations = {}
    # Prefer free-function prototypes in .h over similarly named C++ methods.
    sources = (
        (headers, "*.h"),
        (headers, "*.hh"),
        (headers / "swig", "*.hh"),
        (root / SWIG, "*.i"),
    )
    if helper:
        # Helpers wrap declarations in their own .i, not the full C++ header.
        sources = ((root / SWIG, f"{helper}.i"),)
    for directory, pattern in sources:
        for path in sorted(directory.glob(pattern)):
            source = path.relative_to(root).as_posix()
            code = _code(path)
            # SWIG uses the typedef, but Clang qualifies fields by the tag.
            # Only take the relationship from an explicit, simple definition.
            for tag, alias in re.findall(
                r"\btypedef\s+(?:struct|union)\s+(\w+)\s*\{[^{}]*\}\s*(\w+)\s*;",
                code,
            ):
                locations[source, "tag", alias] = tag
            for line, text in enumerate(code.splitlines(), 1):
                here = source, line
                match = re.search(
                    r"\b(?:class|struct|union)\s+(\w+)\s*(?=[:{]|$)"
                    r"|%template\((\w+)\)|^\s*}\s*(\w+)\s*;",
                    text,
                )
                if match and match.lastindex is not None:
                    locations.setdefault(("class", match[match.lastindex]), here)
                if match := re.match(r"%trick_cast_as\([^,]+,\s*(\w+)\)", text):
                    locations["function", "castAs" + match[1]] = here
                for name in re.findall(r"\b(\w+)\s*\(", text):
                    locations.setdefault(("function", name), here)
                    locations.setdefault((source, "method", name), here)
                for name in re.findall(r"\b(\w+)\s*(?=[,;=\[}]|$)", text):
                    locations.setdefault((source, "member", name), here)
                # Enum entries, including multiple entries on the same line.
                for name in re.findall(r"(?:^|[{,])\s*(\w+)\s*(?=[,=}]|$)", text):
                    locations.setdefault(("constant", name), here)
                if match := re.match(r"\s*#\s*define\s+(\w+)", text):
                    locations["constant", match[1]] = here
                if match := re.search(r"\bconst\s+(\w+)\s*(?:\[\])?\s*=", text):
                    locations["constant", match[1]] = here
    return locations


def _scope(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Include both branches of guarded definitions without entering a new scope."""
    for node in body:
        if isinstance(node, ast.If):
            yield from _scope(node.body)
            yield from _scope(node.orelse)
        else:
            yield node


def _definitions(body: list[ast.stmt], owner: str | None = None):
    """Visit module/class scope, including guarded shortcuts, never locals."""
    for node in _scope(body):
        if isinstance(node, ast.ClassDef):
            if node.name.startswith("_"):
                continue
            yield node, "class", node.name, owner
            nested = f"{owner}.{node.name}" if owner else node.name
            yield from _definitions(node.body, nested)
        elif isinstance(node, ast.FunctionDef):
            kind = "method" if owner else "function"
            if any(ast.unparse(d) == "property" for d in node.decorator_list):
                kind = "member"
            elif any(
                isinstance(d, ast.Attribute) and d.attr == "setter"
                for d in node.decorator_list
            ):
                continue
            yield node, kind, node.name, owner
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            yield node, "member" if owner else "constant", node.targets[0].id, owner


def _instance_aliases(
    tree: ast.Module, instances: dict[str, list[str]]
) -> dict[tuple[str, str], list[str]]:
    """Include inherited paths, e.g. trick_message.mcout.set_enabled."""
    classes = {c.name: c for c in _scope(tree.body) if isinstance(c, ast.ClassDef)}
    aliases = defaultdict(list)
    for cls, objects in instances.items():
        seen = set()
        pending = [cls]
        while pending:
            owner = pending.pop()
            if owner not in classes:
                continue
            node = classes[owner]
            pending.extend(ast.unparse(base) for base in reversed(node.bases))
            for _, _, name, nested in _definitions(node.body):
                if not nested and name not in seen:
                    aliases[owner, name].extend(f"{obj}.{name}" for obj in objects)
                    seen.add(name)
    return aliases


def _signature(node: ast.stmt) -> str | None:
    if isinstance(node, ast.ClassDef):
        for method in _scope(node.body):
            if isinstance(method, ast.FunctionDef) and method.name == "__init__":
                return _signature(method)
    # SWIG emits raising __init__ stubs for non-constructible classes.
    if isinstance(node, ast.FunctionDef) and not isinstance(node.body[0], ast.Raise):
        args = re.sub(r"^self(?:, |$)", "", ast.unparse(node.args))
        return f"({args})"


def _python(
    tree: ast.Module,
    module: str,
    source: str | None = None,
    locations=None,
    aliases: dict[tuple[str, str], list[str]] | None = None,
) -> Iterator[Record]:
    for node, kind, name, owner in _definitions(tree.body):
        if name.startswith("_") or name == "thisown":
            continue
        outer = (owner or name).partition(".")[0]
        if module == "trick" and outer in SWIG_HELPERS:
            continue
        qualified = ".".join(filter(None, (module, owner, name)))
        symbol: Symbol = {"interface": "Python", "kind": kind, "name": qualified}
        if module == "trick" and outer in INTERNAL:
            symbol["status"] = "internal"
        row: Record
        if locations is not None:
            if owner:
                anchor = locations.get(("class", outer))
                if not anchor:
                    continue  # SWIG library types, e.g. std::string
                here = locations.get((anchor[0], kind, name), anchor)
                if aliases and (owner, name) in aliases:
                    symbol["aliases"] = aliases[owner, name]
            else:
                if kind == "constant" and not isinstance(node.value, ast.Attribute):
                    continue
                here = locations.get((kind, name))
                if not here:
                    continue
            row = {**symbol, "source": here[0], "line": here[1]}
            if owner or kind == "class":
                tag = locations.get((row["source"], "tag", owner or name))
                if tag:
                    row["native_name"] = f"{tag}::{name}" if owner else tag
            if (owner or name) == "DRHDF5":
                row["requires"] = "HDF5"
        else:
            if source is None:
                raise ValueError("Expected a source path or SWIG location index")
            row = {**symbol, "source": source, "line": node.lineno}
            if isinstance(node, ast.Assign) and not owner:
                target = ast.unparse(node.value)
                if not target.startswith(("trick.", "top.cvar.")):
                    continue
                row["kind"] = "function" if name != "drd_writer_thread" else "object"
                row["aliases"] = [target.removeprefix("top.cvar.")]
                if target == "top.cvar.trick_sys.sched.add_range":
                    row["summary"] = (
                        "Use trick.mc_add_range(start, end). The scheduler shortcut "
                        "applies only if trick_sys.sched provides add_range."
                    )
        if kind != "member" and (signature := _signature(node)):
            row["signature"] = qualified + signature
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and (
            doc := ast.get_docstring(node)
        ):
            row["summary"] = " ".join(doc.split("\n\n")[0].split())
        yield row


def _defaults(root, instances):
    """Read the simple SimObject declarations, not jobs or user-code globals."""
    classes = defaultdict(list)
    current = None
    public = False
    switches = set()
    guards = []
    for line, text in enumerate(_code(root / DEFAULTS).splitlines(), 1):
        if text.startswith("#endif"):
            guards.pop()
            continue
        if text.startswith("#if"):
            # Balance the include guard and disabled example as well as the
            # service guards, which can nest around individual members.
            if not (match := re.match(r"#(ifn?def) (TRICK_\w+)", text)):
                guards.append(None)
                continue
            switch = match[2]
            condition = switch
            if match[1] == "ifndef":
                condition = f"{switch} undefined"
                if switch == "TRICK_NO_MONTE_CARLO":
                    condition += " and TRICK_NO_EXECUTIVE undefined"
            guards.append(condition)
            if switch not in switches:
                switches.add(switch)
                yield {
                    "interface": "S_define",
                    "kind": "switch",
                    "name": switch,
                    "source": DEFAULTS.as_posix(),
                    "line": line,
                    "signature": text,
                }
        if match := re.match(r"class (\w+)\s*:\s*public Trick::SimObject", text):
            current = match[1]
            public = False
        elif text.strip() in ("public:", "private:", "protected:"):
            public = text.strip() == "public:"
        elif public and (match := re.match(r"\s+Trick::(\w+)\s+(\w+)\s*;", text)):
            classes[current].append((match[1], match[2], line, tuple(guards)))
        elif match := re.match(r"(\w+SimObject)\s+(trick_\w+)\s*(?:\(.*\))?\s*;", text):
            obj = match[2]
            yield from _default_path("object", obj, match[1], line, guards)
            for cls, member, member_line, member_guards in classes[match[1]]:
                name = f"{obj}.{member}"
                instances[cls].append(name)
                yield from _default_path(
                    "member", name, cls, member_line, [*guards, *member_guards]
                )


def _default_path(kind, name, cls, line, guards):
    row = {"source": DEFAULTS.as_posix(), "kind": kind, "name": name, "line": line}
    if conditions := dict.fromkeys(filter(None, guards)):
        row["requires"] = " and ".join(conditions)
    yield dict(row, interface="S_define")
    # IPPython installs the objects as globals, not attributes of trick.
    yield dict(
        row,
        interface="Python",
        summary=f"Use {name} in input.py to access the default {cls} instance.",
        other_sources=[
            "trick_source/sim_services/InputProcessor/IPPython.cpp#L113-L140"
        ],
    )


def inventory(root: Path) -> Iterator[Record]:
    """Yield source-backed bindings and default object paths, unsorted."""
    instances: defaultdict[str, list[str]] = defaultdict(list)
    yield from _defaults(root, instances)
    tree = _proxy(root, "sim_services")
    yield from _python(
        tree,
        "trick",
        locations=_locations(root),
        aliases=_instance_aliases(tree, instances),
    )
    for helper in SWIG_HELPERS:
        for row in _python(
            _proxy(root, helper), f"trick.{helper}", locations=_locations(root, helper)
        ):
            row["status"] = "internal"
            yield row
    # libexec/trick/pm/swig_make.pm re-exports shortcuts and exception, but
    # unit_test and the external variable server client are separate modules.
    for source, module in (
        ("share/trick/swig/shortcuts.py", "trick"),
        ("share/trick/swig/exception.py", "trick"),
        ("share/trick/swig/unit_test.py", "trick.unit_test"),
        ("share/trick/pymods/trick/variable_server.py", "trick.variable_server"),
    ):
        yield from _python(ast.parse((root / source).read_bytes()), module, source)
