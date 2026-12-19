"""Data recording groups, dispatcher controls, modes, and file formats."""

from dataclasses import replace

import operations

SERVICE = operations.Service(
    slug="recording",
    class_name="DataRecordGroup",
    instance=None,
    example_object="group",
    prototypes=set(),
    topics=(
        "Group setup",
        "Group registration",
        "Sampling",
        "Recording controls",
        "Buffering and output",
        "Checkpoint and restart",
        "Framework services",
    ),
    files=("groups.json",),
    parameter_file="group_parameters.json",
    shortcuts={},
)

# Both classes have enable(), disable(), set_max_file_size(), etc. The free
# functions dispatch through the default dispatcher, not an individual group.
DISPATCHER = replace(
    SERVICE,
    class_name="DataRecordDispatcher",
    instance="trick_data_record.drd",
    example_object=None,
    prototypes={"include/trick/data_record_proto.h"},
    files=("dispatcher.json",),
    parameter_file="dispatcher_parameters.json",
    method_prefix="dispatcher-",
)


def _modes(entries, pages):
    operations.constants(
        entries,
        pages,
        "include/trick/DataRecordGroup.hh",
        "recording-modes",
        by_enum={"DR_Type": "recording-internals"},
    )
    descriptions = SERVICE.read("modes.json")
    for slug in ("recording-modes", "recording-internals"):
        page = pages[slug]
        page["descriptions"] = {
            name: descriptions.pop(name)
            for values in page["constants"].values()
            for name in values
        }
    if descriptions:
        raise ValueError("Recording modes do not match DataRecordGroup.hh")


def _fields(entries, pages):
    fields = {"recording": [], "recording-internals": []}
    internal = {
        "time_value_attr",
        "num_variable_names",
        "variable_names",
        "variable_alias",
        "rec_buffer",
        "num_change_variable_names",
        "change_variable_names",
        "change_variable_alias",
        "change_buffer",
        "buffer_num",
        "writer_num",
        "total_bytes_written",
        "max_size_warning",
        "writer_buff",
        "writer_buff_size",
        "write_job",
    }
    overrides = {
        "record": "Whether the group can sample and write data.",
        "inited": "Whether the group has completed initialization.",
        "group_name": "Unique group name used for lookup and the log filename.",
        "output_dir": "Directory for the group's log files.",
        "file_name": "Path to the data file, including the filename extension.",
        "freq": "Rule for selecting samples to record.",
        "cycle": "Initial job period. Use set_cycle to update the actual schedule.",
        "start": "Initially zero. Changing this field does not delay the sampling job.",
        "time_value_attr": "Attributes for the time column, a double in seconds.",
        "single_prec_only": (
            "Labels doubles as float in the header. Use set_single_prec_only "
            "to change ASCII precision. Binary and HDF5 data retain double precision."
        ),
        "max_num": "Buffer capacity in rows. Call set_max_buffer_size before initialization.",
        "max_file_size": "Byte limit for ASCII and binary batches. HDF5 ignores the limit.",
        "total_bytes_written": "Bytes the ASCII or binary writer counts, including the data file's header.",
        "buffer_num": "Number of rows collected since initialization, including overwritten rows.",
        "writer_num": "Index of the next row to write, before wrapping to a buffer slot.",
        "max_size_warning": "Whether the writer has warned that the file exceeds the size limit.",
        "writer_buff_size": "Size of the ASCII row buffer in bytes.",
        "write_job": "Sampling job whose next execution time follows the logging periods.",
        "num_change_variable_names": "Number of watched variables to save in a checkpoint.",
        "change_variable_names": "Names of watched variables to save in a checkpoint.",
        "change_variable_alias": "Aliases of watched variables to save in a checkpoint.",
        "change_buffer": "One comparison buffer for each variable added with add_change_variable.",
    }
    for row in entries:
        if row["source"] not in {
            "include/trick/DataRecordGroup.hh",
            "include/trick/DataRecordDispatcher.hh",
        }:
            continue
        # Match owners on both surfaces, without treating future declarations
        # in these shared headers as documented framework internals.
        name = row["name"].replace("::", ".").split(".")
        if len(name) < 2:
            continue
        owner = name[1]
        if owner == SERVICE.class_name:
            if row["kind"] != "member":
                continue
            short = name[-1]
            slug = "recording-internals" if short in internal else "recording"
            row["page"] = slug
            if row["interface"] == "C++":
                summary = overrides.get(short, row.get("summary", ""))
                fields[slug].append({**row, "summary": summary})
        elif owner == DISPATCHER.class_name:
            if row["kind"] == "member":
                row["page"] = (
                    "recording-internals"
                    if name[-1] == "drd_writer_thread"
                    else DISPATCHER.instance
                )
        elif owner in {
            "DataRecordBuffer",
            "LoggingCycle",
            "DRDWriterThread",
            "DRDMutexes",
        }:
            row["page"] = "recording-internals"
    for slug, members in fields.items():
        pages[slug]["fields"] = sorted(members, key=lambda f: f["line"])


def add_pages(entries, pages):
    for service in (SERVICE, DISPATCHER):
        operations.add_pages(service, entries, pages)
    _modes(entries, pages)
    _fields(entries, pages)
    formats = SERVICE.read("formats.json")
    pages["recording"]["formats"] = list(formats)
    for name, doc in formats.items():
        pages[name] = operations.class_page(
            entries,
            "Trick::" + name,
            name,
            doc,
            "Format",
            "Data Recording",
            ["recording", "recording-modes", "recording-dispatcher-add_group"],
        )
    # Group internal overrides with the hook, not with the public format.
    # Otherwise a hidden method still matches a search for its exact spelling.
    for row in entries:
        if row["name"] == "trick.data_record_cpu_set":
            # Keep the shortcut public, but index its nested writer path
            # alongside the writer rather than the dispatcher.
            pages["recording-internals"]["aliases"].extend(row.pop("aliases", []))
        if row.get("page") not in formats or row["kind"] != "method":
            continue
        method = row["name"].replace("::", ".").split(".")[-1]
        if method.startswith("format_specific_"):
            row["page"] = SERVICE.method_slug(method)
        elif method.startswith("~"):
            row["page"] = SERVICE.method_slug("~DataRecordGroup")
    for page in pages.values():
        if page.get("service") != SERVICE.slug:
            continue
        if page["topic"] in {"Sampling", "Buffering and output", "Group registration"}:
            page["related"].append("recording-modes")
        method = page["index_name"]
        if method.removeprefix("~") in {SERVICE.class_name, DISPATCHER.class_name}:
            continue
        if page["name"].startswith("Trick::DataRecordDispatcher::"):
            page["index_name"] = "drd." + method
        elif page["name"].startswith("Trick::DataRecordGroup::"):
            page["index_name"] = "group." + method
            page["aliases"].append("group." + method)
            for name, doc in formats.items():
                if method not in doc["methods"]:
                    page["aliases"].append(f"trick.{name}.{method}")
    pages["job-data_record"]["related"].extend(["recording", "recording-modes"])
    pages["integration-loop"]["related"].append("recording")
