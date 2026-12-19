import unittest
from itertools import chain

import bindings
import language
import native
from generate import ROOT, catalog, search_groups
from records import Record

METHOD: Record = {
    "interface": "C++",
    "kind": "method",
    "name": "Trick::Worker::run",
    "source": "include/trick/Worker.hh",
    "line": 1,
}
PROXY: Record = {**METHOD, "interface": "Python", "name": "trick.Worker.run"}


class PairingTest(unittest.TestCase):
    def test_build_variable_kinds_share_one_result(self):
        entries = catalog(language.inventory(ROOT), {})
        groups = search_groups(entries)
        for name in ("TRICK_CFLAGS", "TRICK_EXCLUDE", "TRICK_USER_LINK_LIBS"):
            (group,) = [g for g in groups if any(r["name"] == name for r in g)]
            self.assertEqual(
                {r["kind"] for r in group}, {"environment variable", "make variable"}
            )
            self.assertEqual(group, [r for r in entries if r["name"] == name])
        env, make = [r for r in entries if r["name"] == "TRICK_CFLAGS"]
        other: Record = {**make, "kind": "option"}
        different_case: Record = {**env, "name": env["name"].lower()}
        self.assertEqual(
            search_groups([env, make, other, different_case]),
            [[env, make], [other], [different_case]],
        )

    def test_header_proxies(self):
        entries = catalog(chain(native.inventory(ROOT), bindings.inventory(ROOT)), {})
        groups = {
            row["name"]: group
            for group in search_groups(entries)
            for row in group
            if row["interface"] == "Python"
        }
        for spelling, symbol in {
            "message_publish": "message_publish",
            "var_allow_connections": "var_allow_connections",
            "var_exists": "var_exists",
            "MSG_WARNING": "MSG_WARNING",
            "MonteSlave": "Trick::MonteSlave",
            "MonteSlave.id": "Trick::MonteSlave::id",
            "ENUM_LIST.type_name": "ENUM_LIST::type_name",
            "BC_INFO.addr": "BC_INFO::addr",
            "ATTRIBUTES.size": "ATTRIBUTES_tag::size",
            "MessageSubscriber.set_enabled": "Trick::MessageSubscriber::set_enabled",
        }.items():
            with self.subTest(spelling=spelling):
                declaration, proxy = groups["trick." + spelling]
                self.assertEqual(declaration["name"], symbol)
                self.assertEqual(proxy["source"], declaration["source"])
                self.assertEqual(proxy["line"], declaration["line"])
        subscriber = groups["trick.MessageSubscriber.set_enabled"][1]
        self.assertIn("trick_message.mcout.set_enabled", subscriber["aliases"])
        self.assertIn("disable", subscriber["summary"])
        self.assertIn("connection", groups["trick.tc_listen"][1]["summary"])
        for name in ("checkpoint", "load_checkpoint", "get_checkpoint_pre_init"):
            self.assertNotIn("summary", groups["trick." + name][-1])
        for name in ("add_read", "new_event"):
            group = groups["trick." + name]
            self.assertIn("ippython_" + name, {r["name"] for r in group})
        self.assertEqual(
            groups["trick.IntegLoopScheduler.first_step_deriv"][1]["status"],
            "deprecated",
        )

    def test_proxy_briefs_require_agreement(self):
        method: Record = {**METHOD, "summary": "Run now."}
        for variant, expected in (
            (None, None),
            ("Run later.", None),
            ("Run now.", "Run now."),
        ):
            overload: Record = {**METHOD, "line": 2}
            if variant is not None:
                overload["summary"] = variant
            ((_, binding),) = search_groups(catalog([method, overload, PROXY], {}))
            self.assertEqual(binding.get("summary"), expected)
        documented: Record = {**PROXY, "summary": "Python behavior."}
        ((_, binding),) = search_groups(catalog([method, documented], {}))
        self.assertEqual(binding["summary"], documented["summary"])

    def test_preserve_overloads_and_proxy_evidence(self):
        method: Record = {**METHOD, "line": 10, "signature": "void run()"}
        overload: Record = {**METHOD, "line": 15, "signature": "void run(int n)"}
        proxy: Record = {
            **PROXY,
            "line": 15,
            "signature": "trick.Worker.run(*args)",
            "aliases": ["worker.run"],
            "requires": "feature",
        }
        rows = catalog([proxy, method, overload], {})
        ((declaration, binding),) = search_groups(rows)
        self.assertEqual(declaration["overloads"], [method, overload])
        self.assertEqual(binding, {**proxy, "scope": "trick", "status": "unreviewed"})

    def test_lookalikes_stay_separate(self):
        lookalikes: list[Record] = [
            {**PROXY, "name": "trick.Other.run"},
            {**PROXY, "name": "trick.run", "kind": "function"},
            {**PROXY, "name": "trick.Worker.Run"},
            {**PROXY, "kind": "member"},
            {**PROXY, "source": "include/trick/Other.hh"},
            {**PROXY, "source": "share/trick/swig/shortcuts.py"},
            {**PROXY, "interface": "S_define"},
            {**PROXY, "page": "reviewed"},
            {**PROXY, "operation": "wrapper"},
        ]
        for other in lookalikes:
            with self.subTest(other=other):
                self.assertEqual(len(search_groups(catalog([METHOD, other], {}))), 2)
        # Both global Worker and Trick::Worker could produce that spelling.
        ambiguous: Record = {**METHOD, "name": "Worker::run", "line": 2}
        rows = catalog([METHOD, ambiguous, {**PROXY, "line": 3}], {})
        self.assertEqual(len(search_groups(rows)), 3)
        self.assertEqual(next(r["line"] for r in rows if r["interface"] == "Python"), 3)

    def test_different_header_needs_evidence_of_a_scanner_collision(self):
        function: Record = {
            "interface": "C",
            "kind": "function",
            "name": "run",
            "source": "include/trick/api.h",
            "line": 10,
        }
        proxy: Record = {
            **function,
            "interface": "Python",
            "name": "trick.run",
            "source": "include/trick/A.hh",
        }
        rows = catalog([function, proxy], {})
        self.assertEqual(len(search_groups(rows)), 2)
        method: Record = {
            **METHOD,
            "name": "Trick::A::run",
            "source": proxy["source"],
            "line": 10,
        }
        rows = catalog([function, proxy, method], {})
        groups = [{r["name"] for r in group} for group in search_groups(rows)]
        self.assertIn({"run", "trick.run"}, groups)
        self.assertIn({"Trick::A::run"}, groups)
