// Executed with the real catalog and the site's lookup.js by test_generate.py.
const assert = require('node:assert/strict');
const { groups, pages, bodies } = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
for (const [slug, body] of Object.entries(bodies)) pages[slug].prose = articleText(body);
assert(pages.checkpoint.prose.includes('motion_loop.getIntegrator(trick.Runge_Kutta_4, 2)'));
const index = buildIndex(groups, pages);
const find = (query, filters = [], internal = false) => lookup(index, query, filters, internal);
for (const [query, slug] of Object.entries({
  stop: 'executive-stop',
  'stop()': 'executive-stop',
  'trick.stop(10.0)': 'executive-stop',
  freeze: 'executive-freeze',
  'freeze()': 'executive-freeze',
  Freeze: 'sim-mode',
  SimObject: 'sim-object',
  sim_object: 'sim-object',
  trick_sys: 'trick_sys.sched',
  'checkpoint()': 'checkpoint-checkpoint',
  load_state: 'integration-state_in',
  'integrate()': 'integration-integrate',
  'trick_mm.mm': 'trick_mm.mm',
  'input.py': 'input-names',
  '##include': 'include',
  job_class_order: 'job-class-order',
  'trick.data_record_cpu_set': 'trick_data_record.drd',
  '##include "ball/L2/include/ball_state.h"': 'include',
  '##include <sstream>': 'include',
  '##include "trick/Executive.hh"': 'include',
  '#include "trick/Executive.hh"': 'executive',
  '#include <vector>': 'checkpoint-stl',
  'Executive.hh': 'executive',
  'exec_proto.h': 'executive',
  'S_source.hh': 'include',
  'SimObject.hh': 'sim-object',
  '#include "trick/SimObject.hh"': 'sim-object',
  '*samples': 'memory-macros',
  '*ref': 'memory-reference',
  'trick.set_software_frame': 'exec_set_software_frame',
  'trick.add_variable': 'recording-add_variable',
  'add variable': 'recording-add_variable',
  addVariable: 'recording-add_variable',
  'declare var': 'memory-declare_var',
  declareVar: 'memory-declare_var',
  'sim time': 'executive-get_sim_time',
  pthread_t: 'executive-get_pthread_id',
  'trick.get_sim_time': 'executive-get_sim_time',
  'trick.get_software_frame': 'executive-get_software_frame',
  'trick.set_cycle': 'recording-set_cycle',
  'trick.declare_var': 'memory-declare_var',
  Ascii: 'DRAscii',
  Binary: 'DRBinary',
  'HDF 5': 'DRHDF5',
  register_group: 'DRBinary',
  '20.16g': 'DRAscii',
  '20.8g': 'DRAscii',
  'std::vector': 'checkpoint-stl',
  'trick_vs.vs': 'trick_vs.vs',
  'trick.var_get("motion.position")': 'trick_vs.vs',
  'trick.var_add("motion.position", "cm")': 'global-var_add',
  'trick.var_set("motion.position", 125.0, "cm")': 'global-var_set',
  'var_exists()': 'global-var_exists',
  TMM_var_exists: 'memory-var_exists',
  'trick.var_server_log_on': 'global-var_server_log_on',
  'trick.set_var_server_log_on': 'variable-server-set_var_server_log_on',
  'trick.VariableServer': 'variable-server',
  'trick.variable_server.VariableServer': 'variable-server-client',
  'client.get_value("motion.position")': 'variable-server-client',
  VS_COPY_SCHEDULED: 'variable-server-modes',
  'trick.VS_SEND_ONCE': 'variable-server-messages',
  '#include "trick/variable_server_proto.h"': 'variable-server',
}))
  assert.equal(find(query).matches[0]?.slug, slug, query);
{
  const python = [{ id: 'interface', value: 'Python' }];
  for (const [query, anchor] of Object.entries({
    'VariableServer.CopyMode': 'VariableServer.CopyMode',
    'variableserver.copymode': 'VariableServer.CopyMode',
    'VariableServer.Channel': 'VariableServer.Channel',
    'Message.Indicator': 'Message.Indicator',
    'Variable.value': 'Variable.value',
    variableservererror: 'VariableServerError',
    'vs.GET_VALUE()': 'VariableServer.get_value',
    'client.get_value("motion.position")': 'VariableServer.get_value',
    'trick.variable_server.VariableServer.GET_VALUE': 'VariableServer.get_value',
  })) {
    for (const filters of [[], python]) {
      const entry = find(query, filters).matches[0];
      assert.equal(entry?.slug, 'variable-server-client', query);
      const { records, member } = resultRecords(entry, filters, query);
      assert.equal(member?.anchor, anchor, query);
      assert(records.includes(member), query);
    }
  }
  const client = find('trick.variable_server').matches[0];
  for (const query of ['trick.variable_server', 'variable server', 'sampling thread', 'vs.get']) {
    assert.equal(resultRecords(client, [], query).member, undefined, query);
    assert.equal(resultRecords(client, python, query).member, undefined, query);
  }
  const methods = [{ id: 'kind', value: 'method' }];
  const row = resultRecords(client, methods, 'VariableServer.Channel');
  assert.equal(row.member, undefined);
  assert(row.records.length && row.records.every(r => r.kind === 'method'));
  assert.equal(find('VariableServer').matches[0].slug, 'variable-server');
  assert.equal(resultRecords(client, [], 'variable server').representative, undefined);
}
assert(find('Trick::VariableServerSession::var_add').hiddenExact);
assert.equal(
  find('Trick::VariableServerSession::var_add', [], true).matches[0].slug,
  'variable-server-internals'
);
for (const [query, name] of [
  ['--', '--'],
  ['trick_units(m)', 'trick_units'],
  ['ICG: (No)', 'ICG'],
]) {
  assert.equal(find(query).matches[0]?.name, name, query);
}
// Test actual bindings rather than the spelling chosen for the row title.
function nearTop(query, limit, ...names) {
  const rows = find(query)
    .matches.slice(0, limit)
    .flatMap(e => e.group);
  for (const name of names) {
    assert(
      rows.some(r => r.name === name),
      `${query}: expected ${name} in the first ${limit}`
    );
  }
}
for (const query of ['variable server', 'var_server', 'VariableServer']) {
  nearTop(
    query,
    3,
    'Trick::VariableServer',
    'trick.var_allow_connections',
    'trick.variable_server.VariableServer'
  );
  nearTop(query, 8, 'var_server_set_enabled', 'var_add');
}
for (const query of ['Monte Carlo', 'montecarlo', 'monte_carlo']) {
  nearTop(query, 6, 'Trick::MonteCarlo', 'MonteCarloMaster', 'mc_set_enabled', 'mc_set_num_runs');
}
nearTop('monte carlo runs', 5, 'mc_get_num_runs');
nearTop('events', 4, 'trick.new_event', 'trick.add_event', 'dynamic_event', 'REGULA_FALSI');
nearTop('input events', 3, 'trick.new_event', 'trick.add_event', 'Trick::IPPythonEvent');
for (const query of ['Input events', 'Python events']) {
  for (const language of [undefined, 'Python', 'C++']) {
    const { matches, filters } = find(
      query,
      language ? [{ id: 'interface', value: language }] : []
    );
    for (const name of ['new_event', 'add_event', 'add_read']) {
      const entry = matches.find(e => e.group.some(r => r.name === `trick.${name}`));
      const { records, representative } = resultRecords(entry, filters, query);
      assert.equal(
        representative?.name,
        language === 'C++' ? `ippython_${name}` : `trick.${name}`,
        query
      );
      assert.deepEqual(
        records,
        entry.group.filter(r => !language || r.interface === language)
      );
      assert(records.includes(representative));
      assert(!entry.spellings.has(query) && !entry.spellings.has(query.toLowerCase()));
    }
  }
}
for (const [query, expected] of [
  ['real time', 'real_time_enable'],
  ['ippython_new_event', 'ippython_new_event'],
  ['Trick::RealtimeSync::enable()', 'Trick::RealtimeSync::enable'],
]) {
  const entry = find(query).matches[0];
  const { representative } = resultRecords(entry, [], query);
  assert.equal(representative?.name || entry.name, expected, query);
}
nearTop('integration events', 2, 'dynamic_event', 'REGULA_FALSI');
nearTop(
  'messages',
  4,
  'message_publish',
  'message_subscribe',
  'open_custom_message_file',
  'send_hs'
);
nearTop('send_hs', 2, 'send_hs', 'Trick::MessageHSFile');
for (const query of ['real time', 'realtime', 'real_time', 'real-time']) {
  nearTop(query, 3, 'real_time_enable', 'real_time_disable', 'Trick::RealtimeSync');
}
nearTop('units', 3, 'trick_units', 'trick.attach_units', 'convert_units');
nearTop('unit conversion', 3, 'convert_units', 'conv_fn_s');
nearTop('master slave', 3, 'trick_master_slave.master', 'trick_master_slave.slave');
for (const [label, query] of [
  ['Distributed simulation', 'master slave'],
  ['Status messages', 'messages'],
]) {
  for (const filters of [[], [{ id: 'interface', value: 'Python' }]]) {
    const names = text => find(text, filters).matches.map(entry => entry.name);
    assert.deepEqual(names(label), names(query), label);
  }
}
assert.equal(
  find('mcout', [{ id: 'interface', value: 'Python' }]).matches[0]?.name,
  'trick_message.mcout'
);
for (const [name, args] of Object.entries({
  var_allow_connections: '',
  var_server_set_enabled: '1',
  new_event: '"check"',
  add_event: 'event',
  send_hs: 'None, "ready"',
  message_subscribe: 'trick_message.mcout',
  open_custom_message_file: '"log", "custom"',
  real_time_enable: '',
})) {
  nearTop(name, 1, `trick.${name}`);
  nearTop(`trick.${name}(${args})`, 1, `trick.${name}`);
}
const enable = find('trick.var_server_set_enabled(1)').matches[0];
assert.match(enable.literal, /alone does not allow connections/i);
assert.doesNotMatch(enable.literal, /enable \(default\)/i);
assert.match(find('send_hs').matches[0].literal, /level 0/i);
assert.match(
  find('send_hs').matches[0].group.find(r => r.name === 'trick.send_hs').summary,
  /level 0/i
);
assert.match(find('open_custom_message_file').matches[0].literal, /-1.*automatically/);

// Context belongs to topic searches only, not aliases, call or include syntax.
{
  const source = 'include/trick/FileReader.hh';
  const declared = searchEntry([{ name: 'poll', source }]);
  const reviewed = searchEntry([{ name: 'poll', source, status: 'reviewed' }]);
  const other = searchEntry([{ name: 'poll', source: 'include/trick/FileReaderExtras.hh' }]);
  const entries = [other, reviewed, declared];
  for (const query of ['file reader', 'file reader poll']) {
    assert.deepEqual(lookup(entries, query, [], false).matches, [declared], query);
  }
  for (const query of [
    'h',
    'hh',
    'include',
    'trick',
    'read',
    'reader',
    'file_reader_poll',
    'FileReader()',
    'FileReader.poll',
    'FileReader.hh',
    '#include "trick/FileReader.hh"',
  ]) {
    assert.equal(lookup(entries, query, [], false).matches.length, 0, query);
  }
  const allow = find('var_allow_connections').matches[0];
  assert(!allow.spellings.has('var_server'));
  assert(!find('trick.var_server()').matches.includes(allow));
  assert(!find('var_server', [{ id: 'interface', value: 'C' }]).matches.includes(allow));
}
for (const name of ['trick_message.mcout', 'trick_cpr.cpr', 'trick_sys.sched']) {
  const row = find(name, [{ id: 'interface', value: 'Python' }]).matches[0];
  assert(
    row.group.some(r => r.interface === 'Python' && r.name === name),
    name
  );
  assert(
    row.group.some(r => r.interface === 'S_define' && r.name === name),
    name
  );
}
assert.equal(find('DTR').matches[0]?.name, 'DTR');
assert(!find('DTR').matches.some(e => e.name.includes('ThreadTrigger')));
for (const query of ['job_class', 'job class']) {
  assert.equal(find(query).matches[0]?.name, '<job_class>', query);
}
for (const query of ['C<#>', 'P<#>']) {
  assert.deepEqual(
    find(query).matches.map(e => e.name),
    [query]
  );
}
for (const prefix of ['#', '##']) {
  const matches = find(prefix).matches;
  assert(matches.length && matches.every(e => e.names.some(s => s.startsWith(prefix))), prefix);
}
// A phrase in one short name or alias beats words scattered across aliases.
const scattered = searchEntry([{ name: 'add_change_variable', aliases: ['add', 'variable'] }]);
const split = searchEntry([{ name: 'A', aliases: ['add_item', 'variable_name'] }]);
const alias = searchEntry([{ name: 'B', aliases: ['Owner::canAddVariableNow'] }]);
const primary = searchEntry([{ name: 'Worker::addVariable' }]);
for (const query of ['add variable', 'add_variable']) {
  const entries = [scattered, split, alias, primary];
  assert.deepEqual(lookup(entries, query, [], false).matches.slice(0, 2), [primary, alias], query);
}
assert(!find('read').matches.some(e => /get_num_threads|set_thread$/.test(e.name)));
assert(
  find('read')
    .matches.slice(0, 15)
    .some(e => e.spellings.has('trick.add_read'))
);
assert(!find('dt').matches.some(e => /sendto|DLL_AddTail/.test(e.name)));
assert.equal(find('#include "sim_objects/default_trick_sys.sm"').matches[0].name, '#include');
assert.equal(find('*io').matches[0].name, '*io');
assert(!index.some(e => e.short.includes('hh')));
assert(!index.some(e => e.short.includes('csv') && e.spellings.has('.csv')));
assert(!find('hh').hiddenExact);
assert.equal(find('loopfreeze', [], true).matches.length, 0);
assert(find('Executive::software_frame').matches.some(e => e.slug === 'exec_set_software_frame'));
assert.deepEqual(
  find('MemoryManager::alloc_info')
    .matches.slice(0, 2)
    .map(e => e.slug),
  ['memory-get_alloc_info_at', 'memory-get_alloc_info_of']
);
for (const method of ['Runge_Kutta_4', 'Euler']) {
  const call = `motion_loop.getIntegrator(trick.${method}, 2)`;
  assert.deepEqual(
    find(call)
      .matches.slice(0, 2)
      .map(e => e.slug),
    ['integration-loop', `algorithm-${method}`],
    call
  );
}
for (const language of ['C++', 'C/C++']) {
  const { matches, filters } = find(language);
  const names = matches.map(e => resultRecords(e, filters, language).representative.name);
  assert(
    matches.length && matches.every(e => e.group.some(r => r.interface === language)),
    language
  );
  assert.deepEqual(
    names,
    [...names].sort((a, b) => a.localeCompare(b)),
    language
  );
}
assert.deepEqual(
  find('-O2').matches.map(e => e.name),
  ['TRICK_CFLAGS', 'TRICK_CXXFLAGS']
);
for (const query of ['-8', '*p']) {
  assert.equal(find(query).matches.length, 0, query);
}
assert.deepEqual(
  find('-Wall').matches.map(e => e.name),
  ['TRICK_CFLAGS', 'TRICK_CXXFLAGS']
);
assert.deepEqual(
  find('-g').matches.map(e => e.name),
  ['--debug', 'TRICK_CFLAGS', 'TRICK_CXXFLAGS']
);
assert.equal(find('-fPIC').matches[0]?.name, 'TRICKIFY_BUILD_TYPE');
assert.equal(find('#define').matches[0]?.slug, 'include');
assert.equal(find('-C').matches[0]?.name, '--directory');
assert(!find('-c').matches.some(e => e.name === '--directory'));
assert.equal(find('--HELP').matches[0]?.name, '--help');
assert.equal(find('--Debug').matches[0]?.name, '--debug');
// Require both token boundaries and the actual prefix, including in signatures.
for (const [query, distractors] of [
  ['-O2', 'O2 -O20 --O2'],
  ['-Wall', 'wall --Wall'],
  ['-8', 'UTF-8 3-8'],
  ['--version', 'version --version-info'],
  ['--no-python', '--no-python3'],
  ['-fPIC', 'fPIC -fPIC2'],
  ['#define', '##define #defined'],
  ['*p', '--no-python **p x*p *ptr'],
  ['**io', '*io ***io **io_size'],
]) {
  const prose = searchEntry([{ name: 'example' }], null, `Use "${query}".`);
  const signature = searchEntry([{ name: 'syntax', signature: `(${query})` }]);
  const other = searchEntry([{ name: query.replace(/^[#*-]+/, ''), summary: distractors }]);
  assert.deepEqual(
    lookup([other, prose, signature], query, [], false).matches,
    [prose, signature],
    query
  );
}
const symbols = [
  'operator()',
  'operator=',
  'operator[]',
  'operator==',
  'operator<<',
  'operator/',
  'operator/=',
];
const operators = symbols.map(op => searchEntry([{ name: `Thing::${op}` }]));
for (const op of symbols) {
  const matches = find(op).matches;
  if (op === 'operator()') assert(matches.length);
  assert(
    matches.every(e => e.short.includes(op)),
    op
  );
  const spaced = op.replace('operator', 'operator ');
  assert.deepEqual(find(spaced).matches, matches, spaced);
  for (const query of [op, spaced, `Thing::${spaced}`]) {
    assert.deepEqual(
      lookup(operators, query, [], false).matches.map(e => e.name),
      [`Thing::${op}`],
      query
    );
  }
}
for (const [query, op] of [
  ['operator ( )', 'operator()'],
  ['operator [ ]', 'operator[]'],
]) {
  assert.deepEqual(
    lookup(operators, query, [], false).matches.map(e => e.name),
    [`Thing::${op}`],
    query
  );
}
assert(find('call_initialization').hiddenExact);
for (const query of [
  'exec_collect_init',
  'write_sched_queue',
  'Trick::SimObject::call_function',
  'top.cvar',
  'Trick::ALLOC_INFO_MAP',
  'ADDRESS_OPERAND',
  'AO_DEREFERENCE',
  'trick_curr_integ',
  'INTEG_ALLOC',
  'Trick::Integrator::state_ws',
  'DR_Type_FrameLogDataRecord',
  'trick.DataRecordGroup.writer_buff',
  'trick.drd_writer_thread',
  'trick_data_record.drd.drd_writer_thread.cpu_set',
  'the_cpr',
  'checkpoint_stl_name_encode',
  'trick.VarWriteStdio',
  'trick.new_cvar_list',
  'trick.combine_cvars',
  'trick.noswig_excepthook',
  'trick.swig_double.swig_double',
  'trick.swig_int.swig_int.units',
  'trick.swig_ref.swig_ref',
]) {
  assert(find(query).hiddenExact, query);
  assert(find(query, [], true).matches[0]?.internal, query);
}
assert.equal(find('trick.drd_writer_thread').matches.length, 0);
assert(!index.some(e => /\b(?:FIXME|TODO|names observed|not in probe)\b/i.test(e.literal)));
assert(find('freeze_loop').hiddenExact);
assert(find('~Executive').hiddenExact);
assert.equal(find('~Executive').matches.length, 0);
assert.equal(find('~Executive', [], true).matches[0].slug, 'executive-~Executive');
assert.equal(find('Executive()', [], true).matches[0].slug, 'executive-Executive');
assert.equal(find('Executive::Executive', [], true).matches[0].slug, 'executive-Executive');
for (const query of ['Executive', 'checkpoint', 'shutdown', 'init']) {
  const { hidden, hiddenExact } = find(query);
  assert(hidden && !hiddenExact, query);
}
const hiddenName = searchEntry([{ name: 'run', status: 'internal' }]);
const publicShort = searchEntry([{ name: 'Worker::run' }]);
assert(lookup([publicShort, hiddenName], 'run', [], false).hiddenExact);
assert(!lookup([hiddenName, searchEntry([{ name: 'run' }])], 'run', [], false).hiddenExact);
assert.equal(
  find('call_initialization', [], true).matches[0].slug,
  'executive-call_initialization'
);
const filter = [{ id: 'interface', value: 'S_define' }];
assert.equal(find('freeze', filter).matches[0].slug, 'job-freeze');
for (const id of ['interface', 'kind', 'status']) {
  for (const value of new Set(groups.flat().map(r => r[id]))) {
    const { matches, filters } = find('', [{ id, value }], true);
    assert(matches.length, value);
    let previous = '';
    for (const entry of matches) {
      const { records, representative } = resultRecords(entry, filters, '');
      assert(records.includes(representative), entry.name);
      assert(
        records.every(r => matchesFilters(r, filters)),
        entry.name
      );
      assert(
        previous.localeCompare(representative.name) <= 0,
        `${value}: ${previous} before ${representative.name}`
      );
      previous = representative.name;
    }
  }
}
for (const [query, kind, expected] of [
  ['#include "trick/Executive.hh"', 'header', 'trick/Executive.hh'],
  ['trick.checkpoint(0.1)', 'function', 'trick.checkpoint'],
  ['DR Changes Step', 'constant', 'trick.DR_Changes_Step'],
]) {
  const { matches, filters } = find(query, [{ id: 'kind', value: kind }]);
  const row = resultRecords(matches[0], filters, query);
  assert.equal(row.representative.name, expected, query);
}
for (const [query, requirement] of [
  ['trick.DRHDF5', 'HDF5'],
  ['load_state_element', 'Native integrators'],
  ['trick.ABM_Integrator.counter', 'Native integrators'],
  ['ABM_Method', undefined],
]) {
  const records = find(query).matches[0].group;
  const label = requirementLabel(records, undefined, query);
  assert(requirement ? label?.startsWith(requirement) : !label, query);
}
assert.equal(find('C++', [{ id: 'interface', value: 'Python' }]).matches.length, 0);
const mixed = searchEntry([{ name: 'mixed', overloads: [{ status: 'deprecated' }, {}] }]);
assert.equal(lookup([mixed], '', [{ id: 'status', value: 'deprecated' }], false).matches.length, 1);

// Include lookup uses header spellings, not unrelated members named "list".
{
  for (const header of [
    'array',
    'deque',
    'list',
    'map',
    'queue',
    'set',
    'stack',
    'utility',
    'vector',
    'forward_list',
    'unordered_map',
    'unordered_set',
  ]) {
    for (const query of [`<${header}>`, `#include <${header}>`]) {
      assert.equal(find(query).matches[0]?.slug, 'checkpoint-stl', query);
    }
  }
  assert.deepEqual(
    find('#include <list>', [], true).matches.map(e => e.slug || e.name),
    ['checkpoint-stl', '#include']
  );
  for (const query of [
    'unordered_map',
    'std::unordered_map',
    'std::unordered_multimap',
    'std::unordered_set',
    'std::unordered_multiset',
    'std::forward_list',
    '#INCLUDE <LIST>',
    '#include  <vector>',
    '#include <vec',
    '#include "checkpoint_stl.hh"',
  ])
    assert.equal(find(query).matches[0]?.slug, 'checkpoint-stl', query);
  assert.match(pages['checkpoint-stl'].summary, /unordered containers .*not supported/i);
  assert.match(pages['checkpoint-stl'].prose, /do not support .*std::unordered_map/);
  for (const query of ['#INCLUDE', '#include "', '#include <', '#INCLUDE "default_trick_sys.sm']) {
    assert.equal(find(query).matches[0]?.name, '#include', query);
  }
  assert(find('#include "default_trick_sys.sm"').matches.some(e => e.slug === 'input-names'));
  assert(find('#INCLUDE  <stdint.h>').matches.some(e => e.slug === 'recording-dispatcher-disable'));
  for (const query of ['##INCLUDE  <vector>', '##include "trick/Executive.hh']) {
    assert.equal(find(query).matches[0]?.slug, 'include', query);
  }
  for (const query of [
    '#include "trick/Exec',
    '#include "trick/Executive.hh',
    '#include "Executive.hh"',
    '#INCLUDE  <TRICK/EXECUTIVE.HH>',
    '# include "trick/Executive.hh"',
  ])
    assert.equal(find(query).matches[0]?.slug, 'executive', query);
  assert.equal(find('#include "trick/Exec"').matches[0]?.name, '#include');
  assert(!find('#include "trick/checkpoint_fwd').hiddenExact);
  assert(find('#include "trick/checkpoint_fwd_declare.hh"').hiddenExact);
}
for (const page of ['constructor', '__proto__', 'toString']) {
  const group = [{ name: 'entry', page }];
  assert.equal(buildIndex([group], {})[0].name, 'entry');
  assert.equal(buildIndex([group], { [page]: { name: 'authored' } })[0].name, 'authored');
}
