import base64
import json
import re
import shutil
import struct
import subprocess
import unittest
from html import unescape
from html.parser import HTMLParser
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import unquote

import integration
import native
import phases
import recording
import recording_probe
import variable_server
import verify
from generate import (
    DEPRECATED,
    FONTS,
    HERE,
    ROOT,
    SERVICES,
    _prose,
    build_catalog,
    catalog,
    coverage,
    git_version,
    render,
    search_groups,
)
from records import Record
from test_examples import check_native_example


class RenderedSite(HTMLParser):
    """Collect the rendered links and the DOM fields used by articleText in Node."""

    void = frozenset({
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    })

    def __init__(self):
        super().__init__()
        self.targets = set()
        self.links = set()
        self.examples = []
        self.language = None
        self.bodies = {}
        self.stack = []
        self.tables = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "article":
            self.slug = attributes["id"]
        if tag == "table":
            self.tables.append(attributes.get("aria-label"))
        if self.stack or attributes.get("class") == "article-body":
            node = {
                "nodeType": 1,
                "tagName": tag.upper(),
                "className": attributes.get("class", ""),
                "childNodes": [],
            }
            if self.stack:
                self.stack[-1].append(node)
            else:
                self.bodies[self.slug] = node
            if tag not in self.void:
                self.stack.append(node["childNodes"])
        if tag == "pre":
            if "data-example" in attributes:
                self.language = attributes["data-language"]
            self.code = []
        for name, value in attrs:
            if name == "id":
                self.targets.add(value)
            if name == "data-interface":
                self.targets.add("inventory/" + value)
            if name == "href" and value.startswith("#"):
                slug, _, scope = value[1:].partition("?")[0].partition("/")
                self.links.add(unquote(slug))
                if scope:
                    self.links.add(f"{slug}/{unquote(scope)}")

    def handle_data(self, data):
        if self.stack:
            self.stack[-1].append({"nodeType": 3, "data": data})
        if self.language:
            self.code.append(data)

    def handle_endtag(self, tag):
        if self.stack and tag not in self.void:
            self.stack.pop()
        if tag == "pre" and self.language:
            self.examples.append((self.slug, self.language, "".join(self.code)))
            self.language = None


class ReferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries, cls.pages, cls.report = build_catalog()
        cls.html = render({
            "revision": "abc",
            "version": "test",
            "entries": cls.entries,
            "coverage": cls.report,
            "pages": cls.pages,
        })
        cls.site = RenderedSite()
        cls.site.feed(cls.html)

    def test_header_scan(self):
        self.assertEqual(self.report["clang_errors"], [])

    @unittest.skipUnless(
        find_spec("html5lib"), "HTML5 validation requires the dev extra"
    )
    def test_rendered_html5(self):
        import html5lib

        # The HTML5 parser treats <noscript> content differently in each mode.
        for scripting in (False, True):
            with self.subTest(scripting=scripting):
                parser = html5lib.HTMLParser()
                parser.parse(self.html, scripting=scripting)
                self.assertEqual(parser.errors, [])

    @unittest.skipUnless(shutil.which("node"), "script syntax checks require Node.js")
    def test_rendered_scripts(self):
        # Check the inline code, Jinja substitutions, and shared declarations
        # together. Biome checks the individual sources before assembly.
        scripts = re.findall(r"<script>(.*?)</script>", self.html, re.DOTALL)
        self.assertTrue(scripts)
        result = subprocess.run(
            ["node", "--check"],
            input="\n".join(scripts),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_incomplete_scan_warns_before_interface_counts(self):
        html = render({
            "revision": "abc",
            "version": "test",
            "entries": self.entries,
            "coverage": self.report | {"clang_errors": ["missing header"]},
            "pages": self.pages,
        })
        self.assertLess(
            html.index("Clang could not read all headers"),
            html.index('aria-label="Browse by interface"'),
        )

    def test_verification_rejects_partial_header_scan(self):
        def incomplete(root, diagnostics):
            diagnostics.append("UdUnits.hh: udunits2.h not found")
            return iter(())

        with (
            patch.object(native, "inventory", incomplete),
            self.assertRaisesRegex(SystemExit, "udunits2.h not found"),
        ):
            build_catalog(strict=True)

    def test_template_examples(self):
        checked = set()
        for slug, languages, code in self.site.examples:
            for lang in languages.split("/"):
                with self.subTest(page=slug, language=lang):
                    self.assertTrue(code.strip())
                    if lang == "Python":
                        compile(code, slug, "exec")
                    else:
                        check_native_example(lang, code)
                    checked.add((slug, lang))
        self.assertIn(("recording", "Python"), checked)
        self.assertIn(("checkpoint-stl", "C++"), checked)
        self.assertIn(("checkpoint-load_checkpoint", "C++"), checked)
        self.assertIn(("integration", "C"), checked)
        for slug in (
            "variable-server",
            "variable-server-client",
            "variable-server-modes",
            "variable-server-messages",
        ):
            self.assertIn((slug, "Python"), checked)

    def test_scoped_links(self):
        parser = RenderedSite()
        parser.feed(
            '<a href="#recording/99">bad</a><section id="recording"></section>'
            '<a href="#inventory/C%2B%2B" data-interface="C++"></a>'
            '<section id="inventory"></section>'
        )
        self.assertEqual(parser.links - parser.targets, {"recording/99"})

    def test_home_directory_covers_services_and_interfaces(self):
        home = self.html.split('<section id="home">', 1)[1].split("</section>", 1)[0]
        self.assertCountEqual(
            re.findall(r'data-operations="([^"]+)"', home),
            [service.slug for service in SERVICES],
        )
        self.assertCountEqual(
            re.findall(r'data-interface="([^"]+)"', home),
            self.report["results_by_interface"].keys(),
        )
        links = [unquote(link) for link in re.findall(r'href="#([^"]+)"', home)]
        for interface in self.report["results_by_interface"]:
            self.assertIn("inventory/" + interface, links)
        for service in SERVICES:
            self.assertIn(service.slug, links)
        for slug in links:
            if slug in self.pages:
                self.assertNotEqual(self.pages[slug].get("status"), "internal", slug)

    def test_kind_glossary(self):
        kinds = json.loads((HERE / "kinds.json").read_text("utf-8"))
        self.assertEqual(kinds.keys(), self.report["by_kind"].keys())
        entries = {(row["kind"], row["name"]) for row in self.entries}
        for kind, doc in kinds.items():
            self.assertIn((kind, doc["example"]), entries)
            self.assertTrue(doc["meaning"])
            self.assertIn(f'data-kind="{kind}"', self.html)
        self.assertIn("Python", kinds["constant"]["meaning"])

    def test_offline_fonts(self):
        fonts = HERE / "fonts"
        embedded = re.findall(r"url\(data:font/woff2;base64,([^)]+)\)", self.html)
        files = list(fonts.glob("*.woff2"))
        self.assertCountEqual(
            [base64.b64decode(text, validate=True) for text in embedded],
            [path.read_bytes() for path in files],
        )
        self.assertEqual(len(embedded), sum(map(len, FONTS.values())))
        for family in FONTS:
            self.assertIn(f'font-family: "{family}"', self.html)

    def test_offline_licenses_page(self):
        main, footer = self.html.split("<footer>", 1)
        footer = footer.split("</footer>", 1)[0]
        self.assertIn('<a href="#licenses">Licenses</a>', footer)
        self.assertNotIn("<details", footer)
        licenses = main.split('<section id="licenses">', 1)[1].split("</main>", 1)[0]
        self.assertIn("<h1>Licenses</h1>", licenses)
        files = [ROOT / "LICENSE", *sorted((HERE / "fonts").glob("*-LICENSE.txt"))]
        texts = re.findall(r'<p class="license-text">(.*?)</p>', licenses, re.DOTALL)
        self.assertCountEqual(
            [unescape(text) for text in texts],
            [path.read_text("utf-8") for path in files],
        )
        for family in FONTS:
            self.assertIn(f"<h2>{family}</h2>", licenses)
        self.assertNotIn("licenses", self.pages)

    def test_framework_visibility_follows_page(self):
        indexed = set()
        for group in search_groups(self.entries):
            if slug := group[0].get("page"):
                indexed.add(slug)
                internal = self.pages[slug].get("status") == "internal"
                for row in group:
                    self.assertEqual(row["status"] == "internal", internal, row["name"])
        self.assertEqual(indexed, self.pages.keys())

    def test_table_names_and_scope(self):
        self.assertTrue(self.site.tables)
        self.assertTrue(all(self.site.tables))
        self.assertNotRegex(self.html, r"<th\b(?![^>]*scope=)")
        self.assertEqual(self.html.count('class="table-scroll"'), len(self.site.tables))
        self.assertNotIn('class="table-scroll" tabindex=', self.html)
        for table in re.findall(r"<table\b.*?</table>", self.html, re.DOTALL):
            tag = table.partition(">")[0]
            if 'class="parameters"' in tag or " constants" in tag or " fields" in tag:
                self.assertEqual(
                    table.count('<th scope="row">'), table.count("<tr>") - 1, tag
                )

    def test_search_uses_rendered_articles(self):
        self.assertEqual(self.site.bodies.keys(), self.pages.keys())
        payload = self.html.split("const pages = ", 1)[1]
        pages, _ = json.JSONDecoder().raw_decode(payload)
        self.assertFalse(any("prose" in p for p in pages.values()))

    @unittest.skipUnless(shutil.which("node"), "article text tests require Node.js")
    def article_text(self, body):
        site = RenderedSite()
        site.feed(
            f'<article id="sample"><div class="article-body">{body}</div></article>'
        )
        script = (HERE / "templates/article-text.js").read_text()
        result = subprocess.run(
            [
                "node",
                "-e",
                script + "\nconsole.log(articleText(JSON.parse(process.argv[1])))",
                json.dumps(site.bodies["sample"]),
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        return result.stdout.strip()

    def test_search_text_preserves_inline_syntax(self):
        body = (
            '<pre>sample(<wbr>"x", <span>2</span>)</pre>'
            '<p><code>trick</code>.<a href="#">stop</a>(1.0)<br>Next</p>'
            '<div class="internal"><pre>hidden(<wbr>1)</pre></div>'
            "<table><tr><td>name</td><td>value</td></tr></table>"
        )
        text = self.article_text(body)
        self.assertEqual(text, 'sample("x", 2) trick.stop(1.0) Next name value')

    def test_inline_identifiers_preserve_text_and_escape_html(self):
        text = (
            "In input.py, try trick.stop(1.0) & log_<group>.csv. "
            'Use std::string("<x>"), not bool. SIGUSR2, boolean, macOS, 1 GiB.'
        )
        html = str(_prose(text))
        self.assertIn("<code>trick.stop(1.0)</code> &amp;", html)
        self.assertIn("<code>log_&lt;group&gt;.csv</code>", html)
        self.assertIn("<code>std::string(&#34;&lt;x&gt;&#34;)</code>", html)
        self.assertIn("<code>SIGUSR2</code>, boolean, macOS, 1 GiB.", html)
        self.assertEqual(self.article_text(html), text)

    def test_code_literals_and_prose_punctuation(self):
        self.assertEqual(
            _prose("The session's time and units."), "The session’s time and units."
        )
        self.assertEqual(
            _prose("Message type. Variable name."), "Message type. Variable name."
        )
        self.assertEqual(_prose("false-position"), "false-position")
        self.assertEqual(_prose('"<x>"'), "<code>&#34;&lt;x&gt;&#34;</code>")
        for token in (
            '"time"',
            '"xx"',
            '"--"',
            "True",
            "False",
            "true",
            "false",
            "_SYNC",
            "_ASYNC",
            "Channel.SYNC",
            "error.name",
            "exception=...",
            "OSError",
            """f("model's value")""",
        ):
            self.assertEqual(unescape(str(_prose(token))), f"<code>{token}</code>")

    def test_inventory_descriptions_are_plain_text(self):
        for row in self.entries:
            for variant in row.get("overloads", [row]):
                self.assertNotIn("`", variant.get("summary", ""), row["name"])
        summaries = {row["name"]: row.get("summary") for row in self.entries}
        self.assertIn("reference", summaries["ATTRIBUTES_tag::mods"])
        self.assertEqual(
            summaries["ATTRIBUTES_tag::mods"], summaries["trick.ATTRIBUTES.mods"]
        )
        self.assertIn("exported make variables", summaries["TRICK_GTE_EXT"])

    def test_void_tags_preserve_excluded_blocks(self):
        tags = ("br", "wbr", "col", "img", "input", "hr", "source")
        body = "".join(
            f'<div class="{cls}"><span><{tag}{style}></span>private</div>'
            for cls in ("internal", "links", "list", "copy")
            for tag in tags
            for style in ("", "/")
        )
        self.assertEqual(self.article_text(body + "<p>public</p>"), "public")

    def test_index_preserves_declarations_and_requirements(self):
        payload = self.html.split("const groups = ", 1)[1]
        groups, _ = json.JSONDecoder().raw_decode(payload)
        for source, compact in zip(search_groups(self.entries), groups, strict=True):
            for entry, record in zip(source, compact, strict=True):
                self.assertEqual(record["name"], entry["name"])
                self.assertEqual(record.get("requires"), entry.get("requires"))
                for original, variant in zip(
                    entry.get("overloads", [entry]),
                    record.get("overloads", [record]),
                    strict=True,
                ):
                    self.assertEqual(
                        variant.get("signature"), original.get("signature")
                    )
                    self.assertEqual(variant.get("requires"), original.get("requires"))

    def test_examples_do_not_depend_on_verification(self):
        for slug in ("recording", "recording-modes", "checkpoint"):
            body = self.html.split(f'<article id="{slug}">', 1)[1]
            article = body.split("</article>", 1)[0]
            self.assertIn("0.015625", article)
            self.assertIn("0.0625", article)
            self.assertIn("(m)</th>", article)
            self.assertIn("(m/s)</th>", article)
        report = self.report.copy()
        for key in (
            "runtime",
            "memory_runtime",
            "integration_runtime",
            "recording_runtime",
            "checkpoint_runtime",
            "variable_server_runtime",
        ):
            report[key] = {"missing": ["example_missing_name"]}
        verified = render({
            "revision": "abc",
            "version": "test",
            "entries": self.entries,
            "coverage": report,
            "pages": self.pages,
        })
        self.assertTrue(verified == self.html, "Verification metadata changed the site")

    @unittest.skipUnless(shutil.which("node"), "search ranking tests require Node.js")
    def test_search_ranking(self):
        lookup = (HERE / "templates/lookup.js").read_text()
        article_text = (HERE / "templates/article-text.js").read_text()
        tests = (HERE / "test_lookup.js").read_text()
        # Exercise the exact payload shipped to browsers, including article
        # text, compact authored records, and escaped user input.
        data = {"bodies": self.site.bodies}
        for key in ("groups", "pages"):
            payload = self.html.split(f"const {key} = ", 1)[1]
            data[key], _ = json.JSONDecoder().raw_decode(payload)
        result = subprocess.run(
            ["node", "-e", article_text + "\n" + lookup + "\n" + tests],
            input=json.dumps(data),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_phase_rules(self):
        with self.assertRaisesRegex(ValueError, "Duplicate call phase"):
            phases._phase_map({"Trick::Executive::": {"A": ("foo",), "B": ("foo",)}})
        active = {
            p["name"]
            for p in self.pages.values()
            if p["kind"] == "Function"
            and p.get("service") in phases._SERVICES
            and p.get("status") not in {"internal", "deprecated"}
        }
        self.assertEqual(phases._BY_NAME.keys() - active, set())
        for slug, page in self.pages.items():
            if "call_phase" in page:
                self.assertFalse(page["call_phase"].endswith("."), slug)
        for slug, timing in {
            "memory-is_hexfloat_checkpoint": "Input file or scheduled model job",
            "memory-set_hexfloat_checkpoint": "Before a checkpoint write",
            "checkpoint-checkpoint": "Run or Freeze mode, outside checkpoint hooks",
            "checkpoint-load_checkpoint": "queue a restore",
            "checkpoint-load_checkpoint_job": "end_of_frame job",
            "recording-dispatcher-init_groups": "all registered groups",
            "executive-get_job_cycle": "job_name is empty",
            "executive-set_time_tic_value": "before scheduling starts",
            "executive-set_thread_enabled": "dispatch",
            "executive-set_thread_async_wait": "shutdown",
        }.items():
            self.assertIn(timing, self.pages[slug]["call_phase"])

    def test_instance_labels(self):
        def article(slug):
            return self.html.split(f'<article id="{slug}">')[1].split("</article>")[0]

        for name in ("DataRecordGroup", "~DataRecordGroup"):
            self.assertNotIn("<code>group</code> is", article("recording-" + name))
        self.assertIn("<code>group</code> is", article("recording-add_variable"))
        for name in ("DataRecordDispatcher", "~DataRecordDispatcher"):
            self.assertEqual(
                self.pages["recording-dispatcher-" + name]["index_name"], name
            )
        self.assertIn("drd.add_group", article("recording"))
        self.assertIn("· add_data_record_group", article("recording"))
        self.assertNotIn("· integrate</small>", article("integration"))
        self.assertIn("· checkpoint_objects", article("checkpoint"))
        self.assertNotIn("<code>integ_sched</code>", article("loop-IntegrationManager"))
        for prefix in ("", "MultiDt"):
            self.assertIn(
                "integ_sched.get_integ_cycle()",
                article(f"loop-{prefix}IntegLoopScheduler"),
            )

    def test_merge_evidence_preserve_overloads(self):
        function: Record = {
            "interface": "Python",
            "kind": "function",
            "name": "trick.exec_set_software_frame",
            "source": "wrapper",
            "line": 1,
        }
        shortcut: Record = {**function, "source": "shortcut", "aliases": ["alias"]}
        method: Record = {
            **function,
            "interface": "C++",
            "kind": "method",
            "name": "Trick::Executive::set_software_frame",
        }
        wrapper: Record = {
            **function,
            "interface": "C",
            "name": "exec_set_software_frame",
        }
        proxy: Record = {
            **function,
            "kind": "method",
            "name": "trick.Executive.set_software_frame",
        }
        rows = catalog(
            [function, shortcut, wrapper, method, {**method, "line": 2}, proxy],
            self.pages,
            {wrapper["name"]: method["name"]},
        )
        report = coverage(rows)
        self.assertEqual(report["total"], 4)
        self.assertEqual(report["results"], 1)
        self.assertEqual(report["wrapper_operations"], 1)
        self.assertEqual(report["overload_groups"], 1)
        self.assertEqual(report["linked_to_page"], 4)
        self.assertEqual(report["by_status"], {"unreviewed": 4})
        self.assertEqual(report["with_aliases"], 1)
        self.assertEqual({r["operation"] for r in rows}, {method["name"]})
        by_name = {row["name"]: row for row in rows}
        self.assertEqual(by_name[function["name"]]["other_sources"], ["shortcut#L1"])
        self.assertEqual(len(by_name[method["name"]]["overloads"]), 2)
        (group,) = search_groups(rows)
        self.assertEqual(
            [row["name"] for row in group],
            [method["name"], wrapper["name"], proxy["name"], function["name"]],
        )

    def test_checkpoint_templates(self):
        for name in ("checkpoint_stl", "restore_stl"):
            (entry,) = [e for e in self.entries if e["name"] == name]
            variants = entry["overloads"]
            self.assertEqual(entry["page"], "checkpoint-stl")
            self.assertEqual(
                self.pages["checkpoint-stl"]["templates"][name],
                [v["signature"] for v in variants],
            )
            self.assertGreater(len(variants), 1)
            self.assertTrue(any("std::array" in v["signature"] for v in variants))
            self.assertTrue(any("std::vector" in v["signature"] for v in variants))
            self.assertTrue(any(v.get("other_sources") for v in variants))

    def test_checkpoint_hooks_and_overloaded_shortcuts(self):
        by_name = {(r["interface"], r["name"]): r.get("page") for r in self.entries}
        for hook in ("checkpoint", "post_checkpoint", "preload_checkpoint", "restart"):
            self.assertEqual(by_name["S_define", hook], "checkpoint-jobs")
        self.assertEqual(
            by_name["S_define", "system_checkpoint"], "job-system_checkpoint"
        )
        for method, count in (("checkpoint", 5), ("load_checkpoint", 4)):
            slug = "checkpoint-" + method
            self.assertEqual(by_name["C", method], slug)
            self.assertEqual(by_name["Python", "trick." + method], slug)
            page = self.pages[slug]
            self.assertIn("shortcuts.py", page["sources"]["Shortcut"])
            syntax = page["syntax"]
            self.assertIn(f"{method}(const char * file_name);", syntax["C"])
            calls = syntax["Python"].splitlines()
            for receiver in ("trick", "trick_cpr.cpr"):
                self.assertEqual(
                    sum(s.startswith(f"{receiver}.{method}(") for s in calls), count
                )
        self.assertIn(
            "trick.checkpoint(in_time)",
            self.pages["checkpoint-checkpoint"]["syntax"]["Python"],
        )
        self.assertEqual(
            by_name["Python", "trick.checkpoint_safestore"],
            "checkpoint-set_safestore_enabled",
        )
        self.assertEqual(
            by_name["Python", "trick.checkpoint_safestore_period"],
            "checkpoint-set_safestore_time",
        )

    def test_restart_requires_restored_state_and_hook_order(self):
        with TemporaryDirectory() as directory:
            sim = Path(directory)
            final = verify.check_motion("0.0625 0.5 8 2")
            state = sim / "restored.json"
            state.write_text(json.dumps({**final, "time": 0.25}))
            with self.assertRaisesRegex(ValueError, "after loading"):
                verify.check_restart(sim, final, final, {})
            state.write_text(
                json.dumps({
                    "time": 0.125,
                    "position": 0.015625,
                    "velocity": 0.25,
                    "passes": 4,
                    "cycles": 1,
                })
            )
            with self.assertRaisesRegex(ValueError, "diverged"):
                verify.check_restart(sim, final, {**final, "cycles": 3}, {})
            (sim / "hooks.txt").write_text("restart 1\npreload_checkpoint 0\n")
            with self.assertRaisesRegex(ValueError, "hook order"):
                verify.check_restart(sim, final, final, {})

    def test_service_coverage(self):
        for service in (*SERVICES, recording.DISPATCHER):
            headers = service.prototypes | {f"include/trick/{service.class_name}.hh"}
            for row in self.entries:
                if row["source"] in headers:
                    self.assertIn(row.get("page"), self.pages, row["name"])
        topics = {service.slug: service.topics for service in SERVICES}
        for page in self.pages.values():
            if "example" in page and page.get("example_context", "input.py") in {
                "input.py",
                "Python · client command",
            }:
                compile(page["example"], page["name"], "exec")
            if "topic" not in page:
                continue
            if page.get("status") not in {"internal", "deprecated"}:
                self.assertTrue(page["call_phase"], page["name"])
            self.assertIn(page["topic"], topics[page["service"]])
            self.assertTrue(page["summary"] and page["operation"])
            self.assertEqual(page["parameters"].keys(), page["meanings"].keys())

    def test_variable_server_bindings_and_contexts(self):
        index = {row["name"]: row.get("page") for row in self.entries}
        for row in self.entries:
            page = self.pages.get(row.get("page"), {})
            if page.get("service") == "variable-server":
                for variant in row.get("overloads", [row]):
                    self.assertEqual(variant["summary"], page["summary"], row["name"])
        for name in (
            "Trick::VariableServer::set_enabled",
            "var_server_set_enabled",
            "trick.set_var_server_enabled",
            "trick.var_server_set_enabled",
        ):
            self.assertEqual(index[name], "variable-server-set_enabled")
        self.assertEqual(
            index["trick.var_allow_connections"], "global-var_allow_connections"
        )
        self.assertEqual(index["trick.VariableServer"], "variable-server")
        self.assertEqual(index["trick_vs.vs"], "trick_vs.vs")
        self.assertEqual(index["trick.var_get"], "trick_vs.vs")
        self.assertEqual(index["trick.var_server_log_on"], "global-var_server_log_on")
        self.assertEqual(
            index["trick.set_var_server_log_on"],
            "variable-server-set_var_server_log_on",
        )
        for name in ("var_add", "var_send_once", "var_exists"):
            page = self.pages[index["trick." + name]]
            self.assertEqual(page["example_context"], "Python · client command")
            self.assertIn("input.py", page["returns"])
            self.assertEqual(
                index["trick.VariableServerSession." + name],
                "variable-server-internals",
            )
        setter = self.pages[index["trick.var_set"]]
        self.assertEqual(setter["syntax"]["C++"].count("int var_set("), 4)
        self.assertEqual(
            setter["syntax"]["Python"].splitlines(),
            ["trick.var_set(var, value)", "trick.var_set(var, value, units)"],
        )
        self.assertNotIn("example_context", setter)
        self.assertIn("trick.var_set", setter["example"])

    def test_variable_server_constants(self):
        index = {row["name"]: row.get("page") for row in self.entries}
        for slug in ("variable-server-modes", "variable-server-messages"):
            for constants in self.pages[slug]["constants"].values():
                for name in constants:
                    self.assertEqual(index[name], slug)
                    self.assertEqual(index["trick." + name], slug)
        modes = self.pages["variable-server-modes"]["constants"]
        self.assertEqual(modes["VS_COPY_MODE"]["VS_COPY_TOP_OF_FRAME"], 2)
        self.assertEqual(modes["VS_WRITE_MODE"]["VS_WRITE_WHEN_COPIED"], 1)
        codes = self.pages["variable-server-messages"]["constants"]["VS_MESSAGE_TYPE"]
        self.assertEqual(codes["VS_IP_ERROR"], -1)
        self.assertEqual(codes["VS_SEND_ONCE"], 5)
        self.assertEqual(codes["VS_MAX_CODE"], codes["VS_GET_STL_SIZE"])

    def test_external_client_declarations(self):
        observed = verify.client_names(ROOT / variable_server.CLIENT)
        slug = "variable-server-client"
        api = self.pages[slug]["declarations"]
        self.assertIn("trick.variable_server.VariableServer", observed)
        for row in api:
            owner, _, name = row["name"].rpartition(".")
            self.assertIn(name, observed[owner])
            self.assertEqual(row["page"], slug)
            self.assertIn(f"{slug}/{row['anchor']}", self.site.targets)
            self.assertTrue(row["summary"])
        with self.assertRaisesRegex(ValueError, "Python client out of sync"):
            variable_server._client(api[1:], {})

    def test_recording_groups_and_dispatcher(self):
        index = {row["name"]: row.get("page") for row in self.entries}
        for name in ("enable", "disable", "set_max_file_size"):
            self.assertEqual(
                index[f"trick.DataRecordGroup.{name}"], "recording-" + name
            )
            self.assertEqual(
                index[f"trick.DataRecordDispatcher.{name}"],
                "recording-dispatcher-" + name,
            )
        for name in ("dr_disable", "trick.dr_disable_group"):
            self.assertEqual(index[name], "recording-dispatcher-disable")
        register = self.pages["recording-dispatcher-add_group"]["syntax"]
        self.assertNotIn("C", register)
        self.assertIn("trick.add_data_record_group(in_group)", register["Python"])
        self.assertIn("trick_data_record.drd.add_group(", register["Python"])
        disable = self.pages["recording-dispatcher-disable"]["syntax"]
        self.assertTrue(disable["C"].startswith("#include <stdint.h>"))
        syntax = self.pages["recording-add_variable"]["syntax"]
        self.assertIn("group.add_variable(in_name, alias)", syntax["Python"])
        self.assertIn("group.add_variable(ref2)", syntax["Python"])
        self.assertIn(
            "trick.DRBinary.add_variable",
            self.pages["recording-add_variable"]["aliases"],
        )

    def test_recording_modes_and_formats(self):
        modes = self.pages["recording-modes"]["constants"]
        self.assertEqual(modes["DR_Buffering"]["DR_Thread_Buffer"], 0)
        self.assertEqual(modes["DR_Freq"]["DR_Changes_Step"], 2)
        for row in self.entries:
            if row["name"].startswith(("Trick::DR_", "trick.DR_")):
                expected = (
                    "recording-internals"
                    if "DR_Type" in row["name"]
                    else "recording-modes"
                )
                self.assertEqual(row.get("page"), expected, row["name"])
            if row.get("page") == "recording-internals":
                self.assertEqual(row["status"], "internal")
            for fmt in ("DRAscii", "DRBinary", "DRHDF5"):
                if row["source"] == f"include/trick/{fmt}.hh":
                    if row["status"] == "internal":
                        self.assertEqual(self.pages[row["page"]]["status"], "internal")
                    else:
                        self.assertEqual(row["page"], fmt)
        report = verify.compare_service(
            self.entries,
            self.pages,
            {"python": "3.11", "trick": ["DRAscii", "DRBinary"]},
            "Data Recording",
            instance=recording.DISPATCHER.instance,
        )
        self.assertIn("trick.DRHDF5", report["missing"])
        self.assertIn("trick_data_record", report["missing"])
        self.assertIn("trick_data_record.drd", report["missing"])
        self.assertIn("trick_data_record.drd.add_group", report["missing"])
        self.assertNotIn("trick.Integrator", report["missing"])

    def test_recording_readback(self):
        with TemporaryDirectory() as directory:
            run = Path(directory)
            samples = "0,0,0\n0.125,0.015625,0.25\n0.25,0.0625,0.5\n"
            (run / "log_DRAscii.csv").write_text(
                "sys.exec.out.time {s},motion.position {m},motion.velocity {m/s}\n"
                + samples
            )
            steps = run / "log_Changes.csv"
            steps.write_text(
                "sys.exec.out.time {s},x {m},v {m/s}\n0,0,0\n0,0,0\n"
                "0.125,0,0\n0.125,0.015625,0.25\n0.25,0.015625,0.25\n0.25,0.0625,0.5\n"
            )
            for magic, order in [(b"Trick-10-L", "<"), (b"Trick-10-B", ">")]:
                data = magic + struct.pack(order + "i", 3)
                for name, unit in (
                    (b"sys.exec.out.time", b"s"),
                    (b"motion.position", b"m"),
                    (b"motion.velocity", b"m/s"),
                ):
                    data += struct.pack(order + "i", len(name)) + name
                    data += struct.pack(order + "i", len(unit)) + unit
                    data += struct.pack(order + "ii", 11, 8)
                data += struct.pack(
                    order + "9d", 0, 0, 0, 0.125, 0.015625, 0.25, 0.25, 0.0625, 0.5
                )
                (run / "log_DRBinary.trk").write_bytes(data)
                logs = recording_probe.check_logs(run, hdf5=False)
                self.assertEqual(logs["formats"], ["DRAscii", "DRBinary"])
                self.assertEqual(len(logs["steps"]), 6)
            with self.assertRaisesRegex(ValueError, "HDF5"):
                recording_probe.check_logs(run, hdf5=True)
            steps.write_text(steps.read_text().replace("0.125,0,0", "0.125,0,1"))
            with self.assertRaisesRegex(ValueError, "DR_Changes_Step row 2"):
                recording_probe.check_logs(run, hdf5=False)
            with self.assertRaisesRegex(ValueError, "DRAscii: expected 1"):
                recording_probe.check_logs(run, hdf5=False, resumed=True)
            (run / "log_DRAscii.csv").write_text(
                "sys.exec.out.time {s},motion.position {m},motion.velocity {m/s}\n"
                "0.25,0.0625,0.5\n"
            )
            row_bytes = struct.calcsize("<3d")
            (run / "log_DRBinary.trk").write_bytes(
                data[: -3 * row_bytes] + data[-row_bytes:]
            )
            steps.write_text(
                "sys.exec.out.time {s},x {m},v {m/s}\n"
                "0.1875,0,0\n0.1875,0.015625,0.25\n0.25,0.015625,0.25\n0.25,0.0625,0.5\n"
            )
            resumed = recording_probe.check_logs(run, hdf5=False, resumed=True)
            self.assertEqual(resumed["samples"], [(0.25, 0.0625, 0.5)])
            steps.write_text(steps.read_text().replace("{m/s}", "{1}"))
            with self.assertRaisesRegex(ValueError, "Unexpected columns"):
                recording_probe.check_logs(run, hdf5=False, resumed=True)

    def test_integrator_calls_and_job_classes(self):
        by_name = {(r["interface"], r["name"]): r.get("page") for r in self.entries}
        self.assertEqual(by_name["C", "integrate"], "integration-integrate")
        self.assertEqual(by_name["S_define", "integrate"], "integration-loop")
        self.assertEqual(by_name["Python", "trick.load_state"], "integration-state_in")
        self.assertEqual(
            by_name["Python", "trick.getIntegrator"], "global-getIntegrator"
        )
        self.assertEqual(
            by_name["Python", "trick.IntegLoopSimObject.getIntegrator"],
            "loop-IntegLoopSimObject",
        )
        step = self.pages["integration-state_in"]["syntax"]
        self.assertIn("load_state(double* arg1, ...)", step["C"])
        self.assertNotIn("va_list", step["Python"])
        self.assertNotIn("argp", step["Python"])
        for name in integration.SERVICE.read("jobs.json"):
            self.assertEqual(by_name["S_define", name], "job-" + name)
        self.assertEqual(by_name["Python", "trick.regula_falsi"], "global-regula_falsi")
        self.assertEqual(by_name["Python", "trick.REGULA_FALSI"], "integration-events")
        directions = self.pages["integration-events"]["constants"]["Regula_Falsi"]
        self.assertEqual(directions, {"Increasing": 1, "Decreasing": -1, "Any": 0})

    def test_techniques_and_loop_headers(self):
        scheduler = self.pages["loop-IntegLoopScheduler"]
        for member in ("first_step_deriv", "set_first_step_deriv", "integ_ptr"):
            self.assertIn(scheduler["declarations"][member][0], scheduler["deprecated"])
        methods = self.pages["integration-algorithms"]["techniques"]
        self.assertEqual(len(methods), 11)
        self.assertEqual(self.pages[methods[5]]["name"], "Runge_Kutta_4")
        for key in methods:
            page = self.pages[key]
            self.assertTrue(page["er7"] and page["stages"])
            if page["class_name"]:
                self.assertTrue(page["formula"] and page["declarations"]["integrate"])
            else:
                self.assertEqual(page["name"], "User_Defined")
        for row in self.entries:
            if "IntegLoop" in row["source"] or "_Integrator.hh" in row["source"]:
                self.assertIn(row.get("page"), self.pages, row["name"])

    def test_motion_report(self):
        result = verify.check_motion("0.0625 0.5 8 2")
        self.assertEqual(result["cycles"], 2)
        for report in ("0.0625 0.5 2 2", "0.03125 0.5 8 2", "0 0 0 0"):
            with self.assertRaises(ValueError):
                verify.check_motion(report)

    def test_executive_coverage(self):
        by_name = {r["name"]: r["page"] for r in self.entries if "page" in r}
        self.assertEqual(by_name["trick.stop"], "executive-stop")
        self.assertIn(
            "trick.stop(in_time)", self.pages["executive-stop"]["syntax"]["Python"]
        )
        self.assertEqual(
            by_name["exec_remove_sim_object"], "executive-delete_sim_object"
        )
        self.assertNotEqual(
            by_name["exec_terminate"], by_name["Trick::Executive::exec_terminate"]
        )
        self.assertEqual(self.pages["executive-init"]["status"], "internal")
        self.assertEqual(self.pages["sim-mode"]["constants"]["SIM_MODE"]["Freeze"], 1)
        self.assertEqual(
            self.pages["sim-mode"]["constants"]["SIM_COMMAND"]["FreezeCmd"], 2
        )
        jobs = self.pages["executive"]["jobs"]["Scheduled"]
        self.assertLess(jobs.index("job-sensor"), jobs.index("job-scheduled"))
        self.assertLess(jobs.index("job-scheduled"), jobs.index("job-effector"))

    def test_memory_operations(self):
        rows = {r["name"]: r for r in self.entries}
        for name in (
            "Trick::MemoryManager::declare_var",
            "TMM_declare_var_s",
            "alloc_type",
            "trick.TMM_declare_var_s",
            "trick.MemoryManager.declare_var",
        ):
            self.assertEqual(rows[name]["page"], "memory-declare_var")
        page = self.pages["memory-declare_var"]
        self.assertEqual(list(page["syntax"]), ["C++", "C", "Python"])
        self.assertEqual(page["syntax"]["C++"].count("::declare_var("), 3)
        self.assertIn("trick_mm.mm.declare_var(declaration)", page["syntax"]["Python"])
        restore = self.pages["memory-read_checkpoint"]["syntax"]["Python"]
        self.assertIn("trick_mm.mm.read_checkpoint(filename)", restore)
        self.assertIn("trick_mm.mm.read_checkpoint(filename, do_restore_stls)", restore)
        self.assertIn(
            "trick_mm.mm.declare_var",
            rows["trick.MemoryManager.declare_var"]["aliases"],
        )
        self.assertEqual(
            rows["trick.mm_declare_ext_var"]["page"], "memory-declare_extern_var"
        )
        self.assertEqual(
            rows["trick.var_exists"]["source"], "include/trick/VariableServer.hh"
        )
        self.assertNotEqual(
            rows["trick.var_exists"].get("page"), rows["trick.TMM_var_exists"]["page"]
        )
        self.assertNotEqual(
            rows["io_get_fixed_truncated_size"]["page"],
            rows["Trick::MemoryManager::io_get_fixed_truncated_size"]["page"],
        )
        self.assertEqual(
            self.pages["memory-types"]["constants"]["TRICK_TYPE"]["TRICK_DOUBLE"], 11
        )
        self.assertEqual(rows["trick.ALLOC_INFO.stcl"]["page"], "memory-allocation")
        self.assertEqual(rows["REF2::address"]["page"], "memory-reference")
        for macro in (
            "mm_alloc",
            "mm_free",
            "mm_realloc",
            "TRICK_MM_INTERFACE",
            "TRICK_MM_FRIENDS",
        ):
            self.assertEqual(rows[macro]["page"], "memory-macros")

    def test_memory_probe_separates_namespaces(self):
        observed = {
            "trick": ["TMM_var_exists", "TMM_extra", "exec_get_mode"],
            "trick.MemoryManager": ["var_exists"],
            "trick_mm.mm": ["thisown"],
            "python": "3.11",
        }
        report = verify.compare_memory(self.entries, observed)
        self.assertIn("trick_mm.mm.var_exists", report["missing"])
        self.assertIn("trick.TMM_var_exists", report["observed"])
        self.assertNotIn("trick.var_exists", report["missing"])
        self.assertEqual(report["additional_members"], ["trick.TMM_extra"])

    def test_probe_compares_instance_and_class_separately(self):
        rows = [
            {
                "name": "trick.Executive.stop",
                "interface": "Python",
                "aliases": ["trick_sys.sched.stop"],
            }
        ]
        observed = {
            "trick": ["exec_extra", "other"],
            "trick.Executive": ["stop", "thisown"],
            "trick_sys.sched": ["this"],
            "python": "3.11",
        }
        report = verify.compare(rows, observed)
        self.assertEqual(report["missing"], ["trick_sys.sched.stop"])
        self.assertEqual(report["observed"], ["trick.Executive.stop"])
        self.assertEqual(report["additional_members"], ["trick.exec_extra"])

    def test_git_labels(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True)

            git("init", "-q", "-b", "master")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.invalid")
            git("config", "core.abbrev", "12")

            def commit(path):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text("fixture\n")
                git("add", path)
                git("commit", "--no-gpg-sign", "-qm", path)
                return git("rev-parse", "HEAD").strip()

            master = commit("include/trick/Executive.hh")
            expected = master, f"master ({master[:7]})"
            self.assertEqual(git_version(root), expected)
            git("switch", "-qc", "feature")
            commit("reference/generate.py")
            commit(".github/workflows/reference.yml")
            self.assertEqual(git_version(root), expected)
            git("switch", "-q", "--detach")
            self.assertEqual(git_version(root), expected)
            revision = commit("include/trick/SimObject.hh")
            self.assertEqual(git_version(root), (revision, revision[:7]))
            git("tag", "arbitrary-tag")
            self.assertEqual(
                git_version(root), (revision, f"arbitrary-tag ({revision[:7]})")
            )

    def test_offline_pages_and_source_links(self):
        self.assertGreater(self.report["by_status"]["reviewed"], 0)
        self.assertFalse([
            row["name"]
            for row in self.entries
            if "page" in row and row["status"] == "unreviewed"
        ])
        html = self.html
        flag = (HERE / "templates/trick-flag.svg").read_text().strip()
        brand = html.split('<a href="#home" class="brand"', 1)[1].split("</a>", 1)[0]
        self.assertIn(flag, brand)
        self.assertIn("<h1><code>Trick::Executive::set_software_frame</code>", html)
        article = html.split('<article id="exec_set_software_frame">', 1)[1]
        syntax = article.split('<dl class="syntax">', 1)[1].split("</dl>", 1)[0]
        positions = [
            syntax.index(name)
            for name in (
                "Trick::Executive::set_software_frame",
                "exec_set_software_frame",
                "trick_sys.sched.set_software_frame",
                "trick.exec_set_software_frame",
            )
        ]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("<link ", html)
        self.assertNotIn("<script src=", html)
        self.assertNotIn("__attribute__", html.split("const groups = ", 1)[0])
        self.assertIn('class="deprecated-label">Deprecated', html)
        self.assertFalse(self.site.links - self.site.targets)
        citations = set(DEPRECATED.values())
        for slug, page in self.pages.items():
            self.assertIn(slug, self.site.links)
            citations.update(page["sources"].values())
        for row in self.entries:
            for variant in (row, *row.get("overloads", [])):
                citations.update(variant.get("other_sources", []))
                if "evidence" in variant:
                    citations.add(variant["evidence"])
        sources = {}
        for source in sorted(citations):
            path, lines = source.split("#")
            if path not in sources:
                sources[path] = (ROOT / path).read_text("utf-8").splitlines()
            self.assertRegex(lines, r"^L\d+(?:-L\d+)?$")
            bounds = [int(n) for n in re.findall(r"L(\d+)", lines)]
            self.assertLessEqual(bounds[0], bounds[-1], source)
            for line in bounds:
                self.assertTrue(1 <= line <= len(sources[path]), source)
                self.assertTrue(sources[path][line - 1].strip(), source)

    def test_script_escaping(self):
        marker = "</script><script>unsafe"
        html = render({
            "revision": "abc",
            "version": "test",
            "entries": [{"name": marker, "kind": "class", "interface": "C++"}],
            "coverage": self.report,
            "pages": self.pages,
        })
        self.assertNotIn(marker, html)
        self.assertIn(r"\u003c/script\u003e\u003cscript\u003eunsafe", html)
