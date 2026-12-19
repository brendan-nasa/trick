"""Read the three-double motion logs from the reference probe, not arbitrary TRK files."""

import csv
import math
import shutil
import struct
import subprocess
from pathlib import Path

COLUMNS = ("sys.exec.out.time", "motion.position", "motion.velocity")
UNITS = ("s", "m", "m/s")
TIMES = (0.0, 0.125, 0.25)


def _ascii(path, columns):
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.reader(stream)
        header = next(reader, [])
        if header != [
            f"{name} {{{unit}}}" for name, unit in zip(columns, UNITS, strict=True)
        ]:
            raise ValueError(f"Unexpected columns in {path.name}: {header}")
        return [tuple(map(float, row)) for row in reader]


def _binary(path):
    with path.open("rb") as stream:
        magic = stream.read(10)
        if magic not in (b"Trick-10-L", b"Trick-10-B"):
            raise ValueError(f"Unexpected TRK header: {magic!r}")
        order = "<" if magic.endswith(b"L") else ">"

        def integer():
            return struct.unpack(order + "i", stream.read(4))[0]

        if integer() != len(COLUMNS):
            raise ValueError("Expected three TRK columns")
        for column, unit in zip(COLUMNS, UNITS, strict=True):
            name = stream.read(integer()).decode("utf-8")
            units = stream.read(integer()).decode("utf-8")
            data_type, size = integer(), integer()
            if (name, units, data_type, size) != (column, unit, 11, 8):  # TRICK_DOUBLE
                raise ValueError(f"Expected TRK double column {column} ({unit})")
        return list(struct.iter_unpack(order + "ddd", stream.read()))


def _hdf5(path):
    # Ask HDF5 for binary values, not its rounded display representation.
    values = path.with_suffix(".bin")
    columns = []
    for name in COLUMNS:
        subprocess.run(
            ["h5dump", "-d", "/" + name, "-b", "LE", "-o", values, path],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        columns.append([
            value for (value,) in struct.iter_unpack("<d", values.read_bytes())
        ])
    return list(zip(*columns, strict=True))


def _check(label, rows, expected):
    if len(rows) != len(expected):
        noun = "row" if len(expected) == 1 else "rows"
        raise ValueError(f"{label}: expected {len(expected)} {noun}, got {len(rows)}")
    for i, (actual, target) in enumerate(zip(rows, expected, strict=True)):
        if len(actual) != len(target) or not all(
            math.isclose(a, b, abs_tol=1e-12)
            for a, b in zip(actual, target, strict=True)
        ):
            raise ValueError(f"{label} row {i}: expected {target}, got {actual}")


def expected_rows(*, resumed=False):
    """Analytic samples and step pairs for the two-state RK4 example."""
    times = TIMES[2:] if resumed else TIMES
    expected = [(t, t * t, 2 * t) for t in times]
    # The first enabled change check always records, even if the restored
    # model has not yet advanced. Restart resets the previous row to zero.
    pairs = []
    previous = (0.0, 0.0)
    if resumed:
        previous = (TIMES[1] ** 2, 2 * TIMES[1])
        pairs.extend([(0.1875, 0.0, 0.0), (0.1875, *previous)])
    for sample in expected:
        pairs.extend([(sample[0], *previous), sample])
        previous = sample[1:]
    return expected, pairs


def check_logs(run: Path, *, hdf5: bool, resumed=False):
    """The checkpoint follows the midpoint sample; restart resets change history."""
    expected, pairs = expected_rows(resumed=resumed)
    samples = _ascii(run / "log_DRAscii.csv", COLUMNS)
    _check("DRAscii", samples, expected)
    _check("DRBinary", _binary(run / "log_DRBinary.trk"), expected)
    checked = ["DRAscii", "DRBinary"]
    skipped = None
    if hdf5:
        path = run / "log_DRHDF5.h5"
        if not path.is_file() or not path.stat().st_size:
            raise ValueError("Expected a nonempty HDF5 log")
        if shutil.which("h5dump"):
            _check("DRHDF5", _hdf5(path), expected)
            checked.append("DRHDF5")
        else:
            skipped = "HDF5 file produced; h5dump unavailable for readback."
    else:
        skipped = "This build does not expose DRHDF5."

    steps = _ascii(run / "log_Changes.csv", (COLUMNS[0], "x", "v"))
    _check("DR_Changes_Step", steps, pairs)
    return {
        "formats": checked,
        "samples": samples,
        "steps": steps,
        "skipped": skipped,
    }
