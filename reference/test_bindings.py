import ast
import unittest
from pathlib import Path

from bindings import _instance_aliases, _python, inventory

ROOT = Path(__file__).resolve().parents[1]


class BindingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(inventory(ROOT))
        cls.by_name = {row["name"]: row for row in cls.rows}

    def test_source_locations(self):
        sources = {}
        for row in self.rows:
            source = row["source"]
            if source not in sources:
                path = ROOT / source
                self.assertTrue(path.resolve().is_relative_to(ROOT))
                sources[source] = path.read_text(encoding="utf-8").splitlines()
            self.assertIn(row["interface"], ("Python", "S_define"))
            self.assertTrue(1 <= row["line"] <= len(sources[source]), row)

        function = self.by_name["trick.exec_set_terminate_time"]
        self.assertEqual(function["kind"], "function")
        self.assertIn(
            "exec_set_terminate_time", sources[function["source"]][function["line"] - 1]
        )

    def test_proxy_not_all_cpp_declarations(self):
        self.assertEqual(self.by_name["trick.DRBinary"]["kind"], "class")
        self.assertEqual(self.by_name["trick.DRHDF5"]["requires"], "HDF5")
        self.assertEqual(self.by_name["trick.DR_Always"]["kind"], "constant")
        self.assertEqual(self.by_name["trick.JobData.cycle"]["kind"], "member")
        self.assertIn("trick.Executive.set_terminate_time", self.by_name)
        self.assertNotIn("trick.Executive.reset_job_cycle_times", self.by_name)
        self.assertNotIn("trick.Executive.thisown", self.by_name)
        self.assertNotIn("trick.SwigPyIterator", self.by_name)

    def test_helper_modules_shadow_sim_services_classes(self):
        for helper in ("swig_double", "swig_int", "swig_ref"):
            with self.subTest(helper=helper):
                module = f"trick.{helper}"
                cls = f"{module}.{helper}"
                expected = {cls: "class"}
                if helper != "swig_ref":
                    expected[f"{cls}.units"] = "member"
                rows = [
                    row
                    for row in self.rows
                    if row["name"] == module or row["name"].startswith(module + ".")
                ]
                self.assertEqual({r["name"]: r["kind"] for r in rows}, expected)
                for row in rows:
                    self.assertEqual(row["status"], "internal")
                    self.assertEqual(
                        row["source"], f"trick_source/trick_swig/{helper}.i"
                    )
                self.assertEqual(self.by_name[cls]["signature"], f"{cls}()")

    def test_installed_hooks_and_package_setup_are_internal(self):
        for name in (
            "VarWriteStdio",
            "VarWriteStdio.write",
            "VarWriteStdio.flush",
            "new_cvar_list",
            "combine_cvars",
            "noswig_excepthook",
        ):
            self.assertEqual(self.by_name[f"trick.{name}"]["status"], "internal")
        for name in ("set_default_excepthook", "var_get", "attach_units"):
            self.assertNotEqual(self.by_name[f"trick.{name}"].get("status"), "internal")

    def test_nested_and_guarded_definitions_keep_their_scope(self):
        tree = ast.parse("""
if enabled:
    run = trick.start
else:
    class Outer:
        class Inner:
            def call(self):
                def local(): pass
        if another_guard:
            def first(self): pass
        else:
            def second(self): pass
""")
        rows = {r["name"] for r in _python(tree, "trick", source="example.py")}
        self.assertEqual(
            rows,
            {
                "trick.run",
                "trick.Outer",
                "trick.Outer.Inner",
                "trick.Outer.Inner.call",
                "trick.Outer.first",
                "trick.Outer.second",
            },
        )
        aliases = _instance_aliases(tree, {"Outer": ["obj"]})
        self.assertEqual(aliases["Outer", "second"], ["obj.second"])
        self.assertNotIn(("Outer", "call"), aliases)

    def test_helpers_and_shortcuts(self):
        self.assertEqual(
            self.by_name["trick.stop"]["aliases"], ["trick_sys.sched.stop"]
        )
        self.assertEqual(
            self.by_name["trick.add_read"]["aliases"], ["trick.ippython_add_read"]
        )
        self.assertEqual(
            self.by_name["trick.var_get"]["signature"], "trick.var_get(name)"
        )
        self.assertIn("trick.unit_test.TRICK_EXPECT_EQ", self.by_name)
        self.assertNotIn("trick.TRICK_EXPECT_EQ", self.by_name)
        client = self.by_name["trick.variable_server.VariableServer.get_value"]
        self.assertEqual(client["kind"], "method")
        self.assertIn("Get the value", client["summary"])
        self.assertNotIn("self", client["signature"])
        self.assertNotIn("trick.variable_server.candidate_matches", self.by_name)

    def test_default_objects_and_inherited_methods(self):
        self.assertEqual(self.by_name["TRICK_NO_EXECUTIVE"]["kind"], "switch")
        self.assertEqual(self.by_name["trick_frame_log"]["kind"], "object")
        self.assertEqual(self.by_name["trick_message.mcout"]["kind"], "member")
        self.assertIn(
            "trick_message.mcout.set_enabled",
            self.by_name["trick.MessageSubscriber.set_enabled"]["aliases"],
        )
        self.assertNotIn("trick.trick_sys", self.by_name)

    def test_input_globals_follow_default_service_guards(self):
        rows = {(r["interface"], r["name"]): r for r in self.rows}
        self.assertNotIn(("Python", "TRICK_NO_MESSAGE"), rows)
        for name, condition in {
            "trick_sys": "TRICK_NO_EXECUTIVE undefined",
            "trick_message": "TRICK_NO_MESSAGE undefined",
            "trick_message.mcout": "TRICK_NO_MESSAGE undefined",
            "trick_jsonvs": "TRICK_JSON_VARIABLE_SERVER",
            "trick_jsonvs.vs": "TRICK_JSON_VARIABLE_SERVER",
            "trick_vs.vs": "TRICK_NO_VARIABLE_SERVER undefined",
            "trick_vs.monte_monitor": (
                "TRICK_NO_VARIABLE_SERVER undefined and TRICK_NO_MONTE_CARLO "
                "undefined and TRICK_NO_EXECUTIVE undefined"
            ),
        }.items():
            with self.subTest(name=name):
                definition = rows["S_define", name]
                binding = rows["Python", name]
                self.assertEqual(binding["requires"], condition)
                for field in ("source", "line", "kind", "requires"):
                    self.assertEqual(binding[field], definition[field])
