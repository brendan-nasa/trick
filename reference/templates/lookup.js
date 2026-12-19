// Match the spellings of an API, not incidental character sequences such as
// "read" in "thread". Keep punctuation meaningful for #include, -- and *io.
function words(text) {
  // File extensions remain in literal/basename matches, not standalone
  // identifier tokens: "h" shouldn't match every included header.
  return (
    text
      .replace(/(\w)\.(?:hh?|hpp|py|sm)\b/g, '$1')
      .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
      .replace(/([A-Z])([A-Z][a-z])/g, '$1 $2')
      .toLowerCase()
      .match(/[a-z0-9]+/g) || []
  );
}

const symbolicOperator = /(?:^|::)(operator\W+)$/;
const interfaceQuery = /^(c\+\+|c\/c\+\+)(?: interface)?$/i;

function shortName(name) {
  // In operator/ and operator/= the slash isn't a path separator.
  const operator = name.match(symbolicOperator);
  if (operator) return operator[1];
  // A header's short name is Executive.hh, not hh.
  if (name.includes('/') || name.startsWith('.') || /\.(?:hh?|hpp|py|sm)$/i.test(name)) {
    return name.split('/').pop();
  }
  return name.split(/::|\./).pop();
}

function foldedName(name) {
  // Keep short options distinct (-c is not trick-CP -C), but allow users
  // to look up long options without knowing their exact capitalization.
  if (/^-[a-z]$/i.test(name)) return name;
  // Ignore whitespace in symbolic operators, but keep every symbol.
  return name.toLowerCase().replace(symbolicOperator, op => op.replace(/\s/g, ''));
}

// Match the full topic even when its display name differs from Trick's terminology.
const topicQueries = new Map([
  ['distributed simulation', 'master slave'],
  ['status messages', 'messages'],
]);

// Starting points for topic searches, not alternate API spellings. Only show
// a suggestion if the catalog actually contains the named record.
const inputEvents = [
  'trick.new_event',
  'trick.add_event',
  'Trick::IPPythonEvent',
  'Trick::EventManager',
  'trick.add_read',
];
const integrationEvents = ['dynamic_event', 'REGULA_FALSI'];
const topics = new Map([
  [
    'variable server',
    [
      'Trick::VariableServer',
      'var_allow_connections',
      'trick.variable_server.VariableServer',
      'trick_vs.vs',
      'var_server_set_enabled',
      'var_server_get_port',
      'var_add',
    ],
  ],
  [
    'monte carlo',
    [
      'Trick::MonteCarlo',
      'MonteCarloMaster',
      'trick_mc.mc',
      'mc_set_enabled',
      'mc_set_num_runs',
      'MonteCarloVariable',
    ],
  ],
  [
    'event',
    [
      'trick.new_event',
      'trick.add_event',
      ...integrationEvents,
      'Trick::IPPythonEvent',
      'Trick::EventManager',
    ],
  ],
  ['input event', inputEvents],
  ['integration event', integrationEvents],
  [
    'message',
    [
      'message_publish',
      'message_subscribe',
      'open_custom_message_file',
      'send_hs',
      'Trick::MessageHSFile',
      'Trick::MessageSubscriber',
    ],
  ],
  ['send hs', ['send_hs', 'Trick::MessageHSFile', 'message_publish']],
  [
    'real time',
    [
      'real_time_enable',
      'real_time_disable',
      'Trick::RealtimeSync',
      'trick_real_time.rt_sync',
      'is_real_time',
    ],
  ],
  [
    'master slave',
    [
      'trick_master_slave',
      'trick_master_slave.master',
      'trick_master_slave.slave',
      'Trick::Master',
      'Trick::Slave',
    ],
  ],
  ['units', ['trick_units', 'trick.attach_units', 'convert_units', 'Trick::UnitsMap']],
  ['unit conversion', ['convert_units', 'conv_fn_s', 'conv_fn_u', 'trick.attach_units']],
]);

function topicName(phrase) {
  return phrase
    .replace(/^var server\b/, 'variable server')
    .replace(/^(?:montecarlo|mc)\b/, 'monte carlo')
    .replace(/^realtime(?: ?sync)?\b/, 'real time')
    .replace(/^(?:python|ip python) event/, 'input event')
    .replace(/^dynamic event/, 'integration event')
    .replace(/\bevents$/, 'event')
    .replace(/^(?:status )?messages?$/, 'message')
    .replace(/^units conversion$/, 'unit conversion');
}

// Use the declaring header's whole stem, never path components, extensions,
// or fragments such as "read" in "Thread". Keep it out of #include lookup.
function sourceTopic(source) {
  const header = source?.match(/^include\/trick\/(?:.*\/)?([^/]+)\.(?:hh?|hpp)$/);
  if (!header) return;
  return topicName(words(header[1].replace(/_(?:proto|c_intf)$/, '')).join(' '));
}

// An anchor is a guide-local spelling, not a new global name. In particular,
// the client class "VariableServer" shouldn't outrank the server topic.
function nameForms(group, pageNames = []) {
  const spellings = new Set(pageNames);
  const short = [];
  for (const record of group) {
    spellings.add(record.name);
    for (const alias of record.aliases || []) spellings.add(alias);
    if (record.anchor) short.push(record.anchor);
  }
  for (const form of spellings) {
    short.push(shortName(form));
    if (form.startsWith('Trick::')) short.push(form.slice('Trick::'.length));
  }
  return { spellings, short, names: [...spellings, ...short].map(foldedName) };
}

function searchEntry(group, page, prose = page?.prose) {
  const name = page?.name || group[0].operation || group[0].name;
  const pageNames = [name, ...(page?.aliases || [])];
  // An S_define placeholder is itself a name, not a member of another API.
  if (group[0].kind === 'syntax' && /^<\w+>$/.test(name)) pageNames.push(name.slice(1, -1));
  const { spellings, short, names } = nameForms(group, pageNames);
  const descriptions = [page?.summary, prose];
  const signatures = [];
  const sources = new Set();
  // Only header records and explicit header aliases belong in include lookup.
  // A field like _LQUEUE::list also has the short name "list".
  const headers = [];
  for (const alias of page?.aliases || []) {
    if (/^<.+>$/.test(alias)) headers.push(alias.slice(1, -1).toLowerCase());
    else if (/\.sm$/i.test(alias)) headers.push(alias.toLowerCase());
  }
  for (const record of group) {
    record.status ??= 'unreviewed';
    if (record.kind === 'header') {
      const path = record.name.toLowerCase();
      headers.push(path, shortName(path));
    }
    for (const v of record.overloads || [record]) {
      descriptions.push(v.summary);
      if (v.signature) signatures.push(v.signature);
      if (record.status === 'unreviewed' && record.kind !== 'header') {
        const topic = sourceTopic(v.source || record.source);
        if (topic) sources.add(topic);
      }
    }
  }
  const phrases = [...spellings].map(words);
  const primary = words(shortName(name));
  const description = descriptions.join(' ');
  return {
    group,
    name,
    slug: group[0].page,
    spellings,
    short,
    names,
    headers,
    sources: [...sources],
    primaryPhrase: ` ${primary.join(' ')} `,
    primaryLength: primary.length,
    tokens: [...new Set(phrases.flat())],
    phrases: phrases.map(parts => ` ${parts.join(' ')} `),
    signatures: signatures.map(s => words(s).join(' ')),
    description: ` ${words(description).join(' ')} `,
    literal: [description, ...signatures].join(' '),
    // An algorithm or class page listing a method is not the method's page.
    callable: page
      ? page.kind === 'Function'
      : group.some(r => r.kind === 'function' || r.kind === 'method'),
    internal: group[0].status === 'internal',
  };
}

function buildIndex(groups, pages) {
  return groups
    .map(group => {
      for (const record of group) {
        if (record.sameSummary) record.summary = group[0].summary;
      }
      const slug = group[0].page;
      return searchEntry(group, slug && Object.hasOwn(pages, slug) ? pages[slug] : undefined);
    })
    .sort((a, b) => a.name.localeCompare(b.name));
}

function matchesFilters(record, filters) {
  return filters.every(
    ({ id, value }) =>
      record[id] === value || (id === 'status' && record.overloads?.some(v => v.status === value))
  );
}

function suggestedRecord(suggestions, records) {
  for (const name of suggestions) {
    const record = records.find(r => r.name === name);
    if (record) return record;
  }
}

// Only an exact spelling can link to a declaration. Topic suggestions can
// title a group of bindings, but shouldn't replace an authored page's label.
function resultRecords(entry, filters, input) {
  const records = filters.length
    ? entry.group.filter(r => matchesFilters(r, filters))
    : entry.group;
  const { spelling, text, suggestions } = parseQuery(input);
  const member = records.find(r => r.anchor && nameForms([r]).names.includes(text));
  let representative;
  if (filters.length) {
    // Reuse the query ranking among the spellings allowed by the filters.
    representative = member;
    if (!member && input && !interfaceQuery.test(input) && records.length > 1) {
      const choices = records.map(r => searchEntry([r]));
      representative = lookup(choices, input, [], true).matches[0]?.group[0];
    }
    representative ??= records.find(r => r.name === entry.name) || records[0];
  } else if (!entry.slug && !entry.internal && suggestions && !entry.spellings.has(spelling)) {
    representative = suggestedRecord(suggestions, records);
  }
  return { records, representative, member };
}

// A page may cover both portable and build-specific names (e.g. ABM
// history fields). Don't label the whole page with one member's requirement.
function requirementLabel(records, representative, input) {
  if (representative) return representative.requires;
  const required = records.filter(r => r.requires);
  if (!required.length) return;
  if (
    required.length === records.length &&
    required.every(r => r.requires === required[0].requires)
  ) {
    return required[0].requires;
  }
  const target = input.split('(', 1)[0].trim().toLowerCase();
  const match = required.find(r =>
    [r.name, shortName(r.name), ...(r.aliases || [])].some(s => s.toLowerCase() === target)
  );
  if (match) return `${match.requires} for ${match.name}`;
}

function parseInclude(input) {
  // Search while the user is still typing, before the closing quote or >.
  const match = input.match(/^(##?)\s*include\s*(["<])([^">]*)([">]?)/i);
  if (!match) return null;
  const [, hashes, open, path, close] = match;
  const directive = `${hashes}include`;
  const header = path.trim();
  return {
    directive,
    target: header.toLowerCase(),
    partial: !close,
    literal: `${directive} ${open}${header}${close}`,
  };
}

function parseQuery(input) {
  input = topicQueries.get(input.toLowerCase()) ?? input;
  // Only strip a call suffix from a name, not a literal syntax query like ICG: (No).
  const call = input.match(/^([@\w.:~]*\w)\s*\((.*)\)\s*;?$/s);
  const spelling = call && shortName(call[1]) !== 'operator' ? call[1] : input;
  const text = foldedName(spelling);
  const terms = words(spelling);
  const phrase = terms.join(' ');
  // Don't turn a pasted call, qualified name, header, or option into a topic.
  const topic = !call && /^[a-z][\w -]*$/i.test(input) && topicName(phrase);
  return { input, call, spelling, text, terms, phrase, topic, suggestions: topics.get(topic) };
}

function lookup(index, query, filters, showInternal) {
  const { input, call, spelling, text, terms, phrase, topic, suggestions } = parseQuery(query);
  const include = parseInclude(input);
  const whole = ` ${phrase} `;
  const identifier = !/\s/.test(spelling);
  const symbol = /(?:^|::)(?:operator\W|~)/.test(text);
  const language = input.match(interfaceQuery);
  const qualified = identifier && spelling.match(/^([\w.:]+)(?:::|\.)(\w+)$/);
  const isConstructor = qualified && shortName(qualified[1]) === qualified[2];
  const owner = qualified && ` ${words(qualified[1]).join(' ')} `;
  const member = qualified && ` ${words(qualified[2]).join(' ')} `;
  const argument = call?.[2].split(',')[0].trim();
  const compact = /\D\s+\d+$/.test(text) && terms.join('');
  const featured = suggestions?.map(() => []);
  // Don't reduce syntax such as C<#> to a search for the letter C.
  const literalOnly = /^[#*@-]/.test(text) || (phrase.length === 1 && text !== phrase);
  // Require standalone tokens in prose: -8 isn't UTF-8, and -O2 isn't -O20.
  const token = /^(?:--?|\*+|##?|@)\w+(?:-\w+)*$/.test(spelling)
    ? new RegExp(
        `(?:^|[^\\w#*@-])${spelling.replaceAll('*', '\\*')}(?!\\w|-\\w)`,
        spelling.startsWith('--') ? 'i' : ''
      )
    : null;
  // 0–3 are exact spellings (including short names and folded case).
  // Then prefer whole phrases, primary words, aliases, prefixes, and prose.
  const ranks = Array.from({ length: 10 }, () => []);
  let hidden = 0,
    bestHidden = Infinity,
    bestPublic = Infinity;

  function rank(entry) {
    if (!input || (call && entry.spellings.has(input))) return 0;
    if (language) return 4; // Interface checked with the other filters below.
    if (include) {
      // ##include is S_define syntax even when the header is also indexed.
      const { directive, target, partial, literal } = include;
      if (entry.spellings.has(directive)) {
        return directive === '##include' || !target || target.endsWith('.sm') ? 0 : 5;
      }
      if (!target) return -1;
      if (entry.headers.includes(target)) return 1;
      if (partial && entry.headers.some(name => name.startsWith(target))) return 4;
      if (!partial && entry.literal.includes(literal)) return 4;
      return -1;
    }
    const exact = entry.spellings.has(spelling);
    const short = entry.short.includes(spelling);
    if (exact || short) {
      if (entry.callable && (call || (entry.slug && !entry.internal))) return 0;
      return exact ? 1 : 2;
    }
    if (entry.names.includes(text)) return 3;
    if ((!terms.length && !/^##?$/.test(text)) || symbol || isConstructor) return -1;
    if (literalOnly) {
      if (token?.test(entry.literal)) return 4;
      return entry.names.some(s => s.startsWith(text)) ? 6 : -1;
    }
    // Distinguish a pasted example's selected argument from other examples
    // of the same method, without demoting the method itself.
    if (argument && entry.spellings.has(argument) && entry.literal.includes(spelling)) return 4;
    if (entry.phrases.includes(whole) || (compact && entry.names.includes(compact))) return 4;
    if (entry.primaryPhrase.includes(whole)) return 5;
    if (entry.phrases.some(s => s.includes(whole))) return 6;
    if (
      entry.names.some(s => s.startsWith(text)) ||
      (!qualified && entry.signatures.some(s => s.startsWith(phrase + ' ')))
    )
      return 7;
    if (
      topic &&
      entry.sources.some(
        source =>
          topic === source ||
          (!identifier &&
            topic.startsWith(source + ' ') &&
            topic
              .slice(source.length + 1)
              .split(' ')
              .every(t => entry.tokens.includes(t)))
      )
    )
      return 8;
    if (identifier) {
      if (entry.phrases.some(s => s.includes(` ${phrase}`))) return 8;
      // Accept omitted class names or verb prefixes, but require both
      // parts in the same spelling (trick.set_cycle, Executive::software_frame).
      if (
        qualified &&
        entry.phrases.some(s => {
          const start = s.indexOf(owner);
          return start !== -1 && s.includes(member, start + owner.length - 1);
        })
      )
        return 8;
      // A longer call in an example (trick.var_server_set_port) is not a
      // mention of a pasted call to trick.var_server().
      if (
        entry.description.includes(whole) &&
        (!call || !qualified || entry.literal.includes(spelling + '('))
      )
        return 9;
    } else {
      if (terms.every(t => entry.tokens.some(word => word.startsWith(t)))) return 8;
      if (terms.every(t => entry.description.includes(` ${t} `) || entry.tokens.includes(t)))
        return 9;
    }
    return entry.signatures.some(s => ` ${s} `.includes(whole)) ? 9 : -1;
  }

  const active = language
    ? [...filters, { id: 'interface', value: language[1].toUpperCase() }]
    : filters;
  for (const entry of index) {
    if (active.length && !entry.group.some(record => matchesFilters(record, active))) continue;
    let score = rank(entry);
    // Keep exact names first, but put the topic's entry points ahead of
    // incidental short names (for example, fields called "units").
    const suggestion =
      suggestions &&
      !entry.internal &&
      (score < 0 || score > 1) &&
      suggestedRecord(suggestions, entry.group);
    if (suggestion && score < 0) score = 4;
    if (score < 0) continue;
    if (!showInternal && entry.internal) {
      hidden++;
      bestHidden = Math.min(bestHidden, score);
    } else {
      bestPublic = Math.min(bestPublic, score);
      if (suggestion) featured[suggestions.indexOf(suggestion.name)].push(entry);
      else ranks[score].push(entry);
    }
  }
  // Stable sort preserves alphabetical order within a rank.
  if (input && !language) {
    // Prefer fewer extra words around a phrase (get_sim_time before system_advance_sim_time).
    if (terms.length > 1) ranks[5].sort((a, b) => a.primaryLength - b.primaryLength);
    // In prose, repeated mentions carry more weight than a single parameter type.
    if (qualified) {
      const mentions = e => e.description.split(whole).length;
      ranks[9].sort((a, b) => mentions(b) - mentions(a));
    }
    for (const rank of ranks) rank.sort((a, b) => Number(!!b.slug) - Number(!!a.slug));
    // Prefer a complete free-function spelling over a method's short name.
    ranks[0].sort((a, b) => Number(b.spellings.has(spelling)) - Number(a.spellings.has(spelling)));
  }
  if (featured) ranks.splice(2, 0, ...featured);
  const matches = ranks.flat();
  if (active.length && (!input || language)) {
    // Browse in the order readers see, not by a different binding's name.
    const names = new Map(matches.map(e => [e, resultRecords(e, active, '').representative.name]));
    matches.sort((a, b) => names.get(a).localeCompare(names.get(b)));
  }
  const hiddenExact = !!input && bestHidden <= 3 && bestHidden < bestPublic;
  return { matches, filters: active, hidden, hiddenExact };
}
