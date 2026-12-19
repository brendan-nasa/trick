"""Integrator pass API, numerical techniques, loop classes, and event jobs."""

import operations

SERVICE = operations.Service(
    slug="integration",
    class_name="Integrator",
    instance=None,  # Selected by the model's loop, not a default sim object.
    prototypes={
        "include/trick/Integrator.hh",
        "include/trick/integrator_c_intf.h",
        "include/trick/regula_falsi.h",
    },
    topics=(
        "State and derivatives",
        "Stepping and time",
        "Configuration",
        "Dynamic events",
        "Framework services",
    ),
    files=("methods.json",),
    shortcuts={},
)


def _class_page(entries, pages, slug, name, doc, kind):
    pages[slug] = operations.class_page(
        entries,
        name,
        slug,
        doc,
        kind,
        "Integration",
        ["integration", "integration-loop", "global-getIntegrator"],
    )


def _algorithms(entries, pages):
    techniques = SERVICE.read("algorithms.json")
    values = {
        e["name"]: e["value"] for e in entries if e.get("enum") == "Integrator_type"
    }
    if values.keys() != techniques.keys():
        raise ValueError("Algorithm coverage does not match Integrator_type")
    index = []
    for name in sorted(values, key=values.__getitem__):
        doc = techniques[name]
        slug = "algorithm-" + name
        index.append(slug)
        if doc["class_name"]:
            cls = "Trick::" + doc["class_name"]
            _class_page(entries, pages, slug, cls, doc, "Algorithm")
            pages[slug]["aliases"].append(doc["title"])
        else:
            pages[slug] = {
                **doc,
                "kind": "Algorithm",
                "category": "Integration",
                "sources": {"Definition": doc["source"], **doc["sources"]},
            }
        pages[slug].update(
            name=name,
            value=values[name],
            related=[
                "integration-algorithms",
                "integration-loop",
                "integration-integrate",
            ],
        )
        for row in entries:
            if row["source"] == "include/trick/Integrator.hh" and row["name"] in {
                name,
                "trick." + name,
            }:
                row["page"] = slug
    pages["integration-algorithms"]["techniques"] = index


def _jobs(entries, pages):
    jobs = SERVICE.read("jobs.json")
    for row in entries:
        if row["kind"] == "directive" and row["name"] == "integrate":
            row["page"] = "integration-loop"
        if row["kind"] != "job class" or row["name"] not in jobs:
            continue
        name = row["name"]
        doc = jobs[name]
        slug = "job-" + name
        row["page"] = slug
        related = ["integration-loop", "job-integ_loop"]
        if name == "dynamic_event":
            related.extend(["integration-events", "global-regula_falsi"])
        else:
            related.append("integration-integrate")
        pages[slug] = {
            "summary": doc["summary"],
            "operation": doc["operation"],
            "job_syntax": doc["syntax"],
            "name": name,
            "kind": "Job class",
            "category": "Integration",
            "aliases": [],
            "related": related,
            "sources": {"Dispatch": doc["source"], **doc["sources"]},
        }
    pages["job-integ_loop"]["related"].insert(0, "integration-loop")


def _loop_dispatch(entries, pages):
    # Split out the callbacks only after class_page validates the full interface.
    dispatch = {}
    for slug in ("loop-IntegLoopSimObject", "loop-MultiDtIntegLoopSimObject"):
        loop = pages[slug]
        dispatch[slug] = {
            method: {
                "signatures": loop["declarations"].pop(method),
                "description": loop["methods"].pop(method),
            }
            for method in ("call_function", "call_function_double")
        }
        loop["related"].append("integration-internals")
    pages["integration-internals"]["dispatch"] = dispatch
    for row in entries:
        if row.get("page") in dispatch and row["kind"] == "method":
            method = row["name"].replace("::", ".").split(".")[-1]
            if method in dispatch[row["page"]]:
                row["page"] = "integration-internals"


def add_pages(entries, pages):
    events = SERVICE.read("events.json")
    for doc in events.values():
        doc["topic"] = "Dynamic events"
    operations.add_pages(SERVICE, entries, pages, extra_functions=events)
    _algorithms(entries, pages)
    _jobs(entries, pages)
    for name, doc in SERVICE.read("loops.json").items():
        slug = "loop-" + name.removeprefix("Trick::")
        _class_page(entries, pages, slug, name, doc, "Loop")
    _loop_dispatch(entries, pages)
    pages["loop-IntegrationManager"]["sources"]["Protected scheduler member"] = (
        "include/trick/IntegLoopScheduler.hh#L306-L324"
    )

    operations.constants(
        entries, pages, "include/trick/regula_falsi.h", "integration-events"
    )
    fields = []
    for row in entries:
        if row["name"] in {
            "load_state_element",
            "trick.load_state_element",
            "Trick::Integrator::state_origin",
            "trick.Integrator.state_origin",
        } or (
            row["source"] == "include/trick/ABM_Integrator.hh"
            and row["kind"] == "member"
        ):
            row["requires"] = "Native integrators"
        if (
            row["source"] == "include/trick/regula_falsi.h"
            and row["kind"] != "function"
        ):
            row["page"] = "integration-events"
            if row["kind"] == "member" and row["interface"] != "Python":
                field = row.copy()
                field["summary"] = {
                    "REGULA_FALSI::function_slope": "Stored direction inferred from previous samples.",
                    "REGULA_FALSI::mode": "Requested direction of crossing.",
                    "REGULA_FALSI::fires": "Number of times the event has fired. Update this count in your model. The estimator does not increment it.",
                }.get(row["name"], field["summary"].removeprefix("s "))
                fields.append(field)
        if row["source"] == "include/trick/Integrator.hh" and row["kind"] == "member":
            row["page"] = "integration-internals"
        if row["source"] == "include/trick/IntegJobClassId.hh":
            row["page"] = "integration-loop"
    pages["integration-events"]["fields"] = sorted(fields, key=lambda f: f["line"])
    pages["global-getIntegrator"]["aliases"].append("getIntegrator")
    for page in pages.values():
        if page.get("service") != "integration":
            continue
        if page["topic"] == "Dynamic events":
            page["related"].extend(["integration-events", "job-dynamic_event"])
        else:
            page["related"].extend(["integration-loop", "integration-algorithms"])
    for name in ("state_in", "deriv_in", "deriv2_in", "state_out"):
        pages["integration-" + name]["caution"] = (
            "Use the null-terminated address list in native model code. "
            "The generated Python wrapper forwards only the first pointer, "
            "not an arbitrary list of state components."
        )
