"""Resume the reference simulation from its first completed RK4 interval."""

import json
from pathlib import Path

import trick

snapshot = "RUN_probe/chkpnt_0.125000"
trick.load_checkpoint(snapshot, "RUN_resumed")
if trick.checkpoint_get_load_file() != snapshot or trick.exec_get_sim_time() != 0:
    raise RuntimeError("Expected a pending checkpoint request at startup")
trick.load_checkpoint_job()
if (
    trick.checkpoint_get_load_file()
    or not globals()["trick_mm"].mm.get_checkpoint_restore_state()
):
    raise RuntimeError("Failed to restore the scheduled checkpoint")

# Read the actual restored model, before any further integration.
motion = globals()["motion"]
restored = {
    "time": float(trick.exec_get_sim_time()),
    "position": float(motion.position),
    "velocity": float(motion.velocity),
    "passes": int(motion.passes),
    "cycles": int(motion.cycles),
}
Path("restored.json").write_text(json.dumps(restored), encoding="utf-8")

# A selective write still invokes the save hooks. Do not load it as a full restart.
trick.checkpoint_objects("motion_only", "motion")
if not globals()["trick_mm"].mm.get_checkpoint_write_state():
    raise RuntimeError("Failed to write motion_only")
trick.stop(0.25)
