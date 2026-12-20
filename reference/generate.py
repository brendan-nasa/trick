"""Build the Trick reference from an unconfigured checkout."""

import argparse
import base64
import json
import re
import subprocess
from collections import Counter, defaultdict
from collections.abc import Hashable, Iterable, Iterator
from itertools import chain
from pathlib import Path

import bindings
import checkpoint
import executive
import integration
import language
import memory
import native
import phases
import recording
import recording_probe
import variable_server
import verify
from records import Record

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MODULES = (executive, memory, integration, recording, checkpoint, variable_server)
SERVICES = tuple(module.SERVICE for module in MODULES)

# The HTML is also distributed on its own, without access to the source tree.
FONTS = {
    "Public Sans": {"wght": "100 900"},
    "Source Serif 4": {"700": "700"},
    "IBM Plex Mono": {"400": "400", "700": "700"},
    "Atkinson Hyperlegible Next": {"wght": "200 800"},
    "Atkinson Hyperlegible Mono": {"wght": "200 800"},
}


def _fonts() -> Iterator[tuple[str, dict[str, str], str]]:
    for family, weights in FONTS.items():
        stem = family.lower().replace(" ", "-")
        folder = HERE / "fonts"
        faces = {}
        for key, weight in weights.items():
            data = (folder / f"{stem}-latin-{key}-normal.woff2").read_bytes()
            faces[weight] = base64.b64encode(data).decode("ascii")
        notice = (folder / f"{stem}-LICENSE.txt").read_text("utf-8")
        yield family, faces, notice


# These wrappers warn at runtime, but their declarations don't say so.
DEPRECATED = {
    "SimObject.enable": "trick_source/sim_services/SimObject/SimObject.cpp#L111",
    "SimObject.disable": "trick_source/sim_services/SimObject/SimObject.cpp#L124",
    "exec_set_lock_memory": "include/trick/realtimesync_proto.h#L24-L25",
}


def git_version(root: Path) -> tuple[str, str]:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    revision = git("rev-parse", "HEAD")
    tags = git("tag", "--points-at", revision, "--sort=refname").splitlines()
    label = tags[0] if tags else None
    if not label:
        # The generator can live on a separate branch from the Trick source
        # it documents. Compare trees, not just the checked-out branch name.
        tips = git(
            "for-each-ref",
            "--format=%(objectname)",
            "refs/heads/master",
            "refs/remotes/origin/master",
        ).splitlines()
        if tips:
            master = tips[0]  # Local master sorts before origin/master.
            if revision == master or not git(
                "diff",
                "--name-only",
                master,
                revision,
                "--",
                ".",
                ":(exclude)reference/",
                ":(exclude).github/workflows/",
            ):
                revision, label = master, "master"
    short = git("rev-parse", "--short=7", revision)
    return revision, f"{label} ({short})" if label else short


def _overloads(rows: list[Record]) -> Record:
    """One entry per qualified callable; retain each overload's own evidence."""
    declarations = {}
    for record in rows:
        row = record.copy()
        location = (row["source"], row["line"])
        key = row.pop("declaration_id", (*location, row.get("signature")))
        if key in declarations:
            original = declarations[key]
            if (original["source"], original["line"]) != location:
                original.setdefault("other_sources", []).append(
                    f"{row['source']}#L{row['line']}"
                )
        else:
            declarations[key] = row
    variants = list(declarations.values())
    if len(variants) == 1:
        return variants[0]
    first = variants[0]
    entry: Record = {
        "name": first["name"],
        "interface": first["interface"],
        "kind": first["kind"],
        "source": first["source"],
        "line": first["line"],
        "overloads": variants,
    }
    if all(v.get("status") == "deprecated" for v in variants):
        entry["status"] = "deprecated"
    return entry


def _group_native(records: Iterable[Record]) -> Iterator[Record]:
    groups: defaultdict[tuple[str, str, str], list[Record]] = defaultdict(list)
    for row in records:
        if row["interface"] in ("C", "C++") and row["kind"] in ("function", "method"):
            groups[row["interface"], row["kind"], row["name"]].append(row)
        else:
            yield row
    for rows in groups.values():
        yield _overloads(rows)


def _location(row: Record) -> tuple[str, int]:
    return row["source"], row["line"]


def _proxy_pairs(rows: list[Record]) -> Iterator[tuple[int, int, tuple[str, int]]]:
    """Match a header-backed SWIG spelling to one qualified native declaration."""
    candidates = defaultdict(list)
    method_locations = set()
    for i, row in enumerate(rows):
        if row["interface"] not in {"C", "C++", "C/C++"} or "source" not in row:
            continue
        name = row["name"].removeprefix("Trick::")
        kind = row["kind"]
        if kind in {"struct", "union"}:
            kind = "class"
        elif kind == "enumerator":
            kind = "member" if "::" in name else "constant"
        elif kind in {"macro", "variable"}:
            kind = "constant"
        elif kind == "method":
            short = name.rsplit("::", 1)[-1]
            method_locations.update(
                (_location(v), short) for v in row.get("overloads", [row])
            )
        elif kind not in {"class", "member", "function"}:
            continue
        candidates[kind, name].append(i)

    for i, proxy in enumerate(rows):
        if proxy["interface"] != "Python" or not proxy["name"].startswith("trick."):
            continue
        source = proxy.get("source", "")
        if not source.startswith("include/trick/") or Path(source).suffix not in {
            ".h",
            ".hh",
            ".hpp",
        }:
            continue  # Not a generated proxy, e.g. a Python shortcut.
        name = proxy["name"].removeprefix("trick.").replace(".", "::")
        kind = proxy["kind"]
        if name.count("::") != (1 if kind in {"method", "member"} else 0):
            continue  # SWIG exports into trick, not Python submodules.
        matches = candidates.get((kind, proxy.get("native_name", name)), ())
        # Class anchors identify the header, not the field.
        if kind != "function":
            matches = [j for j in matches if rows[j]["source"] == source]
        if len(matches) != 1:
            continue
        (j,) = matches
        # Don't move an accurate proxy link to the first of several overloads.
        declaration = rows[j]
        for variant in declaration.get("overloads", ()):
            if _location(variant) == _location(proxy):
                declaration = variant
                break
        # Only cross headers when the scanner picked a method rather than
        # the global function (e.g. MemoryManager::var_exists).
        if declaration["source"] != source and (
            kind != "function" or (_location(proxy), name) not in method_locations
        ):
            continue
        yield i, j, _location(declaration)


def catalog(
    records: Iterable[Record], pages, wrappers: dict[str, str] | None = None
) -> list[Record]:
    links = {
        name: slug
        for slug, page in pages.items()
        for name in [page["name"], *page["aliases"]]
    }
    entries: dict[tuple[str | int, ...], Record] = {}
    for record in _group_native(records):
        name = record["name"]
        entry: Record = {"scope": "trick", "status": "unreviewed", **record}
        if name in links:
            entry["page"] = links[name]
        symbol = name.replace("::", ".").removeprefix("Trick.").removeprefix("trick.")
        if symbol in DEPRECATED:
            entry.update(status="deprecated", evidence=DEPRECATED[symbol])
        # Merge docs, definitions, and shortcuts by spelling on other surfaces.
        key = (name.casefold(), name, entry["interface"], entry["kind"])
        if entry["interface"] in ("C", "C++", "C/C++"):
            key += (entry["source"], entry["line"], entry.get("signature", ""))
        if key not in entries:
            entries[key] = entry
            continue
        prior = entries[key]
        if (prior["source"], prior["line"]) != (entry["source"], entry["line"]):
            location = f"{entry['source']}#L{entry['line']}"
            prior.setdefault("other_sources", []).append(location)
        for field in ("signature", "summary", "requires"):
            if field in entry:
                prior.setdefault(field, entry[field])
        if "aliases" in entry:
            prior["aliases"] = sorted(
                set(prior.get("aliases", [])) | set(entry["aliases"])
            )
        if prior["status"] == "unreviewed":
            prior["status"] = entry["status"]
    rows = [entries[key] for key in sorted(entries)]
    for i, j, location in _proxy_pairs(rows):
        proxy, declaration = rows[i], rows[j]
        proxy["source"], proxy["line"] = location
        if declaration["status"] == "deprecated":
            proxy["status"] = "deprecated"
        # Don't replace Python documentation, infer shortcut behavior from
        # a shadowed C wrapper, or pick just one overload's description.
        if proxy.get("summary"):
            continue
        if proxy["kind"] == "function" and (
            proxy.get("aliases")
            or proxy.get("other_sources")
            # This header describes getters as setters and documents C-only
            # forms of the checkpoint shortcuts.
            or proxy["source"] in checkpoint.SERVICE.prototypes
        ):
            continue
        briefs = {v.get("summary") for v in declaration.get("overloads", [declaration])}
        if len(briefs) == 1 and (brief := briefs.pop()):
            proxy["summary"] = brief
    if wrappers:
        _link_wrappers(rows, wrappers)
    return rows


def _link_wrappers(rows: list[Record], wrappers: dict[str, str]) -> None:
    """Link only spellings actually present in the native and SWIG inventories."""
    symbols = {(r["interface"], r["kind"], r["name"]): r for r in rows}
    for name, target in wrappers.items():
        wrapper = symbols.get(("C", "function", name))
        method = symbols.get(("C++", "method", target))
        if not wrapper or not method:
            continue
        python_method = target.replace("Trick::", "trick.").replace("::", ".")
        for row in (
            method,
            wrapper,
            symbols.get(("Python", "method", python_method)),
            symbols.get(("Python", "function", "trick." + name)),
        ):
            if row:
                row["operation"] = target


def search_groups(entries: list[Record]) -> list[list[Record]]:
    """Keep related bindings together, C++ before C within each language."""
    keys: list[Hashable | None] = [e.get("page") or e.get("operation") for e in entries]
    for i, entry in enumerate(entries):
        if keys[i]:
            continue
        if entry["interface"] == "Build" and entry["kind"] in {
            "environment variable",
            "make variable",
        }:
            keys[i] = ("variable", entry["name"])
        elif entry.get("source") == bindings.DEFAULTS.as_posix() and entry["kind"] in {
            "object",
            "member",
        }:
            keys[i] = ("default", entry["name"], entry["kind"])
    for i, j, location in _proxy_pairs(entries):
        if not keys[i] and not keys[j] and _location(entries[i]) == location:
            keys[i] = keys[j] = ("pair", j)
    # Direct module aliases (e.g. add_read = trick.ippython_add_read) share
    # their target's declarations. Don't infer targets for bound methods.
    functions = {
        e["name"]: i
        for i, e in enumerate(entries)
        if e["interface"] == "Python" and e["kind"] == "function"
    }
    for i, entry in enumerate(entries):
        if keys[i] or not entry.get("source", "").endswith("/shortcuts.py"):
            continue
        aliases = entry.get("aliases", [])
        if (
            len(aliases) == 1
            and (j := functions.get(aliases[0])) is not None
            and not entries[j].get("page")
            and not entries[j].get("operation")
        ):
            keys[i] = keys[j] = keys[j] or ("alias", j)
    groups: defaultdict[Hashable, list[Record]] = defaultdict(list)
    for i, entry in enumerate(entries):
        key = keys[i] or i
        groups[key].append(entry)

    def order(entry: Record) -> tuple[bool, bool]:
        python = entry["interface"] == "Python"
        return python, entry["kind"] == "function"

    return [sorted(group, key=order) for group in groups.values()]


def add_pages(entries: list[Record], pages) -> None:
    for module in MODULES:
        module.add_pages(entries, pages)
    phases.annotate(pages)
    # Authorship is evidence of review, not an upstream support designation.
    for row in entries:
        page = pages.get(row.get("page"))
        if not page:
            continue
        if "status" in page:
            row["status"] = page["status"]
        elif row["status"] == "unreviewed":
            row["status"] = "reviewed"


def coverage(entries: list[Record]):
    groups = search_groups(entries)
    return {
        "total": len(entries),
        "results": len(groups),
        "results_by_interface": Counter(
            interface
            for group in groups
            for interface in sorted({row["interface"] for row in group})
        ),
        "by_interface": Counter(e["interface"] for e in entries),
        "by_kind": Counter(e["kind"] for e in entries),
        "by_status": Counter(e["status"] for e in entries),
        "with_summary": sum(
            any(v.get("summary") for v in e.get("overloads", [e])) for e in entries
        ),
        "overload_groups": sum("overloads" in e for e in entries),
        "wrapper_operations": len({
            e["operation"]
            for e in entries
            if "operation" in e
            and e["kind"] == "function"
            and e["interface"] != "Python"
        }),
        "linked_to_page": sum("page" in e for e in entries),
        "with_aliases": sum(bool(e.get("aliases")) for e in entries),
    }


def _search_record(entry):
    # Authored pages render their own prose and source links. Keep each
    # declaration distinct so prefix searches can match any overload.
    if "page" in entry:
        record = {
            k: entry[k]
            for k in (
                "name",
                "aliases",
                "interface",
                "kind",
                "status",
                "page",
                "anchor",
                "signature",
                "requires",
            )
            if k in entry
        }
        if "overloads" in entry:
            record["overloads"] = [
                {k: v[k] for k in ("signature", "status", "requires") if k in v}
                for v in entry["overloads"]
            ]
        return record
    return {
        k: v
        for k, v in entry.items()
        if k != "scope" and not (k == "status" and v == "unreviewed")
    }


def _search_group(group):
    records = [_search_record(row) for row in group]
    # Unreviewed Python proxies often use the exact same brief as their
    # native declaration. Store it once, even when filters split the group.
    for record in records[1:]:
        if record.get("summary") and record["summary"] == records[0].get("summary"):
            del record["summary"]
            record["sameSummary"] = True
    return records


# Keep the catalog and search index plain text. Mark up only recognizable
# code spellings, not ordinary words that happen to be method names.
_CODE = re.compile(
    r"""
    "(?:[^"\\\n]|\\.)*" |
    \b(?:
        log_<group>(?:\.\w+)? | log_\* | chkpnt_(?:<time>)? | trick-CP
        | [a-zA-Z_]\w*(?:(?:::|\.)[a-zA-Z_]\w*)+
        | [a-zA-Z_]\w*_\w+ | _[A-Z][A-Z0-9]* | \w*[a-z][A-Z][a-z]\w*
        | SIG[A-Z0-9]+ | NULL | nullptr | REF2 | DRAscii | DRBinary | DRHDF5
        | (?:[Tt]rue|[Ff]alse)(?!-) | OSError | IOError | [a-zA-Z_]\w*=\.\.\.
        | printf | snprintf | bool | None | [a-zA-Z_]\w*(?=\()
    )(?!\w)(?:\([^()\n]*\))?
    """,
    re.VERBOSE,
)


def _prose(text: str) -> str:
    """Escape the prose and the identifiers, including literal angle brackets."""
    from markupsafe import Markup

    # Use typographic apostrophes in possessives, never inside code or examples.
    def prose(start: int, end: int | None = None) -> str:
        return re.sub(r"(?<=\w)'s\b", "’s", text[start:end])

    parts = []
    start = 0
    for match in _CODE.finditer(text):
        parts.extend((
            prose(start, match.start()),
            Markup("<code>{}</code>").format(match[0]),
        ))
        start = match.end()
    parts.append(prose(start))
    return Markup("").join(parts)


def render(data) -> str:
    from jinja2 import Environment, FileSystemLoader, StrictUndefined

    env = Environment(
        loader=FileSystemLoader(HERE / "templates"),
        autoescape=True,
        # Don't repeat indentation before Jinja block tags in every article.
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )
    env.policies["json.dumps_kwargs"] = {"separators": (",", ":")}
    env.filters["prose"] = _prose
    public_topics = defaultdict(set)
    public_operations = Counter()
    for page in data["pages"].values():
        if "topic" in page and page.get("status") != "internal":
            public_topics[page["service"]].add(page["topic"])
            public_operations[page["service"]] += 1
    groups = search_groups(data["entries"])
    public = [group for group in groups if group[0].get("status") != "internal"]
    samples, steps = recording_probe.expected_rows()
    return env.get_template("index.html").render(
        trick_license=(ROOT / "LICENSE").read_text("utf-8"),
        fonts=list(_fonts()),
        motion_samples=samples,
        motion_steps=steps,
        kinds=json.loads((HERE / "kinds.json").read_text("utf-8")),
        search_pages={
            slug: {k: page[k] for k in ("name", "kind", "aliases", "summary")}
            for slug, page in data["pages"].items()
        },
        service_links={
            **{data["pages"][s.slug]["category"]: s.slug for s in SERVICES},
            "Scheduling": "executive",
        },
        groups=[_search_group(group) for group in groups],
        services={service.slug: service for service in SERVICES},
        public_topics=public_topics,
        public_operations=public_operations,
        public_results=len(public),
        public_records=sum(map(len, public)),
        public_interfaces=Counter(
            interface
            for group in public
            for interface in {row["interface"] for row in group}
        ),
        **data,
    )


def build_catalog(*, strict: bool = False):
    """Collect source data before running a simulation or writing any output."""
    pages = json.loads((HERE / "pages.json").read_text(encoding="utf-8"))
    diagnostics: list[str] = []
    declarations = list(native.inventory(ROOT, diagnostics))
    if strict and diagnostics:
        raise SystemExit(
            "Clang could not parse all Trick headers. Check CPATH and LLVM_HOME:\n"
            + "\n".join(diagnostics)
        )
    entries = catalog(
        chain(
            declarations,
            bindings.inventory(ROOT),
            language.inventory(ROOT),
        ),
        pages,
        native.wrappers(ROOT),
    )
    add_pages(entries, pages)
    report = coverage(entries)
    report["clang_errors"] = diagnostics
    for service in SERVICES:
        report[f"{service.slug}_operations"] = sum(
            p.get("service") == service.slug for p in pages.values()
        )
    return entries, pages, report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify",
        action="store_true",
        help="require a clean header scan and compare bindings with a simulation",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=HERE / "build",
        help="output directory (default: reference/build)",
    )
    args = parser.parse_args()
    entries, pages, report = build_catalog(strict=args.verify)
    revision, version = git_version(ROOT)
    if args.verify:
        observed = verify.observe(ROOT)
        report["runtime"] = verify.compare(entries, observed)
        report["memory_runtime"] = verify.compare_memory(entries, observed)
        report["integration_runtime"] = verify.compare_service(
            entries, pages, observed, "Integration"
        ) | {"motion": observed["motion"]}
        report["recording_runtime"] = verify.compare_service(
            entries,
            pages,
            observed,
            "Data Recording",
            instance=recording.DISPATCHER.instance,
        ) | {"logs": observed["logs"]}
        report["checkpoint_runtime"] = verify.compare_service(
            entries,
            pages,
            observed,
            "Checkpoint and Restart",
            instance=checkpoint.SERVICE.instance,
        ) | {"restart": observed["restart"]}
        report["variable_server_runtime"] = verify.compare_service(
            entries,
            pages,
            observed | verify.client_names(ROOT / variable_server.CLIENT),
            "Variable Server",
            instance=variable_server.SERVICE.instance,
        )
    data = {
        "version": version,
        "revision": revision,
        "coverage": report,
        "pages": pages,
        "entries": entries,
    }
    html = render(data)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for stem, value in [("catalog", data), ("coverage", report)]:
        text = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)
        (out / f"{stem}.json").write_text(text + "\n", encoding="utf-8")
    (out / "index.html").write_text(html, encoding="utf-8")
    summary = {k: v for k, v in report.items() if not k.endswith("runtime")}
    print(json.dumps(summary, indent=2))
    if args.verify:
        for label, runtime in (
            ("Executive", report["runtime"]),
            ("Memory Manager", report["memory_runtime"]),
            ("Integration", report["integration_runtime"]),
            ("Data Recording", report["recording_runtime"]),
            ("Checkpoint and Restart", report["checkpoint_runtime"]),
            ("Variable Server", report["variable_server_runtime"]),
        ):
            print(f"{label} Python paths observed: {len(runtime['observed'])}")
            print("Missing:", runtime["missing"])
            if "additional_members" in runtime:
                print("Additional:", runtime["additional_members"])
        print("Log readback:", observed["logs"]["formats"])
        print("Restored:", observed["restart"]["restored"])
        print("Resumed:", observed["restart"]["final"])
        if observed["logs"]["skipped"]:
            print(observed["logs"]["skipped"])
    print(f"Open {(out / 'index.html').as_uri()}")


if __name__ == "__main__":
    main()
