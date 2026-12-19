// Executed with the real catalog and the site's lookup.js by test_generate.py.
const assert = require('node:assert/strict');
const {groups, pages} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const index = buildIndex(groups, pages);
const find = (query, filters = [], internal = false) => lookup(index, query, filters, internal);
for (const [query, slug] of Object.entries({
  'stop': 'executive-stop', 'stop()': 'executive-stop', 'trick.stop(10.0)': 'executive-stop',
  'freeze': 'executive-freeze', 'freeze()': 'executive-freeze', 'Freeze': 'sim-mode',
  'SimObject': 'sim-object', 'sim_object': 'sim-object', 'trick_sys': 'trick_sys.sched',
  'checkpoint()': 'checkpoint-checkpoint', 'load_state': 'integration-state_in',
  'integrate()': 'integration-integrate', 'trick_mm.mm': 'trick_mm.mm',
  'input.py': 'input-names', '##include': 'include',
  'job_class_order': 'job-class-order',
  'trick.data_record_cpu_set': 'trick_data_record.drd',
  '##include "ball/L2/include/ball_state.h"': 'include',
  '##include <sstream>': 'include', '##include "trick/Executive.hh"': 'include',
  '#include "trick/Executive.hh"': 'executive', '#include <vector>': 'checkpoint-stl',
  'Executive.hh': 'executive', 'exec_proto.h': 'executive', 'S_source.hh': 'include',
  'SimObject.hh': 'sim-object', '#include "trick/SimObject.hh"': 'sim-object',
  '*samples': 'memory-macros', '*ref': 'memory-reference',
  'trick.set_software_frame': 'exec_set_software_frame',
  'trick.add_variable': 'recording-add_variable',
  'add variable': 'recording-add_variable', 'addVariable': 'recording-add_variable',
  'declare var': 'memory-declare_var', 'declareVar': 'memory-declare_var',
  'sim time': 'executive-get_sim_time',
  'pthread_t': 'executive-get_pthread_id',
  'trick.get_sim_time': 'executive-get_sim_time',
  'trick.get_software_frame': 'executive-get_software_frame',
  'trick.set_cycle': 'recording-set_cycle', 'trick.declare_var': 'memory-declare_var',
  'Ascii': 'DRAscii', 'Binary': 'DRBinary', 'HDF 5': 'DRHDF5',
  'register_group': 'DRBinary', '20.16g': 'DRAscii', '20.8g': 'DRAscii',
  'std::vector': 'checkpoint-stl',
})) assert.equal(find(query).matches[0]?.slug, slug, query);
for (const [query, name] of [['--','--'], ['trick_units(m)','trick_units'], ['ICG: (No)','ICG']]) {
  assert.equal(find(query).matches[0]?.name, name, query);
}
assert.equal(find('DTR').matches[0]?.name, 'DTR');
assert(!find('DTR').matches.some(e => e.name.includes('ThreadTrigger')));
for (const query of ['job_class', 'job class']) {
  assert.equal(find(query).matches[0]?.name, '<job_class>', query);
}
for (const query of ['C<#>', 'P<#>']) {
  assert.deepEqual(find(query).matches.map(e => e.name), [query]);
}
for (const prefix of ['#', '##']) {
  const matches = find(prefix).matches;
  assert(matches.length && matches.every(e => e.names.some(s => s.startsWith(prefix))), prefix);
}
// A phrase in one short name or alias beats words scattered across aliases.
const scattered = searchEntry([{name: 'add_change_variable', aliases: ['add', 'variable']}]);
const split = searchEntry([{name: 'A', aliases: ['add_item', 'variable_name']}]);
const alias = searchEntry([{name: 'B', aliases: ['Owner::canAddVariableNow']}]);
const primary = searchEntry([{name: 'Worker::addVariable'}]);
for (const query of ['add variable', 'add_variable']) {
  const entries = [scattered, split, alias, primary];
  assert.deepEqual(lookup(entries, query, [], false).matches.slice(0, 2), [primary, alias], query);
}
assert(!find('read').matches.some(e => /get_num_threads|set_thread$/.test(e.name)));
assert(find('read').matches.slice(0, 15).some(e => e.spellings.has('trick.add_read')));
assert(!find('dt').matches.some(e => /sendto|DLL_AddTail/.test(e.name)));
assert.equal(find('#include "sim_objects/default_trick_sys.sm"').matches[0].name, '#include');
assert.equal(find('*io').matches[0].name, '*io');
assert(!index.some(e => e.short.includes('hh')));
assert(!index.some(e => e.short.includes('csv') && e.spellings.has('.csv')));
assert(!find('hh').hiddenExact);
assert.equal(find('loopfreeze', [], true).matches.length, 0);
assert(find('Executive::software_frame').matches.some(e => e.slug === 'exec_set_software_frame'));
assert.deepEqual(find('MemoryManager::alloc_info').matches.slice(0, 2).map(e => e.slug),
  ['memory-get_alloc_info_at', 'memory-get_alloc_info_of']);
for (const method of ['Runge_Kutta_4', 'Euler']) {
  const call = `motion_loop.getIntegrator(trick.${method}, 2)`;
  assert.deepEqual(find(call).matches.slice(0, 2).map(e => e.slug),
    ['integration-loop', `algorithm-${method}`], call);
}
for (const language of ['C++', 'C/C++']) {
  const {matches, filters} = find(language);
  const names = matches.map(e => resultRecords(e, filters, language).representative.name);
  assert(matches.length && matches.every(e => e.group.some(r => r.interface === language)), language);
  assert.deepEqual(names, [...names].sort((a, b) => a.localeCompare(b)), language);
}
assert.deepEqual(find('-O2').matches.map(e => e.name), ['TRICK_CFLAGS', 'TRICK_CXXFLAGS']);
for (const query of ['-8', '*p']) {
  assert.equal(find(query).matches.length, 0, query);
}
assert.deepEqual(find('-Wall').matches.map(e => e.name), ['TRICK_CFLAGS', 'TRICK_CXXFLAGS']);
assert.deepEqual(find('-g').matches.map(e => e.name), ['--debug', 'TRICK_CFLAGS', 'TRICK_CXXFLAGS']);
assert.equal(find('-fPIC').matches[0]?.name, 'TRICKIFY_BUILD_TYPE');
assert.equal(find('#define').matches[0]?.slug, 'include');
assert.equal(find('-C').matches[0]?.name, '--directory');
assert(!find('-c').matches.some(e => e.name === '--directory'));
assert.equal(find('--HELP').matches[0]?.name, '--help');
assert.equal(find('--Debug').matches[0]?.name, '--debug');
// Require both token boundaries and the actual prefix, including in signatures.
for (const [query, distractors] of [
  ['-O2', 'O2 -O20 --O2'], ['-Wall', 'wall --Wall'], ['-8', 'UTF-8 3-8'],
  ['--version', 'version --version-info'], ['--no-python', '--no-python3'],
  ['-fPIC', 'fPIC -fPIC2'], ['#define', '##define #defined'],
  ['*p', '--no-python **p x*p *ptr'], ['**io', '*io ***io **io_size'],
]) {
  const prose = searchEntry([{name: 'example'}], null, `Use "${query}".`);
  const signature = searchEntry([{name: 'syntax', signature: `(${query})`}]);
  const other = searchEntry([{name: query.replace(/^[#*-]+/, ''), summary: distractors}]);
  assert.deepEqual(lookup([other, prose, signature], query, [], false).matches, [prose, signature], query);
}
const symbols = ['operator()', 'operator=', 'operator[]', 'operator==', 'operator<<',
  'operator/', 'operator/='];
const operators = symbols.map(op => searchEntry([{name: `Thing::${op}`}]));
for (const op of symbols) {
  const matches = find(op).matches;
  if (op === 'operator()') assert(matches.length);
  assert(matches.every(e => e.short.includes(op)), op);
  const spaced = op.replace('operator', 'operator ');
  assert.deepEqual(find(spaced).matches, matches, spaced);
  for (const query of [op, spaced, `Thing::${spaced}`]) {
    assert.deepEqual(lookup(operators, query, [], false).matches.map(e => e.name), [`Thing::${op}`], query);
  }
}
for (const [query, op] of [['operator ( )', 'operator()'], ['operator [ ]', 'operator[]']]) {
  assert.deepEqual(lookup(operators, query, [], false).matches.map(e => e.name), [`Thing::${op}`], query);
}
assert(find('call_initialization').hiddenExact);
for (const query of [
  'exec_collect_init', 'write_sched_queue', 'Trick::SimObject::call_function',
  'top.cvar', 'Trick::ALLOC_INFO_MAP', 'ADDRESS_OPERAND', 'AO_DEREFERENCE',
  'trick_curr_integ', 'INTEG_ALLOC', 'Trick::Integrator::state_ws',
  'DR_Type_FrameLogDataRecord', 'trick.DataRecordGroup.writer_buff',
  'trick.drd_writer_thread', 'trick_data_record.drd.drd_writer_thread.cpu_set',
  'the_cpr', 'checkpoint_stl_name_encode',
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
  const {hidden, hiddenExact} = find(query);
  assert(hidden && !hiddenExact, query);
}
const hiddenName = searchEntry([{name: 'run', status: 'internal'}]);
const publicShort = searchEntry([{name: 'Worker::run'}]);
assert(lookup([publicShort, hiddenName], 'run', [], false).hiddenExact);
assert(!lookup([hiddenName, searchEntry([{name: 'run'}])], 'run', [], false).hiddenExact);
assert.equal(find('call_initialization', [], true).matches[0].slug, 'executive-call_initialization');
const filter = [{id: 'interface', value: 'S_define'}];
assert.equal(find('freeze', filter).matches[0].slug, 'job-freeze');
for (const id of ['interface', 'kind', 'status']) {
  for (const value of new Set(groups.flat().map(r => r[id]))) {
    const {matches, filters} = find('', [{id, value}], true);
    assert(matches.length, value);
    let previous = '';
    for (const entry of matches) {
      const {records, representative} = resultRecords(entry, filters, '');
      assert(records.includes(representative), entry.name);
      assert(records.every(r => matchesFilters(r, filters)), entry.name);
      assert(previous.localeCompare(representative.name) <= 0, `${value}: ${previous} before ${representative.name}`);
      previous = representative.name;
    }
  }
}
for (const [query, kind, expected] of [
  ['#include "trick/Executive.hh"', 'header', 'trick/Executive.hh'],
  ['trick.checkpoint(0.1)', 'function', 'trick.checkpoint'],
  ['DR Changes Step', 'constant', 'trick.DR_Changes_Step'],
]) {
  const {matches, filters} = find(query, [{id: 'kind', value: kind}]);
  const row = resultRecords(matches[0], filters, query);
  assert.equal(row.representative.name, expected, query);
}
for (const [query, requirement] of [
  ['trick.DRHDF5', 'HDF5'], ['load_state_element', 'Native integrators'],
  ['trick.ABM_Integrator.counter', 'Native integrators'], ['ABM_Method', undefined],
]) {
  const records = find(query).matches[0].group;
  const label = requirementLabel(records, undefined, query);
  assert(requirement ? label?.startsWith(requirement) : !label, query);
}
assert.equal(find('C++', [{id:'interface', value:'Python'}]).matches.length, 0);
const mixed = searchEntry([{name: 'mixed', overloads: [{status:'deprecated'}, {}]}]);
assert.equal(lookup([mixed], '', [{id: 'status', value: 'deprecated'}], false).matches.length, 1);

// Include lookup uses header spellings, not unrelated members named "list".
{
  for (const header of [
    'array', 'deque', 'list', 'map', 'queue', 'set', 'stack', 'utility', 'vector',
    'forward_list', 'unordered_map', 'unordered_set',
  ]) {
    for (const query of [`<${header}>`, `#include <${header}>`]) {
      assert.equal(find(query).matches[0]?.slug, 'checkpoint-stl', query);
    }
  }
  assert.deepEqual(find('#include <list>', [], true).matches.map(e => e.slug || e.name),
    ['checkpoint-stl', '#include']);
  for (const query of [
    'unordered_map', 'std::unordered_map', 'std::unordered_multimap', 'std::unordered_set',
    'std::unordered_multiset', 'std::forward_list', '#INCLUDE <LIST>', '#include  <vector>',
    '#include <vec', '#include "checkpoint_stl.hh"',
  ]) assert.equal(find(query).matches[0]?.slug, 'checkpoint-stl', query);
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
    '#include "trick/Exec', '#include "trick/Executive.hh', '#include "Executive.hh"',
    '#INCLUDE  <TRICK/EXECUTIVE.HH>', '# include "trick/Executive.hh"',
  ]) assert.equal(find(query).matches[0]?.slug, 'executive', query);
  assert.equal(find('#include "trick/Exec"').matches[0]?.name, '#include');
  assert(!find('#include "trick/checkpoint_fwd').hiddenExact);
  assert(find('#include "trick/checkpoint_fwd_declare.hh"').hiddenExact);
}
for (const page of ['constructor', '__proto__', 'toString']) {
  const group = [{name: 'entry', page}];
  assert.equal(buildIndex([group], {})[0].name, 'entry');
  assert.equal(buildIndex([group], {[page]: {name: 'authored'}})[0].name, 'authored');
}
