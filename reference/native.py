"""Declarations from Trick's public include tree, not a build or ABI check.

Requires llvm-config, Clang, libclang, and the matching clang.cindex bindings
(bundled with Homebrew LLVM). Synthetic C11 and C++17 translation units give
us the host's active preprocessor branches, including extern "C" interfaces.
Clang recovers from missing optional dependencies; declarations can be missed.
"""

import os
import re
import shutil
import subprocess
import sys
from functools import cache
from pathlib import Path


def _llvm_config():
    home = os.environ.get("LLVM_HOME")
    path = str(Path(home) / "bin") if home else os.environ.get("PATH", os.defpath)
    if config := shutil.which("llvm-config", path=path):
        return Path(config)

    # Debian and Ubuntu can install several LLVM majors side by side.
    versions = [
        candidate
        for directory in path.split(os.pathsep)
        for candidate in Path(directory).glob("llvm-config-[0-9]*")
        if candidate.name.removeprefix("llvm-config-").isdigit()
        and candidate.is_file()
        and os.access(candidate, os.X_OK)
    ]
    if versions:
        return max(versions, key=lambda p: int(p.name.split("-")[-1]))
    location = f"{home}/bin" if home else "PATH"
    raise RuntimeError(
        f"No llvm-config or llvm-config-N in {location}. Install LLVM and Clang "
        "and set LLVM_HOME to their installation prefix."
    )


def _bindings(lib):
    # Homebrew ships the same pure Python bindings for multiple Python minors.
    # Prefer the selected LLVM's bindings over an unrelated clang on sys.path.
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    fallbacks = [
        (int(minor), path)
        for path in lib.glob("python3.*/site-packages")
        if (minor := path.parent.name.removeprefix("python3.")).isdigit()
    ]
    directories = [
        lib / version / "site-packages",
        lib / "python3/dist-packages",
        *(path for _, path in sorted(fallbacks, reverse=True)),
    ]
    bundled = next((d for d in directories if (d / "clang/cindex.py").is_file()), None)
    # If another tool has imported the parent package already, Python uses
    # its package path (not sys.path) to find the cindex submodule.
    parent = sys.modules.get("clang")
    package_path = getattr(parent, "__path__", None)
    if bundled:
        if package_path is None:
            sys.path.insert(0, str(bundled))
        else:
            parent.__path__ = [str(bundled / "clang"), *package_path]
    try:
        # Otherwise use the interpreter's packages, including distro bindings
        # exposed to a virtual environment with --system-site-packages.
        from clang import cindex
    except (ImportError, SyntaxError) as error:
        raise RuntimeError(
            f"Cannot import clang.cindex for {lib} with {sys.executable}. "
            "Install matching Python bindings (e.g. python3-clang-N) and use "
            "the distro Python with python3 -m venv --system-site-packages, "
            "or set LLVM_HOME to a Homebrew LLVM prefix."
        ) from error
    finally:
        if bundled:
            if package_path is None:
                sys.path.pop(0)
            else:
                parent.__path__ = package_path
    return cindex


@cache
def _clang():
    config = _llvm_config()
    try:
        lib, bin_dir = subprocess.check_output(
            [config, "--libdir", "--bindir"], text=True
        ).splitlines()
        resources = subprocess.check_output(
            [Path(bin_dir) / "clang", "-print-resource-dir"], text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        raise RuntimeError(
            f"Cannot locate Clang resources using {config}: {error}. "
            "Install matching LLVM and Clang or set LLVM_HOME to their prefix."
        ) from error

    cindex = _bindings(Path(lib))
    if not cindex.Config.loaded:
        cindex.Config.set_library_path(lib)
        try:
            cindex.Index.create()  # Load and check libclang before parsing.
        except cindex.LibclangError as error:
            raise RuntimeError(
                f"Cannot load libclang in {lib} with {cindex.__file__}: {error}. "
                "Install matching libclang and Python bindings or set LLVM_HOME."
            ) from error
    return cindex, resources


def _arguments(root, cpp):
    _, resources = _clang()
    return [
        "-std=c++17" if cpp else "-std=c11",
        "-fparse-all-comments",
        "-ferror-limit=0",
        f"-resource-dir={resources}",
        f"-I{root / 'include'}",
        f"-I{root / 'trick_source'}",
    ]


def _parse(root, headers, cpp, diagnostics):
    cindex, _ = _clang()
    includes = "".join(
        f'#include "{name}"\n' for name in headers if cpp or name.endswith(".h")
    )
    filename = "inventory.cpp" if cpp else "inventory.c"
    tu = cindex.TranslationUnit
    # CXTranslationUnit_KeepGoing (clang-c/Index.h) isn't exposed by cindex.
    keep_going = 0x200
    unit = cindex.Index.create().parse(
        filename,
        unsaved_files=[(filename, includes)],
        args=_arguments(root, cpp),
        options=tu.PARSE_DETAILED_PROCESSING_RECORD
        | tu.PARSE_SKIP_FUNCTION_BODIES
        | keep_going,
    )
    if diagnostics is not None:
        for diagnostic in unit.diagnostics:
            if diagnostic.severity >= cindex.Diagnostic.Error:
                diagnostics.append(str(diagnostic).replace(str(root) + "/", ""))
    return unit


def wrappers(root):
    """Only associate a C entry point when its docs and actual call agree."""
    cindex, _ = _clang()
    index = cindex.Index.create()
    kind = cindex.CursorKind
    targets = {}
    for path in sorted((root / "trick_source/sim_services").glob("*/*.cpp")):
        if not re.search(rb"@copy(?:doc|brief) Trick::", path.read_bytes()):
            continue
        unit = index.parse(str(path), args=_arguments(root, True))
        for linkage in unit.cursor.get_children():
            if linkage.kind.name not in {"LINKAGE_SPEC", "UNEXPOSED_DECL"}:
                continue
            if not linkage.location.file or linkage.location.file.name != str(path):
                continue
            for function in linkage.get_children():
                if function.kind != kind.FUNCTION_DECL or not function.is_definition():
                    continue
                doc = re.search(
                    r"@copy(?:doc|brief) (Trick::\w+::\w+)", function.raw_comment or ""
                )
                if not doc:
                    continue
                calls = []
                for node in function.walk_preorder():
                    if node.kind != kind.CALL_EXPR:
                        continue
                    method = node.referenced
                    if not method or method.kind != kind.CXX_METHOD:
                        continue
                    owner = method.semantic_parent
                    if owner.semantic_parent.spelling == "Trick":
                        calls.append(f"Trick::{owner.spelling}::{method.spelling}")
                if calls == [doc[1]]:
                    targets[function.spelling] = doc[1]
    return targets


_KINDS = {
    "CLASS_DECL": "class",
    "CLASS_TEMPLATE": "class",
    "STRUCT_DECL": "struct",
    "UNION_DECL": "union",
    "ENUM_DECL": "enum",
    "ENUM_CONSTANT_DECL": "enumerator",
    "TYPE_ALIAS_DECL": "typedef",
    "TYPEDEF_DECL": "typedef",
    "FUNCTION_DECL": "function",
    "FUNCTION_TEMPLATE": "function",
    "CXX_METHOD": "method",
    "CONSTRUCTOR": "method",
    "DESTRUCTOR": "method",
    "CONVERSION_FUNCTION": "method",
    "FIELD_DECL": "member",
    "VAR_DECL": "variable",
    "MACRO_DEFINITION": "macro",
}


# Keep reviewed descriptions where a header comment is a maintenance note
# or describes the implementation rather than the returned value.
_SUMMARIES = {
    "REF2::num_index_left": "Number of array dimensions still to index in the selected variable or member.",
    "ALLOC_INFO::id": "Identifier assigned when Trick registers the allocation.",
    "ATTRIBUTES_tag::units": "Units of measurement for the field.",
    "TRICK_NO_ERROR": "The reference operation succeeded.",
    "Trick::CommandLineArguments::create_path": "Create the directory and any missing parent directories. Returns 0 on success and 1 on failure.",
    "Trick::VariableServer": "Manage client access to simulation variables. The server and incoming connections are off by default.",
    "Trick::VariableServer::set_enabled": "Enable or disable the variable server. Enabling it alone does not allow connections.",
    "var_server_set_enabled": "Enable or disable the variable server. Enabling it alone does not allow connections.",
    "var_allow_connections": "Enable the variable server and allow incoming connections. Use only in a trusted environment, before initialization.",
    "var_disable_connections": "Disable the variable server and stop accepting new connections.",
    "var_server_get_port": "Returns the variable server’s listening port.",
    "var_add": "Add a variable to the current client’s list, optionally specifying the units to report.",
    "MonteCarloMaster": "Generate input files for individual Monte Carlo runs.",
    "mc_set_enabled": "Enable or disable Monte Carlo scheduling.",
    "mc_set_num_runs": "Set the number of runs in the Monte Carlo scheduler.",
    "MonteCarloVariableSemiFixed": "Use another variable’s first generated value for every run in the same batch. Generate the seed variable first.",
    "ippython_new_event": "Create a Python input event. Register it separately with the event manager.",
    "ippython_add_event": "Register a Python input event with the event manager and add it to the MTV list.",
    "ippython_add_read": "Schedule Python code to run once at the specified simulation time.",
    "send_hs": "Publish a level 0 health and status message. The file argument is ignored.",
    "Trick::MessageHSFile": "When enabled, this subscriber writes messages at levels 0–99 to the send_hs log.",
    "message_publish": "Publish a formatted message at the specified level.",
    "message_subscribe": "Register a message subscriber with the publisher. Only enabled subscribers receive messages.",
    "open_custom_message_file": "Opens a log for one message level. Omit level or pass -1 to assign one automatically. Returns the level, or -1 if the custom message manager is unavailable. The return value does not confirm that the file opened.",
    "Trick::RealtimeSync::enable": "Request synchronization of simulation time with the real-time clock.",
    "Trick::RealtimeSync::disable": "Request that the simulation stop synchronizing with the real-time clock.",
    "is_real_time": "Returns 1 if real-time synchronization is active or 0 if it is inactive or unavailable.",
}


def _summary(text):
    """Drop developer notes, including those appended to a useful brief."""
    text = re.split(r"(?i)[@\\]?\b(?:TODO|FIXME)\b|\bOBSOLETE\?", text, maxsplit=1)[0]
    return " ".join(text.split())


def _docs(cursor, data, name):
    raw = cursor.raw_comment or ""
    brief = cursor.brief_comment or ""
    # A trailing ICG annotation can hide the preceding Doxygen description.
    if cursor.kind.name == "FIELD_DECL" and "trick_" in raw:
        before = data[: cursor.extent.start.offset].rstrip()
        if before.endswith(b"*/"):
            comment = before[before.rfind(b"/*") :]
            if comment.startswith(b"/**") and not comment.startswith(b"/**<"):
                raw = comment.decode(errors="replace")
                brief = " ".join(line.strip(" /*") for line in raw.splitlines())
                brief = brief.partition("@")[0]
    # Math macro pages put the usage example, not the prose, in the brief.
    if cursor.kind.name == "MACRO_DEFINITION" and "@page" in raw:
        match = re.search(r"\\b[^\n]*\n\s*([^\n]+)", raw)
        brief = match[1] if match else ""
    brief = re.sub(r"trick_(?:io|units)\([^)]*\)", "", brief).strip(" -*\n")
    brief = re.sub(r"(?:\\n\s*)+", " ", brief).strip()
    brief = _SUMMARIES.get(name, _summary(brief))
    docs = {}
    if brief and not brief.startswith(("PURPOSE:", "PROGRAMMERS:", "\\f")):
        docs["summary"] = brief
    if cursor.availability.name == "DEPRECATED" or re.search(
        r"[@\\]deprecated\b|@warn:\s*Deprecated|^\W*Deprecated\.", raw
    ):
        docs["status"] = "deprecated"
    return docs


def _walk(parent, files, language, prefix="", in_class=False):
    for cursor in parent.get_children():
        tag = cursor.kind.name
        kind = _KINDS.get(tag)
        if not kind and tag not in {"NAMESPACE", "LINKAGE_SPEC", "UNEXPOSED_DECL"}:
            continue
        location = cursor.location
        if not location.file or location.file.name not in files:
            continue
        if cursor.access_specifier.name in {"PRIVATE", "PROTECTED"}:
            continue
        if kind == "method" and not in_class:
            continue  # Out-of-line definition; use the class declaration.

        source, data = files[location.file.name]
        name = cursor.spelling
        if tag == "NAMESPACE":
            if name:
                yield from _walk(cursor, files, language, prefix + name + "::")
            continue
        extent = cursor.extent
        text = data[extent.start.offset : extent.end.offset].decode(errors="replace")
        if tag in {"LINKAGE_SPEC", "UNEXPOSED_DECL"}:
            linkage = "C" if re.match(r'extern\s*"C"', text) else language
            yield from _walk(cursor, files, linkage, prefix, in_class)
            continue

        record = kind in {"class", "struct", "union"}
        if record or kind == "enum":
            if not cursor.is_definition():
                continue
            # Clang includes the absolute checkout path in synthetic names.
            anonymous = not name or "(" in name
            if anonymous and record:
                continue
            scoped = record or cursor.is_scoped_enum()
            nested = prefix + name + "::" if scoped and not anonymous else prefix
            yield from _walk(cursor, files, language, nested, record)
            if anonymous:
                continue
        if tag in {"CONSTRUCTOR", "DESTRUCTOR"}:
            name = name.partition("<")[0]
        if kind == "macro":
            if text == name:  # Include guards and other empty flags.
                continue
            if text.startswith(name + "("):
                text = text.partition(")")[0] + ")"
        if in_class:
            kind = {"function": "method", "variable": "member"}.get(kind, kind)

        entry = dict(
            kind=kind,
            name=prefix + name,
            source=source,
            line=location.line,
            interface=language,
            **_docs(cursor, data, prefix + name),
        )
        if kind in {"function", "method"}:
            # Pair template definitions with forward declarations even if
            # default arguments differ. Keep independent headers distinct.
            original = cursor.canonical.location
            if original.file and original.file.name in files:
                entry["declaration_id"] = (
                    files[original.file.name][0],
                    original.offset,
                )
            if source in {
                "include/trick/Executive.hh",
                "include/trick/Scheduler.hh",
                "include/trick/exec_proto.h",
                "include/trick/exec_proto.hh",
                "include/trick/MemoryManager.hh",
                "include/trick/memorymanager_c_intf.h",
                "include/trick/Integrator.hh",
                "include/trick/integrator_c_intf.h",
                "include/trick/regula_falsi.h",
                "include/trick/DataRecordGroup.hh",
                "include/trick/DataRecordDispatcher.hh",
                "include/trick/data_record_proto.h",
                "include/trick/CheckPointRestart.hh",
                "include/trick/CheckPointRestart_c_intf.hh",
                "include/trick/VariableServer.hh",
                "include/trick/variable_server_proto.h",
            }:
                args = list(cursor.get_arguments())
                entry["parameters"] = [
                    (arg.spelling, arg.type.spelling) for arg in args
                ]
                if "=" in text:
                    entry["optional"] = sum(
                        any(t.spelling == "=" for t in arg.get_tokens()) for arg in args
                    )
        if kind == "enumerator" and source in {
            "include/trick/sim_mode.h",
            "include/trick/parameter_types.h",
            "include/trick/io_alloc.h",
            "include/trick/mm_error.h",
            "include/trick/reference.h",
            "include/trick/Integrator.hh",
            "include/trick/regula_falsi.h",
            "include/trick/DataRecordGroup.hh",
            "include/trick/variable_server_sync_types.h",
            "include/trick/variable_server_message_types.h",
        }:
            entry["enum"] = cursor.semantic_parent.spelling
            entry["value"] = cursor.enum_value
        if not record and kind != "enum" and "{" not in text and name in text:
            text = re.sub(r"(?ms)/\*.*?\*/|^\s*#.*?$", " ", text)
            if kind in {"function", "method"}:
                # Omit compiler diagnostics from displayed declarations. Keep
                # the variadic ellipsis; the call pages explain termination.
                text = re.sub(
                    r"\s*__attribute__\s*\(\(\s*(?:unused|sentinel)\s*\)\)", "", text
                )
            entry["signature"] = " ".join(text.split())
        yield entry


def inventory(root: Path, diagnostics=None):
    """Yield current headers and public declarations."""
    root = root.resolve()
    include = root / "include"
    trick = include / "trick"
    files = {}
    headers = []
    for path in sorted(trick.rglob("*")):
        if path.suffix not in {".h", ".hh", ".hpp"}:
            continue
        if path.relative_to(trick).parts[0] in {"Mock", "swig", "compat"}:
            continue
        data = path.read_bytes()
        text = data.decode(errors="replace")
        source = path.relative_to(root).as_posix()
        name = path.relative_to(include).as_posix()
        entry = {
            "kind": "header",
            "name": name,
            "source": source,
            "line": 1,
            "interface": "C/C++" if path.suffix == ".h" else "C++",
        }
        if name == "trick/outdllist.h":
            # This duplicates dllist.h's types and leaves an extern "C" block
            # open in C++. Parse it independently, not ahead of other headers.
            entry["interface"] = "C"
            unit = _parse(root, [name], False, diagnostics)
            yield from _walk(unit.cursor, {str(path): (source, data)}, "C")
        else:
            files[str(path)] = (source, data)
            headers.append(name)
            purpose = re.search(
                r"PURPOSE:\s*\((.*?)(?:\)\s*(?:\n|\*/)|\nPROGRAMMERS:)", text, re.DOTALL
            )
            if purpose and (summary := _summary(purpose[1])):
                entry["summary"] = summary
        yield entry

    if headers:
        # Several .h files also contain C++-only interfaces, even inside
        # extern "C". Use actual visibility to C instead of guessing by suffix.
        def key(item):
            return item["source"], item["line"], item["kind"], item["name"]

        unit = _parse(root, headers, False, diagnostics)
        c_items = {key(row): row for row in _walk(unit.cursor, files, "C")}
        unit = _parse(root, headers, True, diagnostics)
        for row in _walk(unit.cursor, files, "C++"):
            if key(row) in c_items:
                c_items.pop(key(row))
                row["interface"] = "C" if row["kind"] == "function" else "C/C++"
            elif row["source"].endswith(".h"):
                row["interface"] = "C++"
            yield row
        yield from c_items.values()
