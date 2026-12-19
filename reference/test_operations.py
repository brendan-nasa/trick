import unittest

import checkpoint
import operations
from records import Record


class OperationSyntaxTest(unittest.TestCase):
    names = operations._cpp_names([
        {"kind": "class", "name": "Trick::SimObject"},
        {"kind": "class", "name": "Trick::CheckPointAgent"},
        {"kind": "class", "name": "Trick::Integrator"},
        {"kind": "typedef", "name": "Trick::ALLOC_INFO_MAP_ITER"},
        {"kind": "typedef", "name": "Integrator_type"},
        {"kind": "enum", "name": "Trick::DR_Freq"},
        {"kind": "enumerator", "name": "Trick::DR_Not_Specified"},
    ])

    def test_namespace_types_and_defaults(self):
        for name, declaration, expected in (
            (
                "Executive::get_sim_object_by_name",
                "SimObject * get_sim_object_by_name(std::string name)",
                "Trick::SimObject * Trick::Executive::get_sim_object_by_name(std::string name);",
            ),
            (
                "MemoryManager::alloc_info_map_end",
                "ALLOC_INFO_MAP_ITER alloc_info_map_end()",
                "Trick::ALLOC_INFO_MAP_ITER Trick::MemoryManager::alloc_info_map_end();",
            ),
            (
                "getIntegrator",
                "Integrator* getIntegrator(Integrator_type Alg, double Dt = 0.0)",
                "Trick::Integrator* Trick::getIntegrator(Integrator_type Alg, double Dt = 0.0);",
            ),
            (
                "Dispatcher::add",
                'int add(Trick::SimObject *obj, int mode = DR_Not_Specified, const char *s = "SimObject,add()")',
                'int Trick::Dispatcher::add(Trick::SimObject *obj, int mode = Trick::DR_Not_Specified, const char *s = "SimObject,add()");',
            ),
            (
                "Executive::get",
                "Other::SimObject * Trick::Executive::get(::SimObject *obj = get())",
                "Other::SimObject * Trick::Executive::get(::SimObject *obj = get());",
            ),
            (
                "Integrator::~Integrator",
                "virtual ~Integrator()",
                "Trick::Integrator::~Integrator();",
            ),
        ):
            with self.subTest(name=name):
                row = {
                    "kind": "method" if "::" in name else "function",
                    "name": "Trick::" + name,
                    "signature": declaration,
                }
                self.assertEqual(operations._signature(row, self.names), expected)

    def test_overloads_keep_distinct_parameter_types_and_do_not_rewrite_c(self):
        method = {
            "interface": "C++",
            "kind": "method",
            "name": "Trick::Example::set",
            "source": "include/trick/Example.hh",
        }
        variants = [
            {
                **method,
                "signature": f"void set({kind} value)",
                "parameters": [("value", kind)],
            }
            for kind in ("CheckPointAgent *", "DR_Freq", "Trick::DR_Freq")
        ]
        wrapper = {
            "interface": "C",
            "kind": "function",
            "name": "set",
            "source": "include/trick/example.h",
            "signature": "void set(DR_Freq value)",
        }
        syntax, parameters = operations._syntax(
            [dict(method, overloads=variants), wrapper], checkpoint.SERVICE, self.names
        )
        self.assertEqual(
            parameters, {"value": "Trick::CheckPointAgent * or Trick::DR_Freq"}
        )
        self.assertIn("void Trick::Example::set(Trick::DR_Freq value);", syntax["C++"])
        self.assertIn("void set(DR_Freq value);", syntax["C"])


class CheckpointDeclarationsTest(unittest.TestCase):
    def setUp(self):
        self.fields: list[Record] = [
            {
                "name": "Trick::CheckPointRestart::" + name,
                "source": "include/trick/CheckPointRestart.hh",
                "interface": "C++",
                "kind": "member",
                "signature": "int " + name,
                "line": i,
            }
            for i, name in enumerate(checkpoint.FIELDS, 1)
        ]

    def test_reports_undocumented_and_removed_fields(self):
        field = next(row for row in self.fields if row["name"].endswith("::cpu_num"))
        field["name"] = "Trick::CheckPointRestart::new_field"
        with self.assertRaisesRegex(
            ValueError, "CheckPointRestart.*new_field.*cpu_num"
        ):
            checkpoint._declarations(self.fields, {})

    def test_agent_overloads(self):
        signatures = [
            "int restore(std::istream* stream)",
            "int restore(const char* file)",
        ]
        agent = {
            "name": "Trick::CheckPointAgent::restore",
            "source": "include/trick/CheckPointAgent.hh",
            "interface": "C++",
            "kind": "method",
            "overloads": [{"signature": s} for s in signatures],
        }
        pages = {
            "checkpoint-internals": {},
            "checkpoint-agent": {},
            "checkpoint-stl": {},
            "checkpoint-stl-layout": {},
        }
        checkpoint._declarations([*self.fields, agent], pages)
        self.assertEqual(
            pages["checkpoint-agent"]["declarations"]["Trick::CheckPointAgent"],
            signatures,
        )
