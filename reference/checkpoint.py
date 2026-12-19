"""Simulation checkpoints, restart hooks and the classic text representation."""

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
    "checkpoint_times": "Pending one-shot times in tics, earliest first.",
    "safestore_period": "Recurring interval in tics. Set the period before enabling.",
    "safestore_time": "Next recurring write time, in absolute simulation tics.",
    "pre_init_checkpoint": "Request chkpnt_pre_init at initialization phase 1.",
    "post_init_checkpoint": "Request chkpnt_post_init at initialization phase 65535.",
    "end_checkpoint": "Request chkpnt_end at shutdown phase 0.",
    "safestore_enabled": "Allow periodic writes to chkpnt_safestore.",
    "output_file": "Last checkpoint output path, not proof of a successful write.",
    "load_checkpoint_file_name": "Pending input path. Empty after the load job returns.",
    "redirect_data_recording": "Apply the stored directory before restarting jobs.",
    "redirected_data_recording_directory": "Requested new output directory.",
    "cpu_num": "−1 for an in-process write; a positive number requests a fork.",
}


def add_pages(entries, pages):
    operations.add_pages(SERVICE, entries, pages)
    fields = []
    agents = defaultdict(list)
    templates = {}
    stl_helpers = defaultdict(list)
    for row in entries:
        name = row["name"]
        source = row["source"]
        if row["kind"] == "job class" and name in HOOKS:
            # The checkpoint job is not the checkpoint() call.
            row["page"] = "checkpoint-jobs"
        elif source == "include/trick/CheckPointRestart.hh" and row["kind"] == "member":
            row["page"] = "checkpoint-internals"
            if row["interface"] == "C++":
                fields.append({
                    "signature": row["signature"],
                    "summary": FIELDS[name.split("::")[-1]],
                    "line": row["line"],
                })
        elif source in {
            "include/trick/CheckPointAgent.hh",
            "include/trick/ClassicCheckPointAgent.hh",
        }:
            row["page"] = "checkpoint-agent"
            if row["interface"] == "C++" and row["kind"] in {"member", "method"}:
                agents[name.rsplit("::", 1)[0]].append(row["signature"])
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

    pages["checkpoint-internals"]["fields"] = sorted(fields, key=lambda f: f["line"])
    pages["checkpoint-agent"]["declarations"] = agents
    pages["checkpoint-stl"]["templates"] = templates
    pages["checkpoint-stl-layout"]["declarations"] = stl_helpers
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
