"""Compare the reference with simulation services in a minimal Trick run."""

import json
import math
import os
import runpy
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from recording_probe import check_logs


def client_names(path):
    """Inspect the checkout's external client, not the embedded trick package."""
    client = runpy.run_path(str(path))
    return {
        "trick.variable_server": client.keys(),
        **{
            f"trick.variable_server.{name}": dir(cls)
            for name, cls in client.items()
            if isinstance(cls, type) and cls.__module__ == client["__name__"]
        },
    }


def observe(root: Path):
    """Build from this checkout only. Never fall back to a different trick-CP."""
    if not (root / "bin/trick-ICG").is_file():
        raise SystemExit(
            "Build Trick first: run ./configure and make no_dp at the root"
        )
    env = dict(
        os.environ, TRICK_HOME=str(root), PATH=f"{root}/bin:{os.environ['PATH']}"
    )
    with TemporaryDirectory(prefix="SIM_reference_") as directory:
        sim = Path(directory)
        shutil.copy(root / "reference/probe/S_define", sim)
        (sim / "RUN_probe").mkdir()
        shutil.copy(root / "reference/probe/input.py", sim / "RUN_probe")
        try:
            subprocess.run([root / "bin/trick-CP"], cwd=sim, env=env, check=True)
        except subprocess.CalledProcessError:
            for log in ("MAKE_out", "MAKE_err"):
                path = sim / "build" / log
                if path.exists():
                    print(path.read_text(errors="replace"))
            raise
        (exe,) = sim.glob("S_main*.exe")

        def run(script):
            subprocess.run([exe, script], cwd=sim, env=env, check=True, timeout=30)
            # Consume each report exactly once, so a failed restart cannot
            # accidentally pass by reusing the uninterrupted run's result.
            report = sim / "motion.txt"
            motion = check_motion(report.read_text())
            report.unlink()
            return motion

        original = run("RUN_probe/input.py")
        observed = json.loads((sim / "observed.json").read_text(encoding="utf-8"))
        observed["motion"] = original
        hdf5 = "DRHDF5" in observed["trick"]
        resumed = sim / "RUN_resumed"
        resumed.mkdir()
        shutil.copy(root / "reference/probe/restart.py", sim)
        final = run("restart.py")
        # Read both after restart to check the original logs were preserved.
        observed["logs"] = check_logs(sim / "RUN_probe", hdf5=hdf5)
        logs = check_logs(resumed, hdf5=hdf5, resumed=True)
        observed["restart"] = check_restart(sim, original, final, logs)
        return observed


def check_restart(sim, original, final, logs):
    restored = json.loads((sim / "restored.json").read_text(encoding="utf-8"))
    if restored != {
        "time": 0.125,
        "position": 0.015625,
        "velocity": 0.25,
        "passes": 4,
        "cycles": 1,
    }:
        raise ValueError(f"Unexpected state after loading the checkpoint: {restored}")
    if original != final:
        raise ValueError(f"Restart diverged: {original} vs {final}")
    hooks = (sim / "hooks.txt").read_text().splitlines()
    if hooks != [
        "checkpoint 1",
        "post_checkpoint 1",
        "preload_checkpoint 0",
        "restart 1",
        "checkpoint 1",
        "post_checkpoint 1",
    ]:
        raise ValueError(f"Unexpected checkpoint hook order or cycle: {hooks}")
    selected = (sim / "RUN_resumed/motion_only").read_text()
    required = ("motion.position =", "motion.velocity =", "clear_all_vars();")
    if (
        not all(key in selected for key in required)
        or "trick_sys.sched.time_tics =" in selected
    ):
        raise ValueError("Unexpected selection in motion_only")
    return {"restored": restored, "final": final, "hooks": hooks, "logs": logs}


def check_motion(report):
    """From rest at the origin with a = 2 m/s², x(t) = ½at² and v(t) = at."""
    position, velocity, passes, cycles = report.split()
    if not (
        math.isclose(float(position), 0.0625)
        and math.isclose(float(velocity), 0.5)
        and int(passes) == 8
        and int(cycles) == 2
    ):
        raise ValueError(
            f"Unexpected RK4 position, velocity, passes, or cycles: {report}"
        )
    return {
        "position": float(position),
        "velocity": float(velocity),
        "passes": int(passes),
        "cycles": int(cycles),
    }


def compare(entries, observed):
    """Presence is not a support designation, nor a test of call semantics."""
    expected = set()
    for entry in entries:
        if entry["interface"] != "Python":
            continue
        name = entry["name"]
        if name.startswith(("trick.Executive.", "trick.exec_")) or name in {
            "trick.stop",
            "trick.run",
            "trick.freeze",
        }:
            expected.add(name)
        for alias in entry.get("aliases", []):
            if alias.startswith("trick_sys.sched."):
                expected.add(alias)
                if name.startswith("trick.Scheduler."):
                    expected.add(name.replace("trick.Scheduler.", "trick.Executive."))
    return _compare(expected, observed, "trick.Executive", "trick_sys.sched", "exec_")


def compare_memory(entries, observed):
    expected = set()
    for entry in entries:
        if entry["interface"] != "Python":
            continue
        name = entry["name"]
        if name.startswith("trick.MemoryManager.") or (
            entry["kind"] == "function"
            and entry["source"] == "include/trick/memorymanager_c_intf.h"
        ):
            expected.add(name)
        for alias in entry.get("aliases", []):
            if alias.startswith("trick_mm.mm."):
                expected.update((name, alias))
    return _compare(expected, observed, "trick.MemoryManager", "trick_mm.mm", "TMM_")


def _compare(expected, observed, class_name, instance, function_prefix):
    actual = {
        f"{prefix}.{member}"
        for prefix in (class_name, instance, "trick")
        for member in observed[prefix]
        if member not in {"this", "thisown"}
        and (
            prefix != "trick"
            or member.startswith(function_prefix)
            or f"trick.{member}" in expected
        )
    }
    return {
        "python": observed["python"],
        "observed": sorted(expected & actual),
        "missing": sorted(expected - actual),
        "additional_members": sorted(actual - expected),
    }


def compare_service(entries, pages, observed, category, *, instance=None):
    """Check every indexed Python spelling, not inherited or SWIG-only helpers."""
    expected = {
        row["name"]
        for row in entries
        if row["interface"] == "Python"
        and pages.get(row.get("page"), {}).get("category") == category
    }
    if instance:
        expected.update(
            alias
            for row in entries
            if row["interface"] == "Python"
            for alias in row.get("aliases", [])
            if alias.rpartition(".")[0] == instance
        )
    missing = []
    for name in sorted(expected):
        owner, _, member = name.rpartition(".")
        if member not in observed.get(owner, []):
            missing.append(name)
    return {
        "python": observed["python"],
        "observed": sorted(expected.difference(missing)),
        "missing": missing,
    }
