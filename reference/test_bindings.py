import unittest
from pathlib import Path

from bindings import inventory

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
        self.assertEqual(self.by_name["trick_sys"]["interface"], "S_define")
        self.assertEqual(self.by_name["TRICK_NO_EXECUTIVE"]["kind"], "switch")
        self.assertEqual(self.by_name["trick_frame_log"]["kind"], "object")
        self.assertEqual(self.by_name["trick_message.mcout"]["kind"], "member")
        self.assertIn(
            "trick_message.mcout.set_enabled",
            self.by_name["trick.MessageSubscriber.set_enabled"]["aliases"],
        )
        self.assertEqual(
            self.by_name["trick_jsonvs"]["requires"], "TRICK_JSON_VARIABLE_SERVER"
        )
        self.assertNotIn("trick.trick_sys", self.by_name)
