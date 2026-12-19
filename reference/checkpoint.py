"""Simulation checkpoints, restart hooks, and the Classic text format."""

from collections import defaultdict

import operations

SERVICE = operations.Service(
    slug="checkpoint",
    class_name="CheckPointRestart",
    instance="trick_cpr.cpr",
    prototypes={"include/trick/CheckPointRestart_c_intf.hh"},
    topics=(
        "Write checkpoints",
        "Schedule checkpoints",
        "Load and restart",
        "Paths and resources",
        "Framework services",
    ),
    files=("methods.json",),
    shortcuts={"checkpoint": "checkpoint", "load_checkpoint": "load_checkpoint"},
)

HOOKS = {"checkpoint", "post_checkpoint", "preload_checkpoint", "restart"}
STL_API = {"trick/checkpoint_stl.hh", "checkpoint_stl", "restore_stl", "delete_stl"}

FIELDS = {
    "checkpoint_times": "Pending one-time requests in tics, earliest first.",
    "safestore_period": "Interval in tics between recurring writes.",
    "safestore_time": "Absolute simulation time in tics of the next recurring write.",
    "pre_init_checkpoint": "Whether to write chkpnt_pre_init in initialization phase 1.",
    "post_init_checkpoint": "Whether to write chkpnt_post_init in initialization phase 65535.",
    "end_checkpoint": "Whether to write chkpnt_end in shutdown phase 0.",
    "safestore_enabled": "Whether to write chkpnt_safestore at each due time.",
    "output_file": "Path of the last attempted write, even if the write failed.",
    "load_checkpoint_file_name": "Pending input path. The load job clears the path before returning.",
    "redirect_data_recording": "Whether to change the output directory before restart jobs run.",
    "redirected_data_recording_directory": "Requested output directory for the restart.",
    "cpu_num": "−1 for writes in the simulation process. A positive number requests a fork.",
}


def _declarations(entries, pages):
    fields = {}
    agents = defaultdict(list)
    templates = {}
    stl_helpers = defaultdict(list)
    for row in entries:
        name = row["name"]
        source = row["source"]
        if row["kind"] == "job class" and name in HOOKS:
            # The checkpoint job is not the checkpoint() call.
            row["page"] = "checkpoint-jobs"
        elif (
            source == "include/trick/CheckPointRestart.hh"
            and row["kind"] == "member"
            and name.startswith((
                "Trick::CheckPointRestart::",
                "trick.CheckPointRestart.",
            ))
        ):
            row["page"] = "checkpoint-internals"
            if row["interface"] == "C++":
                fields[name.removeprefix("Trick::CheckPointRestart::")] = row
        elif source in {
            "include/trick/CheckPointAgent.hh",
            "include/trick/ClassicCheckPointAgent.hh",
        }:
            row["page"] = "checkpoint-agent"
            if row["interface"] == "C++" and row["kind"] in {"member", "method"}:
                agents[name.rsplit("::", 1)[0]].extend(
                    v["signature"] for v in row.get("overloads", [row])
                )
        elif source.startswith("include/trick/checkpoint_"):
            public = name in STL_API
            row["page"] = "checkpoint-stl" if public else "checkpoint-stl-layout"
            if row["kind"] != "function":
                continue
            signatures = [v["signature"] for v in row.get("overloads", [row])]
            if public:
                templates[name] = signatures
            else:
                stl_helpers[source.removeprefix("include/")].extend(signatures)

    if fields.keys() != FIELDS.keys():
        raise ValueError(
            "CheckPointRestart fields out of sync: "
            f"undocumented: {sorted(fields.keys() - FIELDS.keys())}, "
            f"no longer declared: {sorted(FIELDS.keys() - fields.keys())}"
        )
    pages["checkpoint-internals"]["fields"] = [
        {"signature": row["signature"], "summary": FIELDS[name], "line": row["line"]}
        for name, row in sorted(fields.items(), key=lambda item: item[1]["line"])
    ]
    pages["checkpoint-agent"]["declarations"] = agents
    pages["checkpoint-stl"]["templates"] = templates
    pages["checkpoint-stl-layout"]["declarations"] = stl_helpers


def add_pages(entries, pages):
    operations.add_pages(SERVICE, entries, pages)
    _declarations(entries, pages)
    for page in pages.values():
        if page.get("service") == SERVICE.slug:
            page["related"].append("checkpoint")
        elif (
            page.get("service") == "memory"
            and page["topic"] == "Checkpoint and restore"
        ):
            page["related"].append("checkpoint-file")
    pages["checkpoint-checkpoint"]["related"].extend([
        "checkpoint-jobs",
        "checkpoint-file",
        "memory-get_checkpoint_write_state",
    ])
    pages["checkpoint-load_checkpoint"]["related"].extend([
        "checkpoint-jobs",
        "checkpoint-stl",
        "memory-get_checkpoint_restore_state",
        "recording",
    ])
    pages["checkpoint-load_checkpoint_job"]["related"].append("checkpoint-jobs")
    pages["job-system_checkpoint"]["related"].extend(["checkpoint", "checkpoint-jobs"])
    pages["recording"]["related"].append("checkpoint-load_checkpoint")
