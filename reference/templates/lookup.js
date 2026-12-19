// Match the spellings of an API, not incidental character sequences such as
// "read" in "thread". Keep punctuation meaningful for #include, -- and *io.
function words(text) {
  // File extensions remain in literal/basename matches, not standalone
  // identifier tokens: "h" shouldn't match every included header.
  return text.replace(/(\w)\.(?:hh?|hpp|py|sm)\b/g, '$1')
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .replace(/([A-Z])([A-Z][a-z])/g, '$1 $2').toLowerCase()
    .match(/[a-z0-9]+/g) || [];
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

function searchEntry(group, page, prose = page?.prose) {
  const name = page?.name || group[0].operation || group[0].name;
  const spellings = new Set([name, ...(page?.aliases || [])]);
  // An S_define placeholder is itself a name, not a member of another API.
  if (group[0].kind === 'syntax' && /^<\w+>$/.test(name)) spellings.add(name.slice(1, -1));
  const descriptions = [page?.summary, prose];
  const signatures = [];
  // Only header records and explicit header aliases belong in include lookup.
  // A field like _LQUEUE::list also has the short name "list".
  const headers = [];
  for (const alias of page?.aliases || []) {
    if (/^<.+>$/.test(alias)) headers.push(alias.slice(1, -1).toLowerCase());
    else if (/\.sm$/i.test(alias)) headers.push(alias.toLowerCase());
  }
  for (const record of group) {
    record.status ??= 'unreviewed';
    spellings.add(record.name);
    if (record.kind === 'header') {
      const path = record.name.toLowerCase();
      headers.push(path, shortName(path));
    }
    for (const alias of record.aliases || []) spellings.add(alias);
    for (const v of record.overloads || [record]) {
      descriptions.push(v.summary);
      if (v.signature) signatures.push(v.signature);
    }
  }
  const forms = [...spellings];
  const short = forms.map(shortName);
  for (const form of forms) {
    if (form.startsWith('Trick::')) short.push(form.slice('Trick::'.length));
  }
  const phrases = forms.map(words);
  const primary = words(shortName(name));
  const description = descriptions.join(' ');
  return {
    group, name, slug: group[0].page, spellings, short, headers,
    names: [...forms, ...short].map(foldedName),
    primaryPhrase: ` ${primary.join(' ')} `,
    primaryLength: primary.length,
    tokens: [...new Set(phrases.flat())],
    phrases: phrases.map(parts => ` ${parts.join(' ')} `),
    signatures: signatures.map(s => words(s).join(' ')),
    description: ` ${words(description).join(' ')} `,
    literal: [description, ...signatures].join(' '),
    // An algorithm or class page listing a method is not the method's page.
    callable: page ? page.kind === 'Function' :
      group.some(r => r.kind === 'function' || r.kind === 'method'),
    internal: group[0].status === 'internal',
  };
}

function buildIndex(groups, pages) {
  return groups.map(group => {
    const slug = group[0].page;
    return searchEntry(group, slug && Object.hasOwn(pages, slug) ? pages[slug] : undefined);
  }).sort((a, b) => a.name.localeCompare(b.name));
}

function matchesFilters(record, filters) {
  return filters.every(({id, value}) =>
    record[id] === value || (id === 'status' && record.overloads?.some(v => v.status === value))
  );
}

// Pages are ranked as a whole, but a filtered row must name a real spelling
// from the selected interface/kind. Reuse the query ranking to choose among
// several spellings, falling back to the page's own name for prose matches.
function resultRecords(entry, filters, input) {
  if (!filters.length) return {records: entry.group};
  const records = entry.group.filter(r => matchesFilters(r, filters));
  let representative;
  if (input && !interfaceQuery.test(input) && records.length > 1) {
    const choices = records.map(r => searchEntry([r]));
    representative = lookup(choices, input, [], true).matches[0]?.group[0];
  }
  representative ??= records.find(r => r.name === entry.name) || records[0];
  return {records, representative};
}

// A page may cover both portable and build-specific names (e.g. ABM
// history fields). Don't label the whole page with one member's requirement.
function requirementLabel(records, representative, input) {
  if (representative) return representative.requires;
  const required = records.filter(r => r.requires);
  if (!required.length) return;
  if (required.length === records.length && required.every(r => r.requires === required[0].requires)) {
    return required[0].requires;
  }
  const target = input.split('(', 1)[0].trim().toLowerCase();
  const match = required.find(r => [r.name, shortName(r.name), ...(r.aliases || [])]
    .some(s => s.toLowerCase() === target));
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
    directive, target: header.toLowerCase(), partial: !close,
    literal: `${directive} ${open}${header}${close}`,
  };
}

function lookup(index, input, filters, showInternal) {
  // Only strip a call suffix from a name, not a literal syntax query like ICG: (No).
  const call = input.match(/^([@\w.:~]*\w)\s*\((.*)\)\s*;?$/s);
  const include = parseInclude(input);
  const spelling = call && shortName(call[1]) !== 'operator' ? call[1] : input;
  const text = foldedName(spelling);
  const terms = words(spelling);
  const phrase = terms.join(' ');
  const whole = ` ${phrase} `;
  const identifier = !/\s/.test(spelling);
  const symbol = /(?:^|::)(?:operator\W|~)/.test(text);
  const language = input.match(interfaceQuery);
  const qualified = identifier && spelling.match(/^([\w.:]+)(?:::|\.)(\w+)$/);
  const constructor = qualified && shortName(qualified[1]) === qualified[2];
  const owner = qualified && ` ${words(qualified[1]).join(' ')} `;
  const member = qualified && ` ${words(qualified[2]).join(' ')} `;
  const argument = call?.[2].split(',')[0].trim();
  const compact = /\D\s+\d+$/.test(text) && terms.join('');
  // Don't reduce syntax such as C<#> to a search for the letter C.
  const literalOnly = /^[#*@-]/.test(text) || (phrase.length === 1 && text !== phrase);
  // Require standalone tokens in prose: -8 isn't UTF-8, and -O2 isn't -O20.
  const token = /^(?:--?|\*+|##?|@)\w+(?:-\w+)*$/.test(spelling) &&
    new RegExp(`(?:^|[^\\w#*@-])${spelling.replaceAll('*', '\\*')}(?!\\w|-\\w)`,
      spelling.startsWith('--') ? 'i' : '');
  // 0–3 are exact spellings (including short names and folded case).
  // Then prefer whole phrases, primary words, aliases, prefixes and prose.
  const ranks = Array.from({length: 10}, () => []);
  let hidden = 0, bestHidden = Infinity, bestPublic = Infinity;

  function rank(entry) {
    if (!input || (call && entry.spellings.has(input))) return 0;
    if (language) return 4; // Interface checked with the other filters below.
    if (include) {
      // ##include is S_define syntax even when the header is also indexed.
      const {directive, target, partial, literal} = include;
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
    if ((!terms.length && !/^##?$/.test(text)) || symbol || constructor) return -1;
    if (literalOnly) {
      if (token && token.test(entry.literal)) return 4;
      return entry.names.some(s => s.startsWith(text)) ? 6 : -1;
    }
    // Distinguish a pasted example's selected argument from other examples
    // of the same method, without demoting the method itself.
    if (argument && entry.spellings.has(argument) && entry.literal.includes(spelling)) return 4;
    if (entry.phrases.includes(whole) || (compact && entry.names.includes(compact))) return 4;
    if (entry.primaryPhrase.includes(whole)) return 5;
    if (entry.phrases.some(s => s.includes(whole))) return 6;
    if (entry.names.some(s => s.startsWith(text)) ||
        (!qualified && entry.signatures.some(s => s.startsWith(phrase + ' ')))) return 7;
    if (identifier) {
      if (entry.phrases.some(s => s.includes(` ${phrase}`))) return 8;
      // Accept omitted class names or verb prefixes, but require both
      // parts in the same spelling (trick.set_cycle, Executive::software_frame).
      if (qualified && entry.phrases.some(s => {
        const start = s.indexOf(owner);
        return start !== -1 && s.includes(member, start + owner.length - 1);
      })) return 8;
      if (entry.description.includes(whole)) return 9;
    } else {
      if (terms.every(t => entry.tokens.some(word => word.startsWith(t)))) return 8;
      if (terms.every(t => entry.description.includes(` ${t} `) || entry.tokens.includes(t))) return 9;
    }
    return entry.signatures.some(s => ` ${s} `.includes(whole)) ? 9 : -1;
  }

  const active = language ? [...filters, {id: 'interface', value: language[1].toUpperCase()}] : filters;
  for (const entry of index) {
    if (active.length && !entry.group.some(record => matchesFilters(record, active))) continue;
    const score = rank(entry);
    if (score < 0) continue;
    if (!showInternal && entry.internal) {
      hidden++;
      bestHidden = Math.min(bestHidden, score);
    } else {
      bestPublic = Math.min(bestPublic, score);
      ranks[score].push(entry);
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
  }
  const matches = ranks.flat();
  if (active.length && (!input || language)) {
    // Browse in the order readers see, not by a different binding's name.
    const names = new Map(matches.map(e => [e, resultRecords(e, active, '').representative.name]));
    matches.sort((a, b) => names.get(a).localeCompare(names.get(b)));
  }
  const hiddenExact = !!input && bestHidden <= 3 && bestHidden < bestPublic;
  return {matches, filters: active, hidden, hiddenExact};
}
