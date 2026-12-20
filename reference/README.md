# Trick Reference

An offline lookup tool for simulation and model authors. Six service indexes
group operations by topic: Executive, Memory Manager, Integration, Data
Recording, Checkpoint and Restart, and Variable Server. Look up job classes
by phase, compare integrators and log formats, or find a C function by its
Python spelling.
In Inventory, follow a link to a reference page or expand an entry to
inspect declarations and source links from Trick headers, Python bindings,
or build files. Availability depends on your simulation’s build.

## Generate

Use a Git checkout, Python 3.11 or later, SWIG 4, and LLVM with Clang,
libclang, and matching `clang.cindex` Python bindings. Put `swig` on `PATH`.
Set `LLVM_HOME` to an installation prefix to select an LLVM version. Otherwise,
the generator looks for `llvm-config` and then the highest `llvm-config-N`
on `PATH`. You do not need a Trick build, a simulation, or a web server.

Choose the Python bindings for your LLVM installation:

* Homebrew LLVM ships pure Python bindings. The generator prefers the current
  Python minor, then the distribution package, then the newest available
  minor from that LLVM installation.
* On Debian or Ubuntu, install matching `llvm-N-dev`, `clang-N`, `libclang-N-dev`,
  and `python3-clang-N` packages. Use the distribution Python and replace the
  venv command below with `/usr/bin/python3 -m venv --system-site-packages .venv`
  so the environment sees the system bindings.

If Clang cannot find dependencies such as `udunits2.h`, add their include
directories to `CPATH` before generating or testing. For example, with Homebrew:

```sh
export LLVM_HOME="$(brew --prefix llvm)"
export CPATH="$(brew --prefix udunits)/include${CPATH:+:$CPATH}"
```

From the repository root, create a virtual environment, install the generator’s
Python dependencies, and build the reference:

```sh
cd reference
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python generate.py
```

Use `python -m pip install '.[dev]'` instead to include the Python development tools.
Both commands read `pyproject.toml`. Run the generator from the checkout:
it reads Trick sources, templates, and fonts directly, so you don’t need to
reinstall after editing them.

If Clang reports errors, generation can still produce a partial reference.
Check `clang_errors` in `build/coverage.json` for missing headers and other
diagnostics. The test suite and `--verify` require a clean header scan.

Open **`build/index.html`** directly. The site works offline. Without JavaScript,
you can read all the articles, including Trick internals, but you cannot
search or browse the inventory.

## Search and browse

On a narrow screen, click **Services** to show the service links. Press
Escape to close the list. **Inventory** stays visible beside **Services**.

Press `/` to focus the search field. To disable this shortcut, click **Aa**
and deselect “Use / to focus search.” Press Return, Enter, or Down Arrow
to focus the first match without opening it. With an empty search, the same
keys open Inventory and focus the first result. Use the Up and Down Arrow keys
to move through results and expanded declarations. Click **Show more** to
load another 60 results. Press Escape to close
the current disclosure or return to the search field. In the field, press
Escape to clear the query, then again to clear any filters. If you started
from an article, press Escape with the field and filters empty to return to it.

Back and Forward restore the query and filters from the URL fragment. Within
the same session, Back also restores loaded results, expanded rows, and your
scroll position.

Search recognizes pasted calls such as `trick.stop(10.0)`, include directives,
header basenames, signatures, and examples. To find other services, click
a topic under **Inventory** on the home page or type its name in the search
field, for example `monte carlo` or `distributed simulation`.
For the Variable Server, search for `trick.var_add` to find a session
command or `client.get_value` to go directly to the Python client method.
The “`input.py` namespaces” guide
explains the difference between a shortcut, a module function, and an instance.
Click **Filters** to show or hide the interface, kind, and status controls
below the search field. You can select a filter before or after typing.
Press Escape on either filter button to hide the controls and return to the
search field. Hiding the controls keeps the filters active. Click **Clear
filters** to remove them without changing your search text.

In Inventory, click “What do the kinds mean?” for definitions and examples.
Filters apply to individual spellings. For example, `Trick::DR_Always` and
`trick.DR_Always` share a page. Choose “constant (Python)” in the kind menu
to show the Python spelling. Filtered lists sort by the displayed name. If **Internals**
is turned off, a link to internal entries prompts you to show them.

Try `software frame`, `trick_sys.sched.set_software_frame`, `##include`,
`TMM_declare_var_s`, `trick_mm.mm.resize_array`, `RK4`, `IntegLoop`, `dynamic_event`,
`DRBinary`, `DR_Changes_Step`, `add_data_record_group`, `checkpoint()`,
`load_checkpoint`, `preload_checkpoint`, or `checkpoint_stl`.

## Generated files and revision

The generator also writes `build/catalog.json` (version, revision, page metadata,
entries, and coverage) and `build/coverage.json` (counts and Clang errors).
Use `-o DIR` or `--output DIR` to write all three files to another directory.
Generated files are ignored. An exact Git tag on `HEAD` takes precedence
(first in refname order). Otherwise, if the committed Trick source matches
the tip of `master`, the label shows `master` and its short hash, for example
`master (b9b0585)`. The comparison ignores `reference/` and `.github/workflows/`
and uses `origin/master` if there is no local `master`. Other builds show
only the short hash of `HEAD`. Git uses seven characters unless it needs
more to identify the commit uniquely. Source links use the full revision
on GitHub and do not reflect uncommitted edits.

To open files offline, keep the HTML in `reference/build/`. Click **Aa** and
select “Open sources in the local checkout.” GitHub links open at the cited
lines. Your browser may open a local file at the beginning or download it
instead. **Copy path** copies `file:line` for your editor, even when the
link covers a range. **Copy**
copies examples and syntax. If the browser blocks clipboard access, press
Command-C or Control-C to copy the selected text.

## Appearance

Click **Aa** in the header to adjust appearance. Theme and contrast follow
the system until you choose an override. Select
**System** in either row to follow that preference again. **Hyperlegible**
uses Atkinson Hyperlegible Next for prose and headings and Atkinson
Hyperlegible Mono for code. **System** in the typeface row uses local fonts.
The **Internals** switch controls content separately. On narrow screens, it
moves from the header to the top of the **Aa** menu.

Syntax highlighting colors common keywords, calls, numbers, strings, and
comments when you open an entry. For code blocks, use `data-language` on
`pre` with `C`, `C++`, `C/C++`, `Python`, or `S_define`. Leave formulas and other plain
text unmarked. The highlighter does not validate syntax.

The **Licenses** link in the footer opens `#licenses` in the offline HTML.
The generator includes the NASA Open Source Agreement from the repository’s
`LICENSE` and embeds the Latin WOFF2 files and SIL Open Font License notices
from `fonts/`. The default pairing is Public Sans with Source
Serif 4 headings and IBM Plex Mono code. The files come from these Fontsource
packages (normal style, `files/*-latin-*-normal.woff2`):

| Package | Version | Weight |
| --- | --- | --- |
| `@fontsource-variable/public-sans` | 5.3.1 | variable |
| `@fontsource/source-serif-4` | 5.3.2 | 700 |
| `@fontsource/ibm-plex-mono` | 5.3.2 | 400 and 700 |
| `@fontsource-variable/atkinson-hyperlegible-next` | 5.3.1 | variable |
| `@fontsource-variable/atkinson-hyperlegible-mono` | 5.3.1 | variable |

The Source Serif 4 notice comes from [Adobe](https://github.com/adobe-fonts/source-serif/blob/release/LICENSE.md).
The other notices come from each package’s `LICENSE`. No package manager
or font service is needed to use the bundled fonts.

## Development and tests

From `reference/`, activate the environment you created above and install the
development dependencies:

```sh
. .venv/bin/activate
python -m pip install '.[dev]'
```

To lint and format JavaScript and CSS, download the standalone executable
for your platform from [Biome 2.6.11](https://github.com/biomejs/biome/releases/tag/%40biomejs%2Fbiome%402.6.11).
Check its SHA-256 digest against the release, then put it on `PATH` as `biome`.
For example, on an Apple silicon Mac:

```sh
install -m 755 ~/Downloads/biome-darwin-arm64 .venv/bin/biome
biome --version
```

Run `make check` before submitting changes. The targets use the active
environment and never install tools. No JavaScript package manager is needed.

| Target | Action |
| --- | --- |
| `make check` | Run lint, formatting checks, type checks, and tests without rewriting sources. |
| `make lint` | Check Python with Ruff, Jinja templates with djLint, and JavaScript and CSS with Biome. |
| `make format` | Format Python with Ruff, JavaScript and CSS with Biome, and Jinja templates with djLint. |
| `make format-check` | Check the same files without rewriting them. |
| `make typecheck` | Run `ty check` and `ty check --python-version 3.7 probe`. |
| `make test` | Run `python -m unittest -v`, including checks on a freshly rendered site. |
| `make generate` | Write the reference to `build/`. |
| `make verify` | Generate the reference and verify it against a built Trick checkout. |

djLint formats the HTML files in `templates/`. Biome formats the JavaScript
and CSS sources, `test_browser.html`, and its own configuration (`biome.jsonc`).
Neither tool formats generated files in `build/`. Keep indentation inside
`<pre>` blocks as you want it to appear when readers copy an example.

The HTML5 test uses `html5lib` to check for parse errors with scripting
enabled and disabled. It skips if you installed only the generator dependencies.
Install Node.js to check the assembled scripts and run the search tests.

For pull requests that change `reference/` or the style workflow, CI runs
`make -C reference -k lint format-check typecheck` from the repository root.
It also runs these checks on pushes to `master` and manual CI runs. CI
verifies the standalone Biome download against the SHA-256 digest pinned in
`_style.yml`. When upgrading Biome, update the download URL and digest there,
the schema in `biome.jsonc`, and the release link above.

`pyproject.toml` pins the Python development tools. Ruff and ty target
the generator’s minimum Python version. Ruff also targets Python 3.7
for `probe/`, and the second `ty` command checks those scripts against the
same version. The only imports ty allows to be missing are `clang` in
`native.py` and `trick` in the probe scripts. LLVM and the simulation supply
those modules at runtime.

macOS CI requires `html5lib` and Node.js for `make test`, then runs
`generate.py --verify` against the built checkout. When you cite a new manual
under `docs/` or use it as a source, add its path to the shared trigger list
in `.github/workflows/ci.yml` so that edits to the manual alone run CI.

Tests compile native examples with warnings enabled and the checkout’s
`TRICK_VER`. Set `CC` and `CXX` to override the compilers. Otherwise the tests use
Clang from `LLVM_HOME` when set, or `cc` and `c++` from `PATH`. If a default
compiler is missing, the tests look for Clang in the directory reported by
`llvm-config --bindir` (including versioned `llvm-config-N`). CI installs Node.js
for the script and search tests. The site itself has no Node.js dependency.

To check navigation, focus, and narrow layouts in a browser, generate the site,
then run `python3 -m http.server --bind 127.0.0.1 --directory reference 8764`
from the repository root. Open `http://127.0.0.1:8764/test_browser.html`.
Only this test needs a server so its iframe can access the generated page.

## Check Python against a running simulation

The optional `--verify` pass requires a built checkout, not an unrelated
installation on `PATH`. From the root, with the generator dependencies available:

```sh
./configure
make no_dp
python3 reference/generate.py --verify
```

The `--verify` pass builds `probe/S_define` with this checkout’s `bin/trick-CP`
in a temporary directory. Trick runs the probe scripts with its configured
Python interpreter, not the generator’s virtual environment. The input file compares the
software frame as seen by both interfaces and requests a timed stop. It also
allocates an array, checks its size, resizes it, clears it without removing
the registration, and deletes it. The generator compares `dir()` results for
each service’s class, default instance, module functions, and shortcuts.
For Integration, it checks the indexed Python paths, advances a two-state
model with RK4, and exercises the regula falsi estimator separately.

Data Recording samples the same model. The generator reads the CSV and TRK
files back from the run directory and checks the units and sample values
before removing the temporary simulation.
For an HDF5-enabled build, put `h5dump` on `PATH` to check the three HDF5
datasets too. Without `h5dump`, the probe requires a nonempty HDF5 file but
reports the skipped readback. `recording_probe.py` reads the specific probe
schema, not arbitrary user logs.

The probe saves a checkpoint at 0.125 s and continues to 0.25 s. A second
process runs `probe/restart.py`, loads that file during input, checks the
restored model before further integration, and writes a separate `motion_only`
selection. The generator compares the two final states and checks hook order,
the selection, and both sets of recording files. All files are temporary.

The probe checks the Variable Server’s initial flags and listener tag without
allowing client connections. It assigns 125 cm to `motion.position`, checks
that `trick.var_get` reads 1.25 m, and restores the initial position before
integration. The generator inspects the external Python client separately.
The probe does not test network traffic.

Find binding counts, missing names, and simulation results in `coverage.json`
under `runtime` (Executive),
`memory_runtime`, `integration_runtime`, `recording_runtime`, `checkpoint_runtime`,
and `variable_server_runtime`.
Generation fails if the build, run, or behavioral checks fail. The generator
reports name differences without failing because generated symbols and
conditional aliases vary by build. macOS CI also requires HDF5 readback
before and after restart and checks for missing Python bindings. It allows
the conditional `trick_sys.sched.add_range` shortcut and native-only integrator
bindings to be absent in the ER7 build.

The recording and restart tables show expected results from
the same model used to check the logs. Running `--verify` does not change
the HTML or search index.

## Coverage baseline

Baseline: Trick `b9b0585`, macOS arm64, LLVM 23.1.7,
SWIG 4.5.1, native integrators, and HDF5 enabled for SWIG. Clang reported
no errors with the UDUNITS include directory on `CPATH`.

| Interface | Records | With descriptions |
| --- | ---: | ---: |
| C | 613 | 200 |
| C++ | 2756 | 1852 |
| C/C++ (shared declarations and headers) | 857 | 501 |
| Python | 3177 | 1982 |
| S_define | 155 | 32 |
| Model | 23 | 1 |
| Build | 122 | 33 |
| **Total** | **7703** | **4601** |

With **Internals** turned on, grouping related bindings produces **3677
search results**. The inventory includes 236 current header
paths, 217 macros, 51 job classes, 21 default objects, 38 default object
members, and 22 conditional switches. **Of the 7703 records, 3102 lack a
description.** The catalog can reuse a native description for a matching
Python proxy when all overloads agree. A description does not imply a
review of the binding’s behavior.

The 127 Executive operations cover 123 distinct public method names in
`Executive.hh` and 84 free functions in `exec_proto.h` and `exec_proto.hh`.
Of those helpers, 80 share a method’s page and 4 have separate behavior. In particular,
the global `exec_terminate` and `Trick::Executive::exec_terminate` differ.
The index also covers 14 Executive job queues/classes, the two special jobs
`instrumentation` and `malfunction`, and 18 default scheduled classes. The
displayed order comes from the `trick-CP` parser, not a timing trace.

The 74 Memory Manager operations cover 71 public method names and 50 C
functions, 47 of which share a method’s page. The C `io_get_fixed_truncated_size`
stub is separate from the C++ implementation. The service also documents
allocation macros, declaration syntax, type and error codes, `ALLOC_INFO`,
and `REF2`. These pages use the same **Internals** switch.

Integration covers 34 operations, the five integration job classes, five loop
and scheduler classes, all 10 built-in techniques, and the `User_Defined`
selector. `integrate()` is a C call; the `integrate` directive is the older
spelling of `IntegLoop`. The loop’s `getIntegrator` installs a default
integrator, unlike the free factory. The native scan is the baseline for
algorithm declarations. ER7 behavior is described separately.

In both native and ER7 builds, the probe started at rest at 0 m and accelerated
at 2 m/s² for two 0.125 s cycles. It checked the eight RK4 passes, final position
of 0.0625 m, and final velocity of 0.5 m/s. The estimator check bracketed an increasing crossing
at 0.125 s; it did not exercise a scheduled event search. The native build
exposed 194 indexed integration names. ER7 exposed 189: `load_state_element`,
`Integrator.state_origin`, and three ABM history fields are native-only.
In the native build, `motion_loop.getIntegrator(trick.Runge_Kutta_4, 2)`
returned a Python proxy whose `get_Integrator_type()` reported 0 (Euler).
`trick.get_integ_type()` reported 5 (RK4), consistent with the eight passes.

Data Recording covers 35 `DataRecordGroup` and 26 `DataRecordDispatcher`
operations, including all 16 free functions on their corresponding dispatcher
pages. The three format pages cover the concrete classes. The modes page
compares eight frequency and buffering constants. Turn on **Internals** for the five
`DR_Type` values used for job setup. The baseline probe
observed all 199 indexed recording paths. ASCII, binary, and HDF5 readback
matched the analytical solution at 0, 0.125, and 0.25 s. A separate CSV group
checked velocity every 0.0625 s with `DR_Changes_Step` and `DR_Ring_Buffer`;
it produced three before/after pairs, including the initial pair.

Checkpoint and Restart covers 22 distinct `CheckPointRestart` method names
and 18 free functions in 27 operation pages, plus the default instance,
four job hooks, Classic syntax, checkpoint agents, and STL helpers. The default
`trick.checkpoint` and `trick.load_checkpoint` shortcuts expose the overloads
of the bound methods, not just the single-argument C wrappers. The baseline
probe observed all 117 indexed Python paths. A fresh process restored position
0.015625 m and velocity 0.25 m/s after four passes. After four more passes the model
matched the uninterrupted run. The redirected CSV, TRK, and HDF5 logs each
contained only the 0.25 s row. The step group began a new pair at 0.1875 s.

Variable Server covers 49 `VariableServer` method names and 60 free functions
in 96 operation pages. The default view shows 71 operations. Turn on
**Internals** for the other 25 and the session, thread, and reference classes.
The baseline check found all 292 indexed Python paths in the simulation and
all 39 names in the external Python client. The experimental JSON Variable
Server remains in Inventory.

On this baseline, the probe (Python 3.11.18) observed all 196 expected Memory
Manager paths and 334 of 335 Executive paths.
`trick_sys.sched.add_range` is conditional in `shortcuts.py` and absent
from this build. `trick.exec_collect_init` is generated by `trick-CP` rather
than the static SWIG bindings for simulation services. Visibility does not establish
that a method is appropriate to call or that every overload was exercised.

## What is counted

The generator scans and groups entries as follows:

* `native.py` parses the `include/trick` headers with libclang as C11 and
  C++17, excluding `compat`, `Mock`, and `swig` subdirectories.
  Includes are aggregated, so include order, host macros, missing dependencies,
  and error recovery can affect coverage. `clang_errors` records parsing
  errors. Public access does not imply linkability or support.
* `bindings.py` uses SWIG to generate temporary Python proxies for
  `sim_services`, `swig_double`, `swig_int`, and `swig_ref`. It reads their
  syntax trees, plus the checked-in shortcuts, helpers, and external Python
  client for the Variable Server. Trick imports the three helper modules
  after `sim_services`. For example, `trick.swig_double` is a module, not
  the class `trick.swig_double.swig_double`. Turn on **Internals** to find
  these classes. The scanner matches proxies to source locations heuristically; proxies
  without a matching source are omitted. It reads simple object declarations
  from `default_trick_sys.sm` and associates methods with instance paths.
  Objects and members appear under both `S_define` and Python. In `input.py`,
  use the object name directly, for example `trick_message.mcout`.
  The scan does not evaluate every guard or load generated simulation modules.
* `language.py` reads selected scheduler registrations, `trick-CP` and its Perl
  parser, the build guide, model metadata, ICG sources, and makefiles. The
  Build inventory includes `trick-CP`, `trick-gte`, `trick-config`, and
  `trick-ICG`. A variable with the same name in the environment and a makefile
  has one result with both declarations. The generator does
  not evaluate make or attempt to parse arbitrary user-written `S_define` files.
* `generate.py` groups native callables by interface and qualified name.
  Clang’s canonical declaration pairs definitions with forward declarations.
  `overloads` retains separate signatures and source links within a result.
  Other interfaces merge by interface/kind/name and keep additional source
  locations. Records include `scope` (`trick`), `interface`, `kind`,
  `name`, `source`, one-based `line`, and `status`. Optional fields include
  `aliases`, `signature`, `summary`, `requires`, `page`, and extra evidence.
  The status filter displays `reviewed` as **Reference page** and
  `unreviewed` as **Inventory only**. These values describe documentation
  coverage, not support. Other records can have
  a different status such as `internal` or `deprecated`. The **Internals** switch
  shows internal Trick entries across the index, search, Inventory, and related
  links. The switch is off by default. **Internals** and appearance preferences persist
  across reloads when browser storage is available.
* For header-backed proxies, the catalog uses Clang’s qualified declarations
  to refine the source locations. Unambiguous native and Python spellings share
  one search result, as do explicit module shortcuts. The interface filter
  still uses each spelling’s evidence. Ambiguous matches stay separate.
* On the first search, `article-text.js` reads the authored article bodies.
  It skips internal blocks, navigation, and copy buttons. Inline tags such
  as `wbr` do not split identifiers. The HTML does not store a second
  copy of each article’s text in the search data.
* The search index presents confirmed wrapper families under the C++ method
  name, followed by the C function, Python method, and Python function. It
  links 182 operations in this baseline. Automatic linking requires a matching
  `@copydoc` or `@copybrief` and a single call to that Trick method in the
  wrapper body. Each service’s `wrappers.json` supplies additional reviewed
  relationships and notes where helper behavior differs.

The reference does not cover all optional configurations, runtime
commands, wire protocols, generated files, or libraries outside the scanned
headers. Per-simulation catalogs are out of scope for this first pass.

## Add a reference entry

Write for simulation authors. Keep details that affect model code, configuration,
checks, or expected results on the default page. For example, explain when a
restart can delete logs and how to keep them.
Put framework debugging details on a page with `"status": "internal"` and
move the corresponding aliases and inventory records there too. A collapsed
section on a public page still appears in search. Keep verification reports
in `coverage.json` or this README; show the example and its expected output
in the reference. Check extracted descriptions in the rendered page as well
as the authored text. `native.py` filters maintenance notes and supplies
reviewed summaries where the header comment would mislead readers.

Use imperatives for instructions (“Pass a positive period”) and the indicative
for Trick’s behavior (“The session sends a reply”). Start `returns` with the
value itself (“0 on success”). Use U.S. spelling, serial commas, and
uncontracted prose. Use lowercase after a colon in running text unless the
next word is a proper name or a literal with its own capitalization. Keep
JSON prose plain. Separate paragraphs in `operation` on function pages with
`\n\n`. The `prose` filter formats recognizable identifiers such as
`trick.stop()` and `job_name`. Qualify ambiguous names (`error.name`), and
use straight double quotes for string literals (`"time"`). In HTML,
wrap literal names in `<code>` inside links.

For the Executive, edit `executive/accessors.json` or `executive/operations.json`.
For the Memory Manager, edit `memory/allocation.json` or `memory/services.json`.
For Integration, use `integration/methods.json` and `integration/events.json`
for operations and `algorithms.json`, `loops.json`, and `jobs.json` in that
directory for the corresponding techniques, classes, and execution phases.
For Variable Server, use `variable-server/methods.json` for server methods,
`commands.json` for variable access and session commands, and `client.json`
for the external Python API. Set `example_context` to `Python · client command`
for Python code sent through a connection rather than run in `input.py`.
Use `wrappers.json` for a service’s free functions and `parameters.json` for
argument descriptions. Include an implementation source range. A specific
operation can override argument descriptions with `meanings`. Include the
usual call site or ordering constraint in `call_phase` as a timing phrase
without a final period. Put additional instructions in `operation`. For the
Executive, Memory Manager, Data Recording, and Checkpoint and Restart,
`phases.py` also supplies shared timing phrases when `call_phase` is absent.
Examples default to `input.py`; for native Integration examples set
`example_context` to `C · …` or `C++ · …` and provide a compilable snippet.
For an additional C++ example next to an operation’s caution, use `cpp_example`.
In HTML templates, add `data-example` to complete examples, such as
`<pre data-language="Python" data-example>`. Use `C/C++` to compile the same
example in both languages. For copyable text outside those languages, use
`data-copy` with a description, such as `<pre data-copy="Shell command">`.
Tests check the rendered text of `data-example` blocks, including code
split across inline tags. Python is syntax-checked, not executed. Native
snippets compile independently. End variadic integrator address lists with
`(double *)NULL` or, in C++, `static_cast<double *>(nullptr)`. A bare
`nullptr` as the second argument of an integrator method can select the
`va_list` overload.

`operations.py` checks method and helper coverage against Clang, joins available SWIG spellings,
and derives signatures, parameter types, and enum values. `executive/jobs.json`
describes job classes grouped by phase.

For other pages, add the canonical spelling (the C++ method for a wrapped operation),
alternate spellings, related slugs, and sources
to `pages.json`. Write `templates/<slug>.html` as a Jinja fragment. The slug
is the stable fragment identifier in `index.html`. Keep different language
spellings on one page when the operation is the same; describe differences
such as C wrapper error returns explicitly. Regenerate, check the source
links, and run the tests above.
