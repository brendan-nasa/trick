"""Typical call sites or ordering constraints, not a list of legal modes.

Use the canonical operation, not a wrapper spelling or a word in its summary.
Each page supplies its implementation source; the default job timings below
come from share/trick/sim_objects/default_trick_sys.sm.
"""

_SERVICES = {"executive", "memory", "recording", "checkpoint"}
_INPUT_OR_JOB = "Input file or scheduled model job"
_TERMINATE = "Main-thread job during initialization or execution"

# Keep method groups explicit: adding a new operation needs a timing review.
_GROUPS = {
    "Trick::Executive::": {
        _INPUT_OR_JOB: (
            "get_sim_time",
            "get_time_tics",
            "get_time_tic_value",
            "get_software_frame",
            "get_software_frame_tics",
            "get_freeze_frame",
            "get_freeze_frame_tics",
            "get_mode",
            "get_exec_command",
            "get_enable_freeze",
            "get_freeze_command",
            "get_freeze_on_frame_boundary",
            "get_terminate_time",
            "set_terminate_time",
            "get_scheduled_start_index",
            "get_current_version",
            "get_rt_nap",
            "get_attach_debugger",
            "get_debugger_command",
            "get_stack_trace",
            "get_trap_sigbus",
            "get_trap_sigfpe",
            "get_trap_sigsegv",
            "get_trap_sigabrt",
            "get_trap_sigchld",
        ),
        # Executive_init sets the first frame boundary after initialization.
        "Input file before scheduling starts": (
            "set_time",
            "set_time_tics",
            "set_software_frame",
            "set_freeze_command",
        ),
        "At startup, before scheduling starts and before you set stops, freezes, or checkpoints": (
            "set_time_tic_value",
        ),
        "During an exec_time_tic_changed job": ("get_old_time_tic_value",),
        "During Run mode": ("get_frame_count",),
        "Before entering Freeze mode": ("set_freeze_frame",),
        "Before a timed freeze is due": ("set_freeze_on_frame_boundary",),
        "During Freeze mode": ("get_freeze_frame_count", "get_freeze_time_tics", "run"),
        "In input.py or during Run mode": ("freeze",),
        "In input.py for a timed stop, or during Run or Freeze mode to exit": ("stop",),
        "During Run or Freeze mode": ("set_exec_command",),
        _TERMINATE: ("exec_terminate",),
        "After the Executive catches an exception": ("get_except_return",),
        # s_source.pm registers classes before objects. Executive_add_sim_object
        # queues jobs and notifies only the schedulers already registered.
        "Before registering the affected simulation objects": (
            "register_scheduler",
            "add_scheduled_job_class",
        ),
        "Before the object's first job is due": ("add_sim_object",),
        "After object registration": (
            "get_sim_objects",
            "get_sim_object_by_name",
            "get_sim_object_onoff",
            "set_sim_object_onoff",
            "set_sim_object_jobs_onoff",
        ),
        "After registration, while the object's jobs are idle": ("delete_sim_object",),
        "After job registration": (
            "get_all_jobs_vector",
            "get_job",
            "set_job_cycle",
            "set_job_onoff",
            "instrument_job_before",
            "instrument_job_after",
        ),
        "After installing instrumentation": ("instrument_job_remove",),
        "After both jobs are registered, before execution": ("add_depends_on_job",),
        "Inside a running job": ("get_curr_job",),
        "After job registration. If job_name is empty, call only from a running job.": (
            "get_job_cycle",
        ),
        # Executive_add_jobs_to_queue constructs thread records. create_threads
        # starts the OS threads and applies affinity and priority later.
        "After job registration creates the thread records": (
            "get_num_threads",
            "get_thread",
            "get_thread_amf_cycle_time",
        ),
        "After registration, before the next child dispatch": ("set_thread_enabled",),
        "After child registration, before shutdown": ("set_thread_async_wait",),
        "Input file before thread startup": (
            "set_thread_process_type",
            "set_thread_amf_cycle_time",
            "set_thread_priority",
            "set_thread_cpu_affinity",
        ),
        "Before job registration to affect child threads": ("set_rt_nap",),
        "After thread startup": ("get_process_id", "get_pthread_id"),
        "Executive construction": ("init_signal_handlers",),
        "Input file for signal configuration": (
            "set_enable_freeze",
            "set_attach_debugger",
            "set_debugger_command",
            "set_stack_trace",
            "set_trap_sigbus",
            "set_trap_sigfpe",
            "set_trap_sigsegv",
            "set_trap_sigabrt",
            "set_trap_sigchld",
        ),
        "Initialization phase 65534 by default": ("write_s_run_summary",),
        "Initialization phase 65535 by default": (
            "check_all_jobs_handled",
            "check_all_job_cycle_times",
            "write_s_job_execution",
        ),
    },
    "Trick::MemoryManager::": {
        _INPUT_OR_JOB: (
            "declare_var",
            "mm_strdup",
            "var_exists",
            "is_alloced",
            "is_hexfloat_checkpoint",
            "sizeof_type",
            "make_decl_string",
            "emitMessage",
            "emitError",
            "emitWarning",
        ),
        "Before the operations to trace": ("set_debug_level",),
        "Before looking up types from the library": ("add_shared_library_symbols",),
        "After loading type definitions": (
            "get_enumerated",
            "io_src_sizeof_user_type",
        ),
        "After storage exists, before lookup or restore": ("declare_extern_var",),
        "While the allocation is unnamed": ("set_name_at",),
        "While the allocation is registered": (
            "get_size",
            "get_truncated_size",
            "get_alloc_info_of",
            "get_alloc_info_at",
            "get_attributes_for_address",
            "ref_attributes",
            "ref_name_from_address",
            "write_JSON_alloc_info",
        ),
        "While the allocation map is stable": ("write_JSON_alloc_list",),
        "While the reference is valid": ("ref_allocate", "ref_assignment"),
        "After the last use of the old address": ("resize_array",),
        "Before reusing the allocation": ("clear_var",),
        "After the last use of the allocation": ("delete_var",),
        "Before the owner moves or frees the storage": ("delete_extern_var",),
        # MemoryManager_restore resets local storage only for init_from_checkpoint.
        # Reduced checkpoints can also clear existing values during a read.
        "Before restoring saved values": ("clear_all_vars",),
        "After the last use of local allocations, before restore": ("reset_memory",),
        "During restore, replacing local allocations": ("init_from_checkpoint",),
        "Before using the restored values": (
            "read_checkpoint",
            "read_checkpoint_from_string",
        ),
        "Before a checkpoint read": ("set_restore_stls_default",),
        "After a checkpoint read": ("get_checkpoint_restore_state",),
        "Before reading or writing a checkpoint": (
            "get_CheckPointAgent",
            "set_CheckPointAgent",
            "reset_CheckPointAgent",
        ),
        "Before a checkpoint write": (
            "set_expanded_arrays",
            "set_reduced_checkpoint",
            "set_hexfloat_checkpoint",
            "set_hexfloat_decimal_comment_checkpoint",
        ),
        "While the saved state is stable": ("write_checkpoint", "write_var"),
        "After a write, before the next checkpoint": ("get_checkpoint_write_state",),
    },
    "Trick::DataRecordGroup::": {
        "After group construction": ("get_group_name",),
        # Registration queues the jobs. Group init resolves names, sizes the
        # buffers, writes headers and computes the initial sampling schedule.
        "Before group registration": ("set_job_class", "set_phase", "set_thread"),
        "Before group initialization": (
            "add_variable",
            "remove_variable",
            "remove_all_variables",
            "set_cycle",
            "add_cycle",
            "set_max_buffer_size",
            "set_single_prec_only",
        ),
        "After the watched variable exists, before sampling": ("add_change_variable",),
        "Before sampling starts": ("set_freq", "set_buffer_type"),
        "Before the next sample": ("enable", "disable"),
        "Before the next write": ("set_max_file_size",),
        "After group initialization": ("data_record", "write_data"),
    },
    "Trick::DataRecordDispatcher::": {
        "Before opening log files": ("remove_files",),
        "During a restore at startup, only if all registered groups need initialization": (
            "init_groups",
        ),
        "Input file before initialization jobs": ("add_group",),
        "Before dispatcher initialization": ("set_verif_onoff", "set_warning_level"),
        "After group registration": (
            "get_group",
            "get_groups_size",
            "enable",
            "disable",
            "set_group_max_file_size",
            "set_max_file_size",
        ),
        "After registration, while group jobs are idle": (
            "remove_group",
            "remove_all_groups",
        ),
        "After group initialization": ("record_now_group",),
    },
    "Trick::CheckPointRestart::": {
        "Input file before initialization phase 1": ("set_pre_init_checkpoint",),
        "Input file before initialization phase 65535": ("set_post_init_checkpoint",),
        "Before shutdown phase 0": ("set_end_checkpoint",),
        "At startup, after setting the software frame and before enabling safestore": (
            "set_safestore_time",
        ),
        "After setting the safestore period": ("set_safestore_enabled",),
        "Before a checkpoint write": ("set_cpu_num",),
        "In input.py or during Run or Freeze mode, outside checkpoint hooks": (
            "checkpoint",
        ),
        "During or after a checkpoint save": ("get_output_file",),
        # load_checkpoint only stores a request. The probe calls the load job
        # explicitly during input; the default scheduler runs it at phase 0.
        "In input.py or during Run or Freeze mode to queue a restore": (
            "load_checkpoint",
        ),
        "While a load request is pending": ("get_load_file",),
        "After load_checkpoint, in input.py, during Freeze mode, or in an end_of_frame job": (
            "load_checkpoint_job",
        ),
    },
    # Only standalone helpers have their own pages. Other C and Python forms
    # share the call site of the canonical operation above.
    "": {
        _TERMINATE: ("exec_terminate", "exec_terminate_with_return"),
        "After Executive construction": ("exec_get_exec_cpp",),
        "While the reference path is valid": ("follow_address_path",),
        "After the last use of the reference": ("ref_free",),
        "Not applicable: unimplemented C stub": ("io_get_fixed_truncated_size",),
        "While the allocation is registered": ("get_address",),
        _INPUT_OR_JOB: (
            "get_checkpoint_pre_init",
            "get_checkpoint_post_init",
            "get_checkpoint_end",
        ),
    },
}


def _phase_map(groups):
    by_name = {}
    for prefix, phases in groups.items():
        for phase, names in phases.items():
            for name in names:
                qualified = prefix + name
                if qualified in by_name:
                    raise ValueError(f"Duplicate call phase for {qualified}")
                by_name[qualified] = phase
    return by_name


_BY_NAME = _phase_map(_GROUPS)


def annotate(pages):
    """Add timing to reviewed public operation pages after binding resolution."""
    for page in pages.values():
        if (
            page.get("kind") == "Function"
            and page.get("service") in _SERVICES
            and page.get("status") not in {"internal", "deprecated"}
            and page["name"] in _BY_NAME
        ):
            page.setdefault("call_phase", _BY_NAME[page["name"]])
