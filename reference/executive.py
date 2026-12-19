"""Executive operations, simulation modes, and job classes."""

import operations

SERVICE = operations.Service(
    slug="executive",
    class_name="Executive",
    instance="trick_sys.sched",
    prototypes={"include/trick/exec_proto.h", "include/trick/exec_proto.hh"},
    topics=(
        "Time and frames",
        "Run control",
        "Jobs and objects",
        "Threads",
        "Diagnostics",
        "Lifecycle",
    ),
    files=("accessors.json", "operations.json"),
    shortcuts={"stop": "stop", "run": "run", "freeze": "freeze"},
)

SCHEDULING_RULES = {
    "Scheduling rules": "docs/documentation/building_a_simulation/Simulation-Definition-File.md#L220-L319",
}
SPECIAL_JOB_SOURCES = {
    "instrumentation": {
        "Example hooks": "share/trick/sim_objects/default_trick_sys.sm#L605-L606",
        "Hook insertion": "trick_source/sim_services/Executive/Executive_instrument_job.cpp#L7-L99",
        "Hook dispatch": "trick_source/sim_services/ScheduledJobQueue/ScheduledJobQueueInstrument.cpp#L11-L35",
    },
    "malfunction": {
        "Event jobs": "docs/documentation/running_a_simulation/Input-File.md#L551-L577",
        "Condition": "trick_source/sim_services/InputProcessor/IPPythonEvent.cpp#L211-L228",
        "Action": "trick_source/sim_services/InputProcessor/IPPythonEvent.cpp#L366-L382",
        "Generated return value": "libexec/trick/pm/parse_s_define.pm#L906-L918",
    },
}


def add_pages(entries, pages):
    operations.add_pages(SERVICE, entries, pages)
    operations.constants(entries, pages, "include/trick/sim_mode.h", "sim-mode")
    for name in ("get_mode", "get_exec_command", "set_exec_command"):
        pages[SERVICE.method_slug(name)]["related"].append("sim-mode")
    for name in ("get_software_frame", "set_software_frame"):
        pages[SERVICE.method_slug(name)]["related"].append("end_of_frame")
    pages["executive-exec_terminate"]["related"].append("global-exec_terminate")
    pages["global-exec_terminate"]["related"].append("executive-exec_terminate")
    _jobs(entries, pages)


def _jobs(entries, pages):
    phases = SERVICE.read("jobs.json")
    queue = {row["name"]: row for row in entries if row["kind"] == "job class"}
    index = {}
    for phase, jobs in phases.items():
        index[phase] = []
        if phase == "Scheduled":
            jobs = sorted(jobs, key=lambda name: queue[name]["default_order"])
        for name in jobs:
            row = queue[name]
            slug = row.setdefault("page", "job-" + name)
            index[phase].append(slug)
            if slug in pages:
                continue
            cycle = name == "freeze_scheduled" or (
                phase == "Scheduled"
                and not name.startswith(("automatic", "system_", "integ_loop"))
            )
            pages[slug] = {
                "name": name,
                "kind": "Job class",
                "category": "Executive",
                "phase": phase,
                "summary": phases[phase][name],
                "order": row.get("default_order"),
                "cycle": cycle,
                "aliases": [],
                "related": ["executive", "sim-object", "end_of_frame"],
                "sources": {
                    "Registration": f"{row['source']}#L{row['line']}",
                    **SPECIAL_JOB_SOURCES.get(name, SCHEDULING_RULES),
                },
            }
    pages["executive"]["jobs"] = index
