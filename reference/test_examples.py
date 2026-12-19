"""Compile each native model example on its own against the public headers."""

import json
import os
import re
import shlex
import shutil
import subprocess
import unittest
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import native

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
COMPILERS = {
    "C": ("CC", "clang", "cc", "c11"),
    "C++": ("CXX", "clang++", "c++", "c++17"),
}
WRAPPERS = {"load_state", "load_deriv", "load_deriv2", "unload_state"}
METHODS = {"state_in", "deriv_in", "deriv2_in", "state_out"}
C_SENTINELS = {"(double*)NULL", "(double*)0"}
CPP_SENTINELS = C_SENTINELS | {
    "nullptr",
    "(double*)nullptr",
    "static_cast<double*>(nullptr)",
    "static_cast<double*>(NULL)",
    "static_cast<double*>(0)",
}


def compiler(language):
    variable, clang, default, standard = COMPILERS[language]
    command = shlex.split(os.environ.get(variable, ""))
    if not command:
        if home := os.environ.get("LLVM_HOME"):
            command = [str(Path(home) / "bin" / clang)]
        elif shutil.which(default):
            command = [default]
        else:
            # Debian's clang-N lives alongside llvm-config-N on PATH, but
            # has its unversioned name in that installation's bin directory.
            bindir = subprocess.check_output(
                [native._llvm_config(), "--bindir"], text=True
            ).strip()
            command = [str(Path(bindir) / clang)]
    return [*command, "-x", language.lower(), f"-std={standard}"]


def native_language(page, required=False):
    if "target" in page:
        if "example" in page or "example_context" in page:
            raise ValueError("Wrapper example ignored: put it on the target method")
        return None
    context = page.get("example_context", "input.py")
    if not required and context in {"input.py", "Python · client command"}:
        return None  # test_generate compiles Python on the assembled pages.
    language, _, detail = context.partition(" · ")
    if (
        language not in COMPILERS
        or not detail.strip()
        or not page.get("example", "").strip()
    ):
        raise ValueError("Expected a native example and C · … or C++ · … context")
    return language


def check_sentinels(example, language="C++"):
    # These varargs are read as double *, which the compiler cannot check.
    sentinels = CPP_SENTINELS if language == "C++" else C_SENTINELS
    tokens = re.findall(
        r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\w+|\S""",
        example,
        re.DOTALL,
    )
    tokens = [t for t in tokens if not t.startswith(("//", "/*"))]
    # Each opening parenthesis owns its commas, even in nested calls.
    stack = []
    va_lists = set()
    for i, token in enumerate(tokens):
        if i and tokens[i - 1] == "va_list":
            va_lists.add(token)
        if token == "(":
            stack.append((tokens[i - 1] if i else "", []))
        elif token == "," and stack:
            stack[-1][1].append(i)
        elif token == ")" and stack:
            name, commas = stack.pop()
            if name not in WRAPPERS and name not in METHODS:
                continue
            last = "".join(tokens[commas[-1] + 1 : i]) if commas else ""
            if name in METHODS and len(commas) == 1:
                # On pointer-based ABIs nullptr selects (double *, va_list)
                # over (double *, ...), passing a null argument list.
                if last in va_lists:
                    continue
                if last == "nullptr":
                    raise ValueError(
                        f"{name}: cast nullptr to double * to avoid the va_list overload"
                    )
            if last not in sentinels:
                raise ValueError(
                    f"{name} must end with a null pointer, e.g. (double *)NULL"
                )


@cache
def trick_major():
    return subprocess.check_output(
        [ROOT / "bin/trick-version", "-y"],
        env={**os.environ, "TRICK_HOME": str(ROOT)},
        text=True,
    ).strip()


def check_native_example(language, example):
    """Check one standalone C or C++ snippet, raising ValueError on failure."""
    check_sentinels(example, language)
    result = subprocess.run(
        [
            *compiler(language),
            "-fsyntax-only",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-DTRICK_VER={trick_major()}",
            "-isystem",
            ROOT / "include",
            "-",
        ],
        input=example,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr)


def example_sources(root=HERE):
    # Read authored pages directly, including wrappers omitted by add_pages.
    yield root / "pages.json"
    for service in sorted(root.iterdir()):
        if service.name != "build" and service.is_dir():
            yield from sorted(service.glob("*.json"))


class NativeExamplesTest(unittest.TestCase):
    def test_native_examples(self):
        languages = set()
        for source in example_sources():
            integration_api = source.parent.name == "integration" and source.name in {
                "methods.json",
                "wrappers.json",
                "events.json",
            }
            for name, page in json.loads(source.read_text("utf-8")).items():
                if not isinstance(page, dict):
                    continue
                with self.subTest(source=str(source.relative_to(HERE)), operation=name):
                    language = native_language(
                        page,
                        required=integration_api and page.get("status") != "internal",
                    )
                    if not language:
                        continue
                    languages.add(language)
                    check_native_example(language, page["example"])
        self.assertEqual(languages, {"C", "C++"})

    def test_sources_without_wrappers_and_generated_output(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pages.json").touch()
            (root / "service").mkdir()
            (root / "service/methods.json").touch()
            (root / "build").mkdir()
            (root / "build/catalog.json").touch()
            self.assertEqual(
                list(example_sources(root)),
                [root / "pages.json", root / "service/methods.json"],
            )

    def test_compiler_selection(self):
        with (
            TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                PATH=directory,
                CC='ccache "my cc" -g',
                CXX="g++-15",
                LLVM_HOME="/llvm",
            ),
        ):
            for name in ("cc", "c++", "llvm-config-19"):
                (Path(directory) / name).touch(mode=0o755)
            self.assertEqual(compiler("C")[:3], ["ccache", "my cc", "-g"])
            self.assertEqual(compiler("C++")[0], "g++-15")
            del os.environ["CC"], os.environ["CXX"]
            self.assertEqual(compiler("C")[0], "/llvm/bin/clang")
            self.assertEqual(compiler("C++")[0], "/llvm/bin/clang++")
            del os.environ["LLVM_HOME"]
            self.assertEqual(compiler("C")[0], "cc")
            self.assertEqual(compiler("C++")[0], "c++")

    def test_versioned_llvm_without_default_compilers(self):
        with (
            TemporaryDirectory() as directory,
            patch.dict(os.environ, PATH=directory, CC="", CXX="", LLVM_HOME=""),
            patch.object(
                subprocess, "check_output", return_value="/llvm-19/bin\n"
            ) as run,
        ):
            config = Path(directory) / "llvm-config-19"
            config.touch(mode=0o755)
            self.assertEqual(compiler("C")[0], "/llvm-19/bin/clang")
            run.assert_called_once_with([config, "--bindir"], text=True)
            self.assertEqual(compiler("C++")[0], "/llvm-19/bin/clang++")

    def test_wrapper_example_is_not_published(self):
        with self.assertRaisesRegex(ValueError, "target method"):
            native_language({"target": "state_in", "example": "ignored"})

    def test_varargs_need_a_typed_sentinel_on_each_call(self):
        wrappers = ("load_state", "load_deriv", "load_deriv2", "unload_state")
        methods = (
            "solver.state_in",
            "solver.deriv_in",
            "ptr->deriv2_in",
            "ptr->state_out",
        )
        for language, calls in (("C", wrappers), ("C++", wrappers + methods)):
            for call in calls:
                for args in ("x", "x, NULL", "x, 0", "x, (void *)NULL", "x, y"):
                    with (
                        self.subTest(language=language, call=call, args=args),
                        self.assertRaisesRegex(ValueError, "must end"),
                    ):
                        check_native_example(language, f"{call}({args});")
        with self.assertRaisesRegex(ValueError, "load_state"):
            check_sentinels("load_state(x, nullptr);", "C")

    def test_nested_and_adjacent_calls(self):
        check_sentinels("""
            /* load_state(x); */ load_deriv(f(x, y), (double*) NULL);
            solver->state_out((load_state(x, nullptr), x), y, nullptr);
            log("load_deriv2(x)"); // solver.state_in(x);
        """)
        for example, name in (
            ("load_state(x); unload_state(x, nullptr);", "load_state"),
            ("load_deriv(x, nullptr); solver->deriv_in(x);", "deriv_in"),
            ("solver.state_in((load_state(x, 0), x), y, nullptr);", "load_state"),
            ("unload_state((solver.state_out(x, y, nullptr), x));", "unload_state"),
        ):
            with (
                self.subTest(example=example),
                self.assertRaisesRegex(ValueError, name),
            ):
                check_sentinels(example)

    def test_integrator_overloads(self):
        example = """
            #include "trick/Integrator.hh"
            #include "trick/integrator_c_intf.h"
            void example(Trick::Integrator &solver, double *x, double *y, va_list args) {
                solver.state_in(x, args);
                solver.deriv_in(x, static_cast<double *>(nullptr));
                solver.deriv2_in(x, y, nullptr);
                solver.state_out(x, (double *)NULL);
                load_state(x, nullptr);
            }
        """
        check_native_example("C++", example)
        with self.assertRaisesRegex(ValueError, "va_list overload"):
            check_sentinels("solver.state_in(x, nullptr);")
        for call in ("load_state(x, args)", "solver.state_in(x, y, args)"):
            with (
                self.subTest(call=call),
                self.assertRaisesRegex(ValueError, "must end"),
            ):
                check_sentinels(f"va_list args; {call};")
