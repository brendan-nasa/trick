"""Static inventory of Trick's simulation, model, and build languages.

Read checked-in inputs, never generated makefiles, the host environment, or
the output of tools that may be from a different Trick installation.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

from records import Record

DOCS = "docs/documentation/building_a_simulation"
S_DEFINE = f"{DOCS}/Simulation-Definition-File.md"
MODEL = f"{DOCS}/Model-Source-Code.md"
PARSER = "libexec/trick/pm/parse_s_define.pm"
CP = "bin/trick-CP"
BUILD_SUMMARIES = {
    "TRICK_SIM_DIR": "trick-CP sets this to the directory containing S_define. Use trick-CP -C SIM_DIR to select it.",
    "TRICK_BUILD_DIR": "trick-CP sets this path prefix for generated files. It is empty for an in-place build. Use trick-CP -b BUILD_DIR to select a separate directory.",
    "TRICK_GTE_EXT": "List the names of exported make variables, separated by spaces. Trick embeds their values in the simulation executable as defaults for variables that are unset at run time.",
}


def _entry(
    interface: str, kind: str, name: str, source: str, line: int, **details
) -> Record:
    return Record(
        interface=interface, kind=kind, name=name, source=source, line=line, **details
    )


def _jobs(root: Path, manual: str, parser: str) -> Iterator[Record]:
    # Table SD_1 documents a subset of the actual scheduler registrations.
    descriptions = dict(
        re.findall(
            r"<tr\b[^>]*>\s*<td\b[^>]*>\s*(\w+)\s*</td>\s*<td\b[^>]*>(.*?)</td>",
            manual,
            re.DOTALL,
        )
    )
    # SD_1 puts dynamic_event after post_integration. Use the reviewed loop
    # descriptions for the inventory as well as the integration job pages.
    reviewed = json.loads((root / "reference/integration/jobs.json").read_text("utf-8"))
    descriptions.update({name: doc["summary"] for name, doc in reviewed.items()})

    def job(name: str, source: str, line: int) -> Record:
        row = _entry("S_define", "job class", name, source, line)
        if name in descriptions:
            row["summary"] = " ".join(descriptions[name].split())
        return row

    for scheduler in (
        "Executive/Executive.cpp",
        "CheckPointRestart/CheckPointRestart.cpp",
        "Integrator/src/IntegLoopScheduler.cpp",
        "MonteCarlo/MonteCarlo.cpp",
    ):
        source = f"trick_source/sim_services/{scheduler}"
        for line, text in enumerate((root / source).read_text("utf-8").splitlines(), 1):
            if match := re.match(r'\s*class_map\s*\[\s*"(\w+)"\s*\]\s*=', text):
                yield job(match[1], source, line)

    # These classes are marked handled without a scheduler queue. Only read
    # comparisons in the set_handled guard, not unrelated job class tests.
    source = "trick_source/sim_services/Executive/Executive_add_jobs_to_queue.cpp"
    contents = (root / source).read_text("utf-8")
    for guard in re.finditer(
        r"if\s*\(([^;{}]+)\)\s*{\s*temp_job->set_handled\(true\)", contents
    ):
        for match in re.finditer(r'job_class_name\.compare\("(\w+)"\)', guard[1]):
            line = contents.count("\n", 0, guard.start(1) + match.start(1)) + 1
            yield job(match[1], source, line)

    # CP supplies the default scheduled classes, before user job_class_order.
    for order in re.finditer(r"\{user_class_order\}\s*}\s*=\s*qw\(([^)]+)\)", parser):
        start = parser.count("\n", 0, order.start(1)) + 1
        position = 0
        for line, text in enumerate(order[1].splitlines(), start):
            for name in text.split():
                position += 1
                yield {**job(name, PARSER, line), "default_order": position}


def _directives(manual: str, parser: str) -> Iterator[Record]:
    # Identify the grammar by its placeholders, not the order of examples.
    blocks = re.finditer(
        r"^```[^\n]*\n(.*?)^```[ \t]*$", manual, re.MULTILINE | re.DOTALL
    )
    for block in blocks:
        if "<sim_object_instantiation>" in block[1] and "job_class_order" in block[1]:
            break
    else:
        raise ValueError(f"Cannot find the S_define grammar in {S_DEFINE}")
    start = manual.count("\n", 0, block.start(1)) + 1
    for line, text in enumerate(block[1].splitlines(), start):
        signature = text.strip().strip("[]")
        match = re.match(
            r"(?:void )?(#{1,2}include|%\w*\{|class\b|job_class_order|"
            r"collect|create_connections|PURPOSE|LIBRARY DEPENDENCIES|DEFAULT_DATA)",
            signature,
        )
        if match:
            name = match[1]
            row = _entry("S_define", "directive", name, S_DEFINE, line)
            if name.startswith("%"):
                signature += " ... %}"
            if name == "job_class_order":
                signature += " <job_class_1>, ... };"
            if name == "LIBRARY DEPENDENCIES":
                row["aliases"] = ["LIBRARY DEPENDENCY"]
            if name == "collect":
                row["summary"] = (
                    "Build a list of pointers to the specified variables during "
                    "initialization. Use NUM_COLLECT to read the number of entries."
                )
                row["other_sources"] = [f"{S_DEFINE}#L770-L817"]
            if not signature.endswith(":"):
                row["signature"] = signature
            yield row
        elif "<sim_object_instantiation>" in signature:
            name = "<sim_object_instantiation>"
            yield _entry(
                "S_define", "syntax", name, S_DEFINE, line, signature=signature
            )

    # The individual sections provide complete signatures for these forms.
    for line, text in enumerate(manual.splitlines(), 1):
        if text.startswith("[C<#>]"):
            for name in re.findall(r"[CP]<#>|\{job_tag\}|<\w+>", text):
                yield _entry("S_define", "syntax", name, S_DEFINE, line, signature=text)
        if text.startswith("integrate <integrator_name>"):
            row = _entry("S_define", "directive", "integrate", S_DEFINE, line)
            row.update(signature=text, aliases=["IntegLoop"])
            yield row

    # CP also recognizes forms absent from the manual's template.
    for line, text in enumerate(parser.splitlines(), 1):
        if text.strip().startswith(r"%\s*inline"):
            row = _entry("S_define", "directive", "%inline{", PARSER, line)
            row["signature"] = "%inline{ ... %}"
            yield row
        if text.split("#", 1)[0].strip() == "vcollect":
            yield _entry(
                "S_define",
                "directive",
                "vcollect",
                PARSER,
                line,
                signature="vcollect <container> [<constructor>] { <item>, ... };",
                summary=(
                    "Append items to a C++ container with push_back during initialization. "
                    "Trick sorts the item expressions as text before generating the calls."
                ),
                other_sources=["libexec/trick/pm/s_source.pm#L300-L320"],
            )


def _annotations(root: Path) -> Iterator[Record]:
    source = MODEL
    manual = (root / source).read_text("utf-8")
    for line, text in enumerate(manual.splitlines(), 1):
        # Header fields and Doxygen directives in the documented templates.
        if match := re.match(r"\[?([A-Z][A-Z_ ]+):|(@trick_\w+)\(", text):
            name = match[1] or match[2]
            row = _entry("Model", "annotation", name, source, line)
            if not text.endswith(":"):
                row["signature"] = text.strip("[]")
            if name.startswith("@"):
                row["aliases"] = [name[1:], "\\" + name[1:]]
            elif name == "ICG IGNORE TYPES":
                row["aliases"] = ["ICG_IGNORE_TYPES", "ICG_IGNORE_TYPE"]
            elif name == "LIBRARY DEPENDENCY":
                row["aliases"] = ["LIBRARY DEPENDENCIES", "LIBRARY_DEPENDENCY"]
            yield row
        for match in re.finditer(
            r"`((trick_io|trick_chkpnt_io|trick_units)\([^`]+\))`", text
        ):
            name = match[2]
            aliases = ["@" + name]
            if short := {"trick_io": "io", "trick_chkpnt_io": "cio"}.get(name):
                aliases.extend([short, "@" + short])
            row = _entry("Model", "annotation", name, source, line)
            row.update(signature=match[1], aliases=aliases)
            yield row
        if match := re.match(r"#ifndef (TRICK_ICG|SWIG)$", text):
            yield _entry("Model", "directive", match[1], source, line, signature=text)

    # Starred I/O permissions can stand alone in parameter comments. The
    # implementation accepts *oi as well as the manual's *io spelling.
    source = "trick_source/codegen/Interface_Code_Gen/FieldDescription.cpp"
    for line, text in enumerate((root / source).read_text("utf-8").splitlines(), 1):
        if match := re.match(r'\s*io_map\["(\*[^"]+)"\]\s*=', text):
            yield _entry("Model", "annotation", match[1], source, line)
        if 'units.compare("--")' in text:
            yield _entry(
                "Model",
                "annotation",
                "--",
                source,
                line,
                signature="trick_units(--)",
                summary="Unitless marker in a model parameter comment. ICG maps it to 1; it is not a trick_io permission.",
            )

    # The Perl dependency scanner accepts both link and lib, with @ or \.
    source = "libexec/trick/pm/get_lib_deps.pm"
    for line, text in enumerate((root / source).read_text("utf-8").splitlines(), 1):
        if "trick_li(?:nk|b)_dependency" in text:
            row = _entry("Model", "annotation", "@trick_link_dependency", source, line)
            row["signature"] = "@trick_link_dependency{path}"
            row["aliases"] = [
                "@trick_lib_dependency",
                r"\trick_link_dependency",
                r"\trick_lib_dependency",
            ]
            yield row


def _environment(root: Path, cp: str) -> Iterator[Record]:
    # Some build variables (e.g. TRICK_EXCLUDE) have no trick-gte default.
    source = f"{DOCS}/Environment-Variables.md"
    manual = (root / source).read_text("utf-8")
    for section in re.finditer(r"^### (TRICK_.*)\n\n(.+)", manual, re.MULTILINE):
        line = manual.count("\n", 0, section.start()) + 1
        for name in re.findall(r"TRICK_\w+", section[1]):
            yield _entry(
                "Build", "environment variable", name, source, line, summary=section[2]
            )

    source = "libexec/trick/pm/gte.pm"
    for line, text in enumerate((root / source).read_text("utf-8").splitlines(), 1):
        if match := re.match(r'\s*\$(def|deprecated)\{"(\w+)"\}\s*=', text):
            row = _entry("Build", "environment variable", match[2], source, line)
            if match[1] == "deprecated":
                row["status"] = "deprecated"
            yield row

    for line, text in enumerate(cp.splitlines(), 1):
        if match := re.match(r"\s*\$ENV\{'?(TRICK_\w+)'?\}\s*\.?=", text):
            yield _entry("Build", "environment variable", match[1], CP, line)


def _make(root: Path) -> Iterator[Record]:
    # Also capture inputs that are only read, not assigned (e.g. user link
    # libraries). Prefer a definition over a reference for the source link.
    definitions = {}
    references = {}
    for source in (
        "share/trick/makefiles/Makefile.common",
        "share/trick/makefiles/config_user.mk.in",
        "share/trick/makefiles/config_Linux.mk",
        "share/trick/makefiles/config_Darwin.mk",
        "share/trick/makefiles/trickify.mk",
        CP,
        "libexec/trick/make_makefile_src",
    ):
        contents = (root / source).read_text("utf-8")
        start = contents.index("__END__") if source == CP else 0
        first = contents.count("\n", 0, start) + 1
        for line, text in enumerate(contents[start:].splitlines(), first):
            text = text.partition("#")[0]
            for name in re.findall(r"\$[({](TRICK(?:IFY)?_\w+)[)}]", text):
                references.setdefault(name, (source, line))
            if match := re.match(
                r"\s*(?:export\s+)?(TRICK(?:IFY)?_\w+)\s*[:+?]?=", text
            ):
                definitions.setdefault(match[1], (source, line))
    references.update(definitions)
    for name, (source, line) in references.items():
        row = _entry("Build", "make variable", name, source, line)
        if name == "TRICKIFY_BUILD_TYPE":
            row["summary"] = (
                "Choose PLO (default), STATIC, or SHARED. For SHARED, trickify.mk "
                "passes -fPIC when linking on Linux and macOS."
            )
            row["other_sources"] = [f"{source}#L134-L166"]
        yield row

    # These are compiler flags in S_overrides.mk, not options to trick-CP.
    guide = "docs/howto_guides/Realtime-Best-Practices.md"
    for line, text in enumerate((root / guide).read_text("utf-8").splitlines(), 1):
        if match := re.match(r"^(TRICK_C(?:XX)?FLAGS)\s*\+=", text):
            yield _entry(
                "Build",
                "make variable",
                match[1],
                guide,
                line,
                signature=f"# S_overrides.mk\n{text}",
            )
    example = "trick_sims/SIM_robot/S_overrides.mk"
    for line, text in enumerate((root / example).read_text("utf-8").splitlines(), 1):
        if match := re.match(r"^(TRICK_C(?:XX)?FLAGS)\s*\+=", text):
            yield _entry(
                "Build",
                "make variable",
                match[1],
                example,
                line,
                summary="For debug symbols and compiler warnings, use -g -Wall -Wextra in S_overrides.mk.",
            )


def _tools(root: Path) -> Iterator[Record]:
    # Cite the checked-in help or version banner, not an installed executable.
    def tool(source, signature, summary, **details):
        name = signature.split()[0]
        contents = (root / source).read_text("utf-8")
        line = contents.count("\n", 0, contents.index(name)) + 1
        return _entry(
            "Build",
            "tool",
            name,
            source,
            line,
            signature=signature,
            summary=summary,
            **details,
        )

    yield tool(
        CP,
        "trick-CP [OPTION]...",
        "Build a simulation from S_define. The Trick Configuration Processor "
        "generates simulation code and a makefile, then runs make.",
    )
    yield tool(
        "share/man/man1/trick-gte.1",
        "trick-gte [VARIABLE ...]",
        "Print the effective values of Trick environment variables, including "
        "defaults. Run trick-gte without arguments to list them all.",
        other_sources=["bin/trick-gte#L8", "libexec/trick/pm/gte.pm#L190-L251"],
    )
    yield tool(
        "bin/trick-config",
        "trick-config <OPTION>",
        "Print Trick build settings. Use --cxxflags for C++ compiler flags "
        "or --libs for the libraries needed to link against Trick.",
    )
    yield tool(
        "trick_source/codegen/Interface_Code_Gen/main.cpp",
        "trick-ICG [OPTIONS] <header>",
        "Generate C++ input and output code from model headers. Simulation "
        "builds run the Trick Interface Code Generator on S_source.hh.",
        other_sources=[f"{CP}#L266"],
    )


def _options(cp: str) -> Iterator[Record]:
    # Use the CLI's own help rather than the separately maintained man page.
    documented = set()
    for item in re.finditer(
        r"^=item (B<-[^\n]+)\n\n(.*?)\n\n", cp, re.MULTILINE | re.DOTALL
    ):
        flags = re.findall(r"B<(-[\w-]+)>", item[1])
        documented.update(flags)
        line = cp.count("\n", 0, item.start()) + 1
        row = _entry("Build", "option", flags[-1], CP, line)
        if len(flags) > 1:
            row["aliases"] = flags[:-1]
        row["signature"] = "trick-CP " + re.sub(r"[BI]<([^>]+)>", r"\1", item[1])
        row["summary"] = " ".join(item[2].replace("‐\n", "").split())
        if row["name"] == "--directory":
            row["summary"] += " Do not combine -C with -b."
        yield row
    for line, text in enumerate(cp.splitlines(), 1):
        match = re.search(r"\$arg =~ /(-\w)/", text)
        if match and match[1] not in documented:
            row = _entry("Build", "option", match[1], CP, line)
            row["signature"] = "trick-CP " + match[1]
            if match[1] == "-b":
                row["signature"] += " BUILD_DIR"
                row["summary"] = (
                    "Run from the directory containing S_define to place generated "
                    "build files in BUILD_DIR. Do not combine -b with -C."
                )
            yield row


def inventory(root: Path) -> Iterator[Record]:
    """Yield review candidates with one-based source locations."""
    manual = (root / S_DEFINE).read_text("utf-8")
    parser = (root / PARSER).read_text("utf-8")
    cp = (root / CP).read_text("utf-8")
    yield from _jobs(root, manual, parser)
    yield from _directives(manual, parser)
    yield from _annotations(root)
    for variables in (_environment(root, cp), _make(root)):
        for row in variables:
            if row["name"] in BUILD_SUMMARIES:
                row["summary"] = BUILD_SUMMARIES[row["name"]]
            yield row
    yield from _tools(root)
    yield from _options(cp)
