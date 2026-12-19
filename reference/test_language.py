"""Check extraction against the checked-in grammars and registration sites."""

import unittest
from pathlib import Path

import executive
import integration
from language import S_DEFINE, _directives, inventory

ROOT = Path(__file__).resolve().parents[1]


class LanguageInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(inventory(ROOT))

    def entries(self, interface, kind):
        return {
            row["name"]: row
            for row in self.rows
            if row["interface"] == interface and row["kind"] == kind
        }

    def test_reproducible_source_locations(self):
        self.assertEqual(self.rows, list(inventory(ROOT)))
        for row in self.rows:
            with self.subTest(row=row):
                path = ROOT / row["source"]
                self.assertEqual(path.relative_to(ROOT).as_posix(), row["source"])
                self.assertGreater(row["line"], 0)
                text = path.read_text("utf-8").splitlines()[row["line"] - 1]
                # Two Perl grammar rules use regexes rather than literal tokens.
                spelling = {
                    "%inline{": r"%\s*inline",
                    "@trick_link_dependency": "trick_li(?:nk|b)_dependency",
                }.get(row["name"], row["name"])
                self.assertIn(spelling, text)

    def test_scheduler_registrations_and_multiline_default_order(self):
        jobs = self.entries("S_define", "job class")
        self.assertIn("before input file", jobs["default_data"]["summary"])
        self.assertIn("flight software", jobs["scheduled"]["summary"])
        self.assertIn("integ_loop", jobs)
        self.assertIn("dynamic_event", jobs)
        self.assertIn("preload_checkpoint", jobs)
        self.assertIn("monte_slave_post", jobs)
        self.assertNotIn("summary", jobs["system_moding"])
        self.assertNotIn("my_job_class_1", jobs)

    def test_integration_summaries_follow_reviewed_job_pages(self):
        jobs = self.entries("S_define", "job class")
        for name, doc in integration.SERVICE.read("jobs.json").items():
            self.assertEqual(jobs[name]["summary"], doc["summary"])
        self.assertIn("before post_integration", jobs["dynamic_event"]["summary"])

    def test_special_jobs_have_pages_but_no_schedule(self):
        rows = [row.copy() for row in self.rows if row["kind"] == "job class"]
        pages = {"executive": {}}
        executive._jobs(rows, pages)
        for name in ("instrumentation", "malfunction"):
            (row,) = [row for row in rows if row["name"] == name]
            self.assertTrue(row["source"].endswith("Executive_add_jobs_to_queue.cpp"))
            self.assertIn(row["page"], pages["executive"]["jobs"]["Special jobs"])
            page = pages[row["page"]]
            self.assertEqual(page["name"], name)
            self.assertFalse(page["cycle"])
            self.assertIsNone(page["order"])
            self.assertNotIn("Scheduling rules", page["sources"])

    def test_s_define(self):
        directives = self.entries("S_define", "directive")
        self.assertIn("IntegLoop", directives["integrate"]["aliases"])
        for name in (
            "#include",
            "##include",
            "%header{",
            "%inline{",
            "%{",
            "job_class_order",
            "collect",
            "vcollect",
            "create_connections",
        ):
            self.assertIn(name, directives)
        self.assertIn("NUM_COLLECT", directives["collect"]["summary"])
        self.assertIn("push_back", directives["vcollect"]["summary"])
        self.assertIn("<container>", directives["vcollect"]["signature"])
        syntax = self.entries("S_define", "syntax")
        self.assertIn("{job_tag}", syntax["P<#>"]["signature"])

    def test_grammar_after_an_example(self):
        example = '```cpp\n#include "example.hh"\n```\n'
        manual = (ROOT / S_DEFINE).read_text("utf-8")
        rows = list(_directives(example + manual, ""))
        includes = [row for row in rows if row["name"] == "#include"]
        self.assertEqual(len(includes), 1)
        line = (example + manual).splitlines()[includes[0]["line"] - 1]
        self.assertIn("default_trick_sys.sm", line)
        with self.assertRaisesRegex(ValueError, "S_define grammar"):
            list(_directives(example, ""))

    def test_model_annotations(self):
        annotations = self.entries("Model", "annotation")
        self.assertIn("Nocomment", annotations["ICG"]["signature"])
        self.assertIn("dependencies_only", annotations["@trick_parse"]["signature"])
        self.assertIn("ICG_IGNORE_TYPES", annotations["ICG IGNORE TYPES"]["aliases"])
        self.assertIn("cio", annotations["trick_chkpnt_io"]["aliases"])
        self.assertIn("io", annotations["trick_io"]["aliases"])
        self.assertIn("trick_units", annotations)
        self.assertIn("@trick_link_dependency", annotations)
        self.assertIn("*oi", annotations)
        marker = annotations["--"]
        self.assertEqual(marker["signature"], "trick_units(--)")
        self.assertIn("Unitless", marker["summary"])
        text = (ROOT / marker["source"]).read_text("utf-8").splitlines()
        self.assertIn('units.compare("--")', text[marker["line"] - 1])

    def test_build_tools(self):
        tools = self.entries("Build", "tool")
        for name, detail in {
            "trick-CP": "S_define",
            "trick-gte": "defaults",
            "trick-config": "--cxxflags",
            "trick-ICG": "S_source.hh",
        }.items():
            with self.subTest(name=name):
                self.assertTrue(tools[name]["signature"].startswith(name + " "))
                self.assertIn(detail, tools[name]["summary"])

    def test_build_variables_and_cli(self):
        env = self.entries("Build", "environment variable")
        make = self.entries("Build", "make variable")
        for name in ("TRICK_CXXFLAGS", "TRICK_EXCLUDE", "TRICK_USER_LINK_LIBS"):
            self.assertIn(name, env)
            self.assertIn(name, make)
        self.assertEqual(env["TRICK_CPPC"]["status"], "deprecated")
        self.assertNotIn("status", env["TRICK_CXX"])
        self.assertIn("TRICKIFY_CXX_FLAGS", make)
        options = self.entries("Build", "option")
        self.assertEqual(options["--directory"]["aliases"], ["-C"])
        self.assertIn("FILE_NAME", options["--outfile"]["signature"])
        self.assertIn("0-3", options["--verbose"]["summary"])
        for flag in ("--directory", "-b"):
            self.assertIn("Do not combine", options[flag]["summary"])
        for name, flag in (("TRICK_SIM_DIR", "-C"), ("TRICK_BUILD_DIR", "-b")):
            for variables in (env, make):
                self.assertIn(f"trick-CP {flag}", variables[name]["summary"])
        self.assertIn("-d", options)
