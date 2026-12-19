"""Run inside Trick's input processor, not a standalone Python interpreter."""

import json
import math
import sys
from pathlib import Path

import trick

scheduler = globals()["trick_sys"].sched
memory = globals()["trick_mm"].mm
loop = globals()["motion_loop"]
dispatcher = globals()["trick_data_record"].drd
server = globals()["trick_vs"].vs


def public_names(obj):
    return sorted(name for name in dir(obj) if not name.startswith("_"))


# Check configuration through both interfaces without accepting clients.
if (
    server.get_enabled()
    or trick.var_get_allow_connections()
    or trick.var_get_ip_check_bypass()
):
    raise RuntimeError("Expected the Variable Server to start with client access off")
trick.var_server_set_user_tag("motion")
if server.get_listen_thread().get_user_tag() != "motion":
    raise RuntimeError("The default listener did not receive the simulation tag")

# Unlike a session subscription, a named assignment works during input.
if not memory.var_exists("motion") or memory.var_exists("motion.position"):
    raise RuntimeError("Expected a registered object, not a separate field allocation")
if trick.var_set("motion.position", 125.0, "cm") or not math.isclose(
    trick.var_get("motion.position"), 1.25
):
    raise RuntimeError("Expected a local read of 1.25 m after assigning 125 cm")
if trick.var_set("motion.position", 0.0) or trick.var_get("motion.position") != 0:
    raise RuntimeError("Could not restore the initial position")


# Check both directions across the two Python spellings, without invoking
# arbitrary methods (some control threads, signal handling, or shutdown).
scheduler.set_software_frame(0.125)
if not math.isclose(trick.exec_get_software_frame(), 0.125):
    raise RuntimeError("The C wrapper did not see the Executive's software frame")
trick.exec_set_software_frame(0.25)
if not math.isclose(scheduler.get_software_frame(), 0.25):
    raise RuntimeError("The Executive did not see the C wrapper's software frame")

name = "reference_samples"
samples = trick.TMM_declare_var_s("double reference_samples[3]")
if samples is None or not memory.var_exists(name) or memory.get_size(samples) != 3:
    raise RuntimeError("The Memory Manager did not see the named allocation")
samples = trick.TMM_resize_array_1d_n(name, 5)
if samples is None or memory.get_size(samples) != 5:
    raise RuntimeError("Resizing did not produce five elements")
trick.TMM_clear_var_n(name)
if not memory.var_exists(name):
    raise RuntimeError("Clearing an allocation removed it")
memory.delete_var(name)
if trick.TMM_var_exists(name):
    raise RuntimeError("The C wrapper still sees a deleted allocation")

loop.getIntegrator(trick.Runge_Kutta_4, 2)
selected = int(trick.get_integ_type())
if selected != int(trick.Runge_Kutta_4):
    raise RuntimeError(f"Expected RK4, got integrator type {selected}")

# Bracket an increasing zero at t = 0.125 and back up from t = 0.25.
event = trick.REGULA_FALSI()
event.mode = trick.Increasing
event.error_tol = 1e-10
trick.reset_regula_falsi(0.0, event)
event.error = -1.0
if not math.isclose(trick.regula_falsi(0.0, event), trick.BIG_TGO):
    raise RuntimeError("An unbracketed event should return BIG_TGO")
event.error = 1.0
if not math.isclose(trick.regula_falsi(0.25, event), -0.125):
    raise RuntimeError("Unexpected regula falsi crossing time")
event.error = 0.0
if not math.isclose(trick.regula_falsi(0.125, event), 0.0):
    raise RuntimeError("Regula falsi did not report the root")

formats = [trick.DRAscii, trick.DRBinary]
if hasattr(trick, "DRHDF5"):
    formats.append(trick.DRHDF5)
for writer in formats:
    group = writer(writer.__name__)
    group.set_cycle(0.125)
    group.set_freq(trick.DR_Always)
    group.add_variable("motion.position")
    group.add_variable("motion.velocity")
    if trick.add_data_record_group(group, trick.DR_No_Buffer) != 0:
        raise RuntimeError(f"Could not register {writer.__name__}")
    group.thisown = False
    if dispatcher.get_group(writer.__name__) is None:
        raise RuntimeError(f"Missing recording group {writer.__name__}")

# Watch velocity at twice the integration rate. Only completed steps change it.
changes = trick.DRAscii("Changes")
changes.set_cycle(0.0625)
changes.set_freq(trick.DR_Changes_Step)
changes.add_variable("motion.position", "x")
changes.add_variable("motion.velocity", "v")
changes.add_change_variable("motion.velocity")
if trick.add_data_record_group(changes, trick.DR_Ring_Buffer) != 0:
    raise RuntimeError("Could not register change-based recording")
changes.thisown = False

observed = {
    "python": sys.version.split()[0],
    # A path with no dot has an empty owner in verify.compare_service.
    "": sorted(name for name in globals() if name.startswith("trick_")),
    "trick_data_record": public_names(globals()["trick_data_record"]),
    "trick_cpr": public_names(globals()["trick_cpr"]),
    "trick_vs": public_names(globals()["trick_vs"]),
    "trick_vs.vs": public_names(server),
    "trick": public_names(trick),
    "trick.Executive": public_names(trick.Executive),
    "trick_sys.sched": public_names(scheduler),
    "trick.MemoryManager": public_names(trick.MemoryManager),
    "trick_mm.mm": public_names(memory),
    "trick.Integrator": public_names(trick.Integrator),
    "trick.IntegLoopSimObject": public_names(loop),
    "trick.IntegLoopScheduler": public_names(loop.integ_sched),
    "trick.MultiDtIntegLoopSimObject": public_names(trick.MultiDtIntegLoopSimObject),
    "trick.MultiDtIntegLoopScheduler": public_names(trick.MultiDtIntegLoopScheduler),
    "trick.IntegrationManager": public_names(trick.IntegrationManager),
    "trick.REGULA_FALSI": public_names(trick.REGULA_FALSI),
    "trick_data_record.drd": public_names(dispatcher),
    "trick_cpr.cpr": public_names(globals()["trick_cpr"].cpr),
    "trick.CheckPointRestart": public_names(trick.CheckPointRestart),
    "trick.CheckPointAgent": public_names(trick.CheckPointAgent),
    "trick.VarNameElement": public_names(trick.VarNameElement),
}
for cls in (
    *formats,
    trick.DataRecordGroup,
    trick.FrameDataRecordGroup,
    trick.DataRecordDispatcher,
    trick.DataRecordBuffer,
    trick.LoggingCycle,
    trick.DRDWriterThread,
    trick.DRDMutexes,
    trick.VariableServer,
    trick.VariableServerListenThread,
    trick.VariableServerSession,
    trick.VariableServerSessionThread,
    trick.VariableReference,
):
    observed[f"trick.{cls.__name__}"] = public_names(cls)
for cls in observed["trick"]:
    if cls.endswith("_Integrator"):
        observed[f"trick.{cls}"] = public_names(getattr(trick, cls))
Path("observed.json").write_text(json.dumps(observed), encoding="utf-8")
trick.checkpoint(0.125)
trick.stop(0.25)
