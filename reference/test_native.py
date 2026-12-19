import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import patch

import native
from native import inventory, wrappers


class ClangDiscoveryTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_config_precedence(self):
        home = self.root / "llvm"
        (home / "bin").mkdir(parents=True)
        for path in (
            self.root / "llvm-config-9",
            self.root / "llvm-config-19",
            home / "bin/llvm-config",
        ):
            path.touch(mode=0o755)
        with patch.dict(os.environ, PATH=str(self.root), LLVM_HOME=""):
            self.assertEqual(native._llvm_config(), self.root / "llvm-config-19")
            (self.root / "llvm-config").touch(mode=0o755)
            self.assertEqual(native._llvm_config(), self.root / "llvm-config")
            os.environ["LLVM_HOME"] = str(home)
            self.assertEqual(native._llvm_config(), home / "bin/llvm-config")
            os.environ["LLVM_HOME"] = str(self.root / "missing")
            with self.assertRaisesRegex(RuntimeError, "llvm-config.*LLVM_HOME"):
                native._llvm_config()

    def test_binding_precedence(self):
        lib = self.root / "lib"
        current = f"python{sys.version_info.major}.{sys.version_info.minor}"
        system = self.root / "system/dist-packages"
        # Prepend the fake package, keeping the stdlib for lazy imports in
        # pathlib (notably glob on Python 3.15).
        paths = [str(system), *sys.path]
        for packages in (
            system,
            lib / "python3.9/site-packages",
            lib / "python3.10/site-packages",
            lib / "python3.99/site-packages",
            lib / "python3/dist-packages",
            lib / current / "site-packages",
        ):
            package = packages / "clang"
            package.mkdir(parents=True)
            (package / "__init__.py").touch()
            module = package / "cindex.py"
            module.touch()
            with (
                self.subTest(packages=packages),
                patch.dict(sys.modules),
                patch.object(sys, "path", paths.copy()),
            ):
                sys.modules.pop("clang", None)
                sys.modules.pop("clang.cindex", None)
                self.assertEqual(Path(native._bindings(lib).__file__), module)
                self.assertEqual(sys.path, paths)

    def test_preimported_clang_package(self):
        parent = ModuleType("clang")
        parent.__path__ = [str(self.root / "unrelated/clang")]
        package = self.root / "python3/dist-packages/clang"
        package.mkdir(parents=True)
        module = package / "cindex.py"
        module.touch()
        with patch.dict(sys.modules, clang=parent):
            sys.modules.pop("clang.cindex", None)
            self.assertEqual(Path(native._bindings(self.root).__file__), module)
            self.assertEqual(parent.__path__, [str(self.root / "unrelated/clang")])

    def test_missing_bindings_explain_distro_venvs(self):
        with (
            patch.dict(sys.modules, clang=None),
            self.assertRaisesRegex(
                RuntimeError, "clang.cindex.*--system-site-packages"
            ),
        ):
            native._bindings(self.root)


class NativeInventoryTest(unittest.TestCase):
    def test_maintenance_notes_are_not_descriptions(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            trick = root / "include/trick"
            trick.mkdir(parents=True)
            (trick / "example.h").write_text(
                """/* PURPOSE: (An example. TODO: update this header.) */
/** FIXME: Move this. */
int example(void);
/** Returns the period. TODO: check units. */
double period(void);
/** OBSOLETE? Check users. */
int old_value;
"""
            )
            rows = {r["name"]: r for r in inventory(root)}
        self.assertEqual(rows["trick/example.h"]["summary"], "An example.")
        self.assertNotIn("summary", rows["example"])
        self.assertEqual(rows["period"]["summary"], "Returns the period.")
        self.assertNotIn("summary", rows["old_value"])

    def test_public_declarations(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            trick = root / "include/trick"
            trick.mkdir(parents=True)
            (trick / "sample.h").write_text(
                """#ifndef SAMPLE_H
#define SAMPLE_H
int plain(void);
#ifdef __cplusplus
namespace N {
class Example {
    int hidden;
    class Private { public: int nested; };
public:
    /** Cycle time.\\n */
    double cycle; /**< trick_units(s) */
    void set(int value);
    void set(double value = 1.0) { int local; }
    enum class State { Ready };
    void defined_elsewhere();
protected:
    void reset();
};
inline void Example::defined_elsewhere() {}
}
#else
int only_c(void);
#endif
#endif
"""
            )
            rows = list(inventory(root))
        by_name = {row["name"]: row for row in rows}
        self.assertEqual(by_name["plain"]["interface"], "C")
        self.assertEqual(by_name["only_c"]["line"], 22)
        self.assertNotIn("summary", by_name["plain"])
        self.assertNotIn("status", by_name["plain"])
        self.assertEqual(by_name["N::Example::cycle"]["summary"], "Cycle time.")
        self.assertEqual(by_name["N::Example::State::Ready"]["kind"], "enumerator")
        self.assertIn("N::Example::defined_elsewhere", by_name)
        self.assertNotIn("defined_elsewhere", by_name)
        self.assertEqual(
            [r["signature"] for r in rows if r["name"] == "N::Example::set"],
            ["void set(int value)", "void set(double value = 1.0)"],
        )
        for name in ("SAMPLE_H", "hidden", "Private", "nested", "local", "reset"):
            self.assertFalse(any(n.split("::")[-1] == name for n in by_name))

    def test_trick_headers(self):
        root = Path(__file__).resolve().parents[1]
        rows = list(inventory(root))
        self.assertNotIn(str(root), repr(rows))
        for row in rows:
            self.assertNotIn(r"\n", row.get("summary", ""), row["name"])
        by_name = {r["name"]: r for r in rows}
        self.assertNotIn("sim_services/Executive/include/exec_proto.h", by_name)
        self.assertFalse(any("/compat/" in r["source"] for r in rows))
        self.assertIn("scheduler", by_name["trick/Executive.hh"]["summary"])
        getter = by_name["exec_get_sim_time"]
        self.assertEqual(getter["interface"], "C")
        self.assertEqual(getter["source"], "include/trick/exec_proto.h")
        line = (root / getter["source"]).read_text().splitlines()[getter["line"] - 1]
        self.assertIn(getter["signature"], line)
        self.assertEqual(by_name["checkpoint"]["interface"], "C")
        self.assertEqual(by_name["add_data_record_group"]["interface"], "C++")
        self.assertEqual(by_name["Trick::Executive::get_sim_time"]["kind"], "method")
        self.assertNotIn("Trick::Executive::software_frame", by_name)
        old = by_name["Trick::IntegLoopScheduler::first_step_deriv"]
        self.assertEqual(old["status"], "deprecated")
        self.assertEqual(by_name["TIME_OFFSET::day"]["interface"], "C/C++")
        self.assertEqual(by_name["MSG_NORMAL"]["kind"], "enumerator")
        self.assertIn("dimensions", by_name["REF2::num_index_left"]["summary"])
        for name in (
            "TRICK_NO_ERROR",
            "Trick::CommandLineArguments::create_path",
            "MonteCarloVariableSemiFixed",
        ):
            self.assertNotRegex(by_name[name]["summary"], r"TODO|FIXME")
        self.assertEqual(by_name["V_ADD"]["kind"], "macro")
        self.assertIn("sum of vectors", by_name["V_ADD"]["summary"])
        self.assertNotIn("VECTOR_MACROS_H", by_name)

    def test_only_link_documented_forwarding_calls(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            services = root / "trick_source/sim_services/Example"
            services.mkdir(parents=True)
            (services / "Example_c_intf.cpp").write_text(
                """
namespace Trick { struct Example { int get(); int set(); }; }
extern Trick::Example* obj;
/** @copydoc Trick::Example::get */
extern "C" int matching() { return obj->get(); }
/** @copydoc Trick::Example::get */
extern "C" int wrong_comment() { return obj->set(); }
/** @copybrief Trick::Example::get */
extern "C" int multiple() { obj->set(); return obj->get(); }
"""
            )
            self.assertEqual(wrappers(root), {"matching": "Trick::Example::get"})
